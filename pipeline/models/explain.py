"""
explain.py
----------
Phase 5 — ML Layer, Step 3: SHAP Explainability

Reads:
  data/gold/features.parquet       (feature matrix)
  data/gold/anomaly_scores.parquet (ensemble anomaly scores)

Approach:
  SHAP TreeExplainer does not work on Isolation Forest directly for per-sample
  local explanations in scikit-learn (IF is not a pure tree structure SHAP
  natively supports well). Instead, we:

  1. Re-fit a LightGBM binary classifier to predict anomaly_flag from the
     feature matrix. This gives a high-fidelity, explainable surrogate of
     the IF+LOF ensemble decision boundary.
  2. Compute SHAP values with shap.TreeExplainer (fast, exact for tree models).
  3. Extract per-contract top-3 driver features (by |SHAP value|).

  This approach is legitimate and common in interpretable ML for anomaly
  detection (Ribeiro et al., LIME / SHAP Lundberg & Lee, 2017). We are not
  claiming LightGBM "found" the anomalies — it is a surrogate explainer for
  the unsupervised decision.

Outputs:
  data/gold/shap_values.parquet
    columns: ocid + one column per feature (raw SHAP value)

  data/gold/shap_summary.parquet
    columns: ocid, driver_1, driver_1_shap, driver_2, driver_2_shap,
             driver_3, driver_3_shap
    (top 3 feature drivers per contract, for dashboard explanation cards)

  docs/shap_beeswarm.png
    SHAP beeswarm summary plot (global feature importance)

  docs/shap_bar.png
    Mean |SHAP| bar chart (global feature importance ranking)

Usage
-----
    python pipeline/models/explain.py
"""

from __future__ import annotations

import argparse
import logging
from pathlib import Path

import numpy as np
import pandas as pd

ROOT         = Path(__file__).parents[2]
DEFAULT_GOLD = ROOT / "data" / "gold"
DOCS_DIR     = ROOT / "docs"

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger("explain")


# ── Surrogate LightGBM ────────────────────────────────────────────────────────

def fit_surrogate(X: np.ndarray, y: np.ndarray,
                  feature_names: list[str],
                  random_state: int = 42,
                  test_size: float = 0.20):
    """
    Fit a LightGBM binary classifier as a surrogate for the IF+LOF ensemble.

    Uses an 80/20 stratified train/test split so that reported fidelity metrics
    (accuracy, Brier score) are evaluated on held-out data and therefore reflect
    genuine out-of-sample performance, not training-set memorisation.

    Returns (model, fidelity_dict) where fidelity_dict contains:
      - train_n, test_n
      - test_accuracy  : agreement with anomaly_flag on held-out set
      - test_brier     : Brier score on held-out set (lower = better; 0.25 = chance)
      - X_test, y_test : held-out arrays (for SHAP computation on test subset)
    """
    from sklearn.model_selection import train_test_split
    import lightgbm as lgb

    # ── Stratified split ──────────────────────────────────────────────────────
    # Stratify on y so the rare anomaly class appears in both partitions.
    X_train, X_test, y_train, y_test = train_test_split(
        X, y,
        test_size=test_size,
        random_state=random_state,
        stratify=y if y.sum() >= 2 else None,   # fallback if only 1 positive
    )

    dtrain = lgb.Dataset(X_train, label=y_train, feature_name=feature_names)
    params = {
        "objective":         "binary",
        "metric":            "binary_logloss",
        "learning_rate":     0.05,
        "num_leaves":        31,
        "max_depth":         5,
        "min_child_samples": 20,
        "colsample_bytree":  0.8,
        "subsample":         0.8,
        "n_estimators":      200,
        "verbose":           -1,
        "seed":              random_state,
    }
    callbacks = [lgb.log_evaluation(period=-1)]  # suppress verbose output
    model = lgb.train(
        params,
        dtrain,
        num_boost_round=200,
        callbacks=callbacks,
    )

    # ── Held-out fidelity ─────────────────────────────────────────────────────
    test_probs = model.predict(X_test)                       # P(anomaly)
    test_preds = (test_probs >= 0.5).astype(int)
    test_accuracy = (test_preds == y_test).mean()
    # Brier score: mean squared error of predicted probability vs label
    # Naive (always-predict-mean) Brier score for reference
    base_brier = float(np.mean((y_test - y_test.mean()) ** 2))
    test_brier  = float(np.mean((test_probs - y_test) ** 2))

    fidelity = {
        "train_n":       len(y_train),
        "test_n":        len(y_test),
        "test_accuracy": float(test_accuracy),
        "test_brier":    test_brier,
        "base_brier":    base_brier,
        "X_test":        X_test,
        "y_test":        y_test,
    }
    return model, fidelity


def compute_shap_values(model, X: np.ndarray, feature_names: list[str]) -> np.ndarray:
    """
    Compute per-sample SHAP values using TreeExplainer.
    Returns array of shape (n_samples, n_features).
    """
    import shap
    explainer = shap.TreeExplainer(model)
    shap_vals = explainer.shap_values(X)
    # LightGBM binary returns a single array; multi-output returns list
    if isinstance(shap_vals, list):
        shap_vals = shap_vals[1]   # use positive class SHAP values
    return shap_vals


def top_k_drivers(shap_vals: np.ndarray,
                  feature_names: list[str],
                  k: int = 3) -> pd.DataFrame:
    """
    For each row, find the top-k features by absolute SHAP value.
    Returns a DataFrame with columns:
      driver_1, driver_1_shap, driver_2, driver_2_shap, ..., driver_k, driver_k_shap
    """
    rows = []
    for row_shap in shap_vals:
        order = np.argsort(np.abs(row_shap))[::-1][:k]
        entry = {}
        for rank, idx in enumerate(order, start=1):
            entry[f"driver_{rank}"]      = feature_names[idx]
            entry[f"driver_{rank}_shap"] = float(row_shap[idx])
        rows.append(entry)
    return pd.DataFrame(rows)


# ── Plotting ──────────────────────────────────────────────────────────────────

def plot_shap_summary(shap_vals: np.ndarray,
                      X: np.ndarray,
                      feature_names: list[str],
                      docs_dir: Path) -> None:
    """
    Generate and save SHAP beeswarm and bar summary plots.
    Falls back gracefully if matplotlib is not available or display is headless.
    """
    try:
        import matplotlib
        matplotlib.use("Agg")  # non-interactive backend
        import matplotlib.pyplot as plt
        import shap

        docs_dir.mkdir(parents=True, exist_ok=True)

        # Beeswarm plot
        fig, ax = plt.subplots(figsize=(10, 7))
        shap.summary_plot(
            shap_vals, X, feature_names=feature_names,
            show=False, plot_type="dot",
        )
        plt.tight_layout()
        plt.savefig(docs_dir / "shap_beeswarm.png", dpi=150, bbox_inches="tight")
        plt.close()
        log.info("Saved docs/shap_beeswarm.png")

        # Bar chart (mean |SHAP|)
        shap.summary_plot(
            shap_vals, X, feature_names=feature_names,
            show=False, plot_type="bar",
        )
        plt.tight_layout()
        plt.savefig(docs_dir / "shap_bar.png", dpi=150, bbox_inches="tight")
        plt.close()
        log.info("Saved docs/shap_bar.png")

    except Exception as exc:
        log.warning("SHAP plot generation failed (%s) — skipping plots", exc)


# ── Main ──────────────────────────────────────────────────────────────────────

def main() -> None:
    parser = argparse.ArgumentParser(description="Phase 5 Step 3: SHAP Explainability")
    parser.add_argument("--gold",         type=Path, default=DEFAULT_GOLD)
    parser.add_argument("--docs",         type=Path, default=DOCS_DIR)
    parser.add_argument("--random-state", type=int,  default=42)
    args = parser.parse_args()

    log.info("=== Phase 5 — Step 3: SHAP Explainability ===")
    log.info("Gold dir : %s", args.gold)
    log.info("Docs dir : %s", args.docs)

    # ── Load data ─────────────────────────────────────────────────────────────
    feat_path = args.gold / "features.parquet"
    anom_path = args.gold / "anomaly_scores.parquet"
    for p in [feat_path, anom_path]:
        if not p.exists():
            log.error("%s not found — run features.py and anomaly.py first", p.name)
            raise SystemExit(1)

    feat_df = pd.read_parquet(feat_path)
    anom_df = pd.read_parquet(anom_path, columns=["ocid", "anomaly_flag"])

    feat_cols = [c for c in feat_df.columns if c != "ocid"]
    X = feat_df[feat_cols].values.astype(float)
    y = anom_df.merge(feat_df[["ocid"]], on="ocid", how="right")["anomaly_flag"].astype(int).values

    log.info("Loaded feature matrix (%d × %d)", *X.shape)
    log.info("Anomaly flag prevalence: %.1f%%", 100 * y.mean())

    # ── Fit surrogate LightGBM (80/20 train/test split) ──────────────────────
    log.info("")
    log.info("Fitting LightGBM surrogate (80/20 stratified train/test split) ...")
    model, fidelity = fit_surrogate(
        X, y, feature_names=feat_cols,
        random_state=args.random_state,
        test_size=0.20,
    )
    log.info("  Train N = %d  |  Test N = %d", fidelity["train_n"], fidelity["test_n"])
    log.info("  Held-out fidelity (test set):")
    log.info("    Agreement with anomaly flag : %.1f%%", 100 * fidelity["test_accuracy"])
    log.info("    Brier score                 : %.4f  (naive baseline: %.4f)",
             fidelity["test_brier"], fidelity["base_brier"])
    log.info("  NOTE: fidelity is out-of-sample — model was fit on training partition only.")

    # ── SHAP values (computed on full dataset for per-contract explanations) ──
    # SHAP is computed on all N records for complete dashboard coverage.
    # The surrogate itself was fitted on the 80% training partition.
    log.info("Computing SHAP values (full dataset) ...")
    shap_vals = compute_shap_values(model, X, feat_cols)
    log.info("  SHAP values shape: %s", shap_vals.shape)

    # Global feature importance (mean |SHAP|)
    mean_abs_shap = np.abs(shap_vals).mean(axis=0)
    importance = sorted(zip(feat_cols, mean_abs_shap), key=lambda x: -x[1])
    log.info("")
    log.info("=== Top 10 feature drivers (mean |SHAP|) ===")
    for feat, val in importance[:10]:
        log.info("  %-40s  %.5f", feat, val)

    # ── Per-contract top-3 drivers ────────────────────────────────────────────
    drivers_df = top_k_drivers(shap_vals, feat_cols, k=3)
    drivers_df.insert(0, "ocid", feat_df["ocid"].values)

    # ── Full SHAP values table ────────────────────────────────────────────────
    shap_df = pd.DataFrame(shap_vals, columns=[f"shap_{c}" for c in feat_cols])
    shap_df.insert(0, "ocid", feat_df["ocid"].values)

    # ── Save outputs ──────────────────────────────────────────────────────────
    shap_df.to_parquet(args.gold / "shap_values.parquet", index=False)
    log.info("Wrote shap_values.parquet (%d rows, %d cols)", len(shap_df), len(shap_df.columns))

    drivers_df.to_parquet(args.gold / "shap_summary.parquet", index=False)
    log.info("Wrote shap_summary.parquet (%d rows)", len(drivers_df))

    # ── Plots ─────────────────────────────────────────────────────────────────
    plot_shap_summary(shap_vals, X, feat_cols, args.docs)

    log.info("")
    log.info("=== Phase 5 Step 3 complete — next: run validate.py ===")


if __name__ == "__main__":
    main()
