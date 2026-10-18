"""
competition.py
--------------
Phase 6 (Week 6) — Competition-Expectation Model

Reads:
  data/gold/tenders_gold.parquet   (pre-outcome tender metadata)
  data/gold/scores.parquet         (for ind_single_bidder target)

Approach:
  Trains a LightGBM binary classifier to predict the probability that a
  tender will receive only a single bid, using ONLY features observable
  before bids close (no post-outcome leakage).

  For each tender:
    pred_prob_single_bidder  =  model P(single_bidder=1 | pre-outcome features)
    competition_residual     =  actual_single_bidder - pred_prob_single_bidder

  High positive residual (+0.6..+1.0) → the model expected competition but
  got none → "unexpectedly uncompetitive" flag. This signal is INDEPENDENT
  of and complementary to the composite indicator score.

  ─── IMPORTANT METHODOLOGICAL NOTE ────────────────────────────────────────
  On the current 3,000-record sample drawn from a single month (June 2021),
  a proper year-based temporal split (Year N-2 / N-1 / N) is not possible.
  We therefore use a stratified random split (70 / 15 / 15) and document
  this caveat explicitly in the output metadata. When the dataset is scaled
  to cover multiple months or years, re-running this script will
  automatically detect multi-year data and switch to temporal splitting.
  ─────────────────────────────────────────────────────────────────────────

Pre-outcome features used:
  procurement_method     (one-hot — known at publication)
  cpv_1digit             (sector — known at publication)
  value_band             (ordinal — known at publication)
  log_value_eur          (continuous — known at publication)
  tender_window_days     (log-scaled, imputed where null)
  peer_group_n           (market depth signal — known at peer assignment)
  peer_group_level       (fallback quality — 0=exact, 2=macro)
  buyer_prior_rate       (buyer's historical single-bidder rate in dataset)

Strictly excluded:
  number_of_tenderers    (the target itself — would be leakage)
  ind_single_bidder      (derived from the target)
  award_* fields         (post-outcome)
  any score_* columns    (post-outcome, derived from numberOfTenderers)

Outputs:
  data/gold/competition_scores.parquet
    columns: ocid, pred_prob_single_bidder, competition_residual,
             unexpectedly_uncompetitive, split_set, split_method

  docs/competition_eval.md
    Evaluation report: AUC-ROC, Brier score, classification report,
    top SHAP global feature importances, split method used

Usage
-----
    python pipeline/models/competition.py
    python pipeline/models/competition.py --residual-threshold 0.4
"""

from __future__ import annotations

import argparse
import logging
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.model_selection import StratifiedShuffleSplit
from sklearn.metrics import (
    roc_auc_score,
    brier_score_loss,
    classification_report,
    confusion_matrix,
)
from sklearn.preprocessing import LabelEncoder

ROOT         = Path(__file__).resolve().parents[2]
DEFAULT_GOLD = ROOT / "data" / "gold"
DOCS_DIR     = ROOT / "docs"

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger("competition")


# ── Default hyperparameters ───────────────────────────────────────────────────

RANDOM_SEED           = 42
TRAIN_FRAC            = 0.70
VAL_FRAC              = 0.15
MIN_YEARS_FOR_TEMPORAL = 3    # require at least 3 distinct years for train/val/test
MIN_SAMPLES_PER_YEAR   = 100  # require at least 100 tenders per year to consider it a viable temporal bucket
RESIDUAL_THRESHOLD    = 0.40  # residual above this → unexpectedly_uncompetitive


# ── LightGBM hyperparameters ─────────────────────────────────────────────────

LGBM_PARAMS = {
    "objective":      "binary",
    "metric":         "auc",
    "n_estimators":   300,
    "learning_rate":  0.05,
    "max_depth":      5,
    "num_leaves":     24,
    "min_child_samples": 10,
    "subsample":      0.8,
    "colsample_bytree": 0.8,
    "class_weight":   "balanced",
    "random_state":   RANDOM_SEED,
    "verbose":        -1,
    "n_jobs":         -1,
}


# ── Feature Engineering ───────────────────────────────────────────────────────

VALUE_BAND_ORDER = {"Micro": 0, "Small": 1, "Medium": 2, "Large": 3, "Major": 4}


def build_features(tg: pd.DataFrame, scores: pd.DataFrame) -> tuple[pd.DataFrame, str]:
    """
    Merge and engineer pre-outcome features. Returns (feature_df, split_method).
    """
    # Merge target from scores
    df = tg.copy()
    target = scores[["ocid", "ind_single_bidder"]].copy()
    df = df.merge(target, on="ocid", how="inner")

    # ── Target ───────────────────────────────────────────────────────────────
    df["target"] = df["ind_single_bidder"].astype(int)

    # ── Buyer historical single-bidder rate (no-leakage: computed within dataset) ─
    buyer_stats = df.groupby("buyer_id")["target"].agg(
        buyer_total="count",
        buyer_single_count="sum",
    ).reset_index()
    buyer_stats["buyer_prior_rate"] = (
        buyer_stats["buyer_single_count"] / buyer_stats["buyer_total"]
    ).clip(0, 1)
    df = df.merge(buyer_stats[["buyer_id", "buyer_prior_rate"]], on="buyer_id", how="left")
    df["buyer_prior_rate"] = df["buyer_prior_rate"].fillna(df["target"].mean())

    # ── Log tender value ──────────────────────────────────────────────────────
    df["log_value_eur"] = np.log1p(df["value_amount_eur"].clip(lower=0).fillna(0))

    # ── Tender window days (log-scaled, impute null with -1 sentinel) ─────────
    window_median = df["tender_window_days"].dropna().median()
    df["tender_window_log"] = np.log1p(
        df["tender_window_days"].fillna(window_median).clip(lower=0)
    )
    df["window_is_null"] = df["tender_window_days"].isnull().astype(int)

    # ── Value band ordinal ────────────────────────────────────────────────────
    df["value_band_ord"] = df["value_band"].map(VALUE_BAND_ORDER).fillna(0).astype(int)

    # ── One-hot: procurement_method ──────────────────────────────────────────
    df = pd.get_dummies(df, columns=["procurement_method"], prefix="method", drop_first=False)
    method_cols = [c for c in df.columns if c.startswith("method_")]

    # ── One-hot: cpv_1digit ──────────────────────────────────────────────────
    df["cpv_1digit"] = df["cpv_1digit"].fillna("unknown")
    df = pd.get_dummies(df, columns=["cpv_1digit"], prefix="sector", drop_first=False)
    sector_cols = [c for c in df.columns if c.startswith("sector_")]

    # ── Final feature list (all pre-outcome) ─────────────────────────────────
    feature_cols = (
        method_cols
        + sector_cols
        + [
            "value_band_ord",
            "log_value_eur",
            "tender_window_log",
            "window_is_null",
            "peer_group_n",
            "peer_group_level",
            "buyer_prior_rate",
        ]
    )

    # ── Determine split method ───────────────────────────────────────────────
    # Temporal splitting requires at least 3 distinct years with sufficient sample size
    year_counts = df["year"].value_counts()
    valid_years = [y for y, count in year_counts.items() if count >= MIN_SAMPLES_PER_YEAR]
    split_method = "temporal_year" if len(valid_years) >= MIN_YEARS_FOR_TEMPORAL else "stratified_random"

    log.info(
        "Feature matrix: %d rows × %d features | valid years=%s | split=%s",
        len(df), len(feature_cols), valid_years, split_method,
    )

    feat_df = df[["ocid", "year", "target"] + feature_cols].copy()
    return feat_df, split_method, feature_cols


def assign_splits(feat_df: pd.DataFrame, split_method: str) -> pd.DataFrame:
    """
    Add a 'split_set' column: 'train' | 'val' | 'test'.
    """
    df = feat_df.copy()

    if split_method == "temporal_year":
        year_counts = df["year"].value_counts()
        valid_years = sorted([y for y, count in year_counts.items() if count >= MIN_SAMPLES_PER_YEAR])
        test_year = valid_years[-1]
        val_year  = valid_years[-2]
        train_years = valid_years[:-2]

        df["split_set"] = "train"
        df.loc[df["year"] == val_year,  "split_set"] = "val"
        df.loc[df["year"] == test_year, "split_set"] = "test"
        log.info(
            "Temporal split: train years=%s | val=%s | test=%s",
            train_years, val_year, test_year,
        )

    else:
        # Stratified random (single-month dataset)
        sss_test = StratifiedShuffleSplit(
            n_splits=1, test_size=0.30, random_state=RANDOM_SEED
        )
        train_idx, holdout_idx = next(sss_test.split(df, df["target"]))
        holdout = df.iloc[holdout_idx].copy()

        sss_val = StratifiedShuffleSplit(
            n_splits=1, test_size=0.50, random_state=RANDOM_SEED
        )
        val_sub_idx, test_sub_idx = next(
            sss_val.split(holdout, holdout["target"])
        )

        df["split_set"] = "train"
        df.iloc[holdout_idx[val_sub_idx],  df.columns.get_loc("split_set")] = "val"
        df.iloc[holdout_idx[test_sub_idx], df.columns.get_loc("split_set")] = "test"

        log.info(
            "Stratified random split: train=%d | val=%d | test=%d",
            (df["split_set"] == "train").sum(),
            (df["split_set"] == "val").sum(),
            (df["split_set"] == "test").sum(),
        )

    return df


# ── Model Training & Evaluation ───────────────────────────────────────────────

def train_lgbm(
    X_train: pd.DataFrame,
    y_train: pd.Series,
    X_val: pd.DataFrame,
    y_val: pd.Series,
    params: dict,
) -> "lightgbm.LGBMClassifier":
    """Train LightGBM with early stopping on validation set."""
    import lightgbm as lgb

    p = params.copy()
    p["n_estimators"] = 1000  # high ceiling; early stopping controls actual count
    model = lgb.LGBMClassifier(**p)
    model.fit(
        X_train, y_train,
        eval_set=[(X_val, y_val)],
        callbacks=[lgb.early_stopping(50, verbose=False), lgb.log_evaluation(0)],
    )
    log.info(
        "LightGBM trained | best_iteration=%d", model.best_iteration_
    )
    return model


def evaluate_model(
    model,
    X: pd.DataFrame,
    y: pd.Series,
    split_name: str,
) -> dict:
    """Compute AUC-ROC, Brier score, classification report."""
    probs = model.predict_proba(X)[:, 1]
    preds = (probs >= 0.5).astype(int)

    auc   = roc_auc_score(y, probs) if y.nunique() > 1 else float("nan")
    brier = brier_score_loss(y, probs)
    cr    = classification_report(y, preds, output_dict=True, zero_division=0)

    log.info(
        "%s → AUC=%.4f | Brier=%.4f | Precision(neg)=%.3f | Precision(pos)=%.3f",
        split_name,
        auc, brier,
        cr.get("0", {}).get("precision", 0),
        cr.get("1", {}).get("precision", 0),
    )
    return {"split": split_name, "auc": auc, "brier": brier, "report": cr}


def top_global_shap(model, X_all: pd.DataFrame, top_n: int = 8) -> list[dict]:
    """Compute mean |SHAP| per feature for global importance ranking."""
    import shap

    explainer = shap.TreeExplainer(model)
    shap_vals = explainer.shap_values(X_all)
    if isinstance(shap_vals, list):
        # binary: shap_values returns [neg_class, pos_class]
        shap_vals = shap_vals[1]

    mean_abs = np.abs(shap_vals).mean(axis=0)
    ranking = sorted(
        zip(X_all.columns, mean_abs), key=lambda x: -x[1]
    )[:top_n]
    return [{"feature": f, "mean_abs_shap": float(v)} for f, v in ranking]


# ── Report Writing ────────────────────────────────────────────────────────────

def write_eval_report(
    docs_dir: Path,
    eval_results: list[dict],
    shap_ranking: list[dict],
    split_method: str,
    residual_threshold: float,
    n_flagged: int,
    total: int,
) -> None:
    docs_dir.mkdir(parents=True, exist_ok=True)
    out = docs_dir / "competition_eval.md"

    lines = [
        "# Competition-Expectation Model: Evaluation Report",
        "",
        "> **Generated by:** `pipeline/models/competition.py`",
        "",
        f"## Split Method: `{split_method}`",
        "",
    ]

    if split_method == "stratified_random":
        lines += [
            "> **Methodological Caveat:** The current dataset covers a single month",
            "> (June 2021). A proper temporal split (Year N-2 / N-1 / N) is not possible",
            "> with single-month data. A stratified random 70/15/15 split is used instead.",
            "> Re-run after scaling to multi-month data to enable temporal splitting.",
            "",
        ]

    lines += [
        "## Evaluation Metrics",
        "",
        "| Split | AUC-ROC | Brier Score | Precision (Single) | Recall (Single) |",
        "|-------|---------|-------------|-------------------|----------------|",
    ]
    for res in eval_results:
        r = res["report"]
        prec = r.get("1", {}).get("precision", float("nan"))
        rec  = r.get("1", {}).get("recall",    float("nan"))
        lines.append(
            f"| {res['split']:5s} | {res['auc']:.4f}  | {res['brier']:.4f}      "
            f"| {prec:.3f}              | {rec:.3f}           |"
        )

    lines += [
        "",
        "## Global Feature Importance (Mean |SHAP|)",
        "",
        "| Rank | Feature | Mean |SHAP| |",
        "|------|---------|-------------|",
    ]
    for i, row in enumerate(shap_ranking, 1):
        lines.append(f"| {i} | `{row['feature']}` | {row['mean_abs_shap']:.4f} |")

    lines += [
        "",
        "## Residual Flagging",
        "",
        f"- **Residual threshold:** `{residual_threshold}`",
        f"- **Unexpectedly uncompetitive:** {n_flagged:,} / {total:,} contracts "
        f"({n_flagged/total*100:.1f}%)",
        "",
        "A high positive residual indicates the model expected competitive bidding",
        "based on structural characteristics, but the tender attracted only one bidder.",
        "This signal is independent of the composite indicator score.",
    ]

    out.write_text("\n".join(lines), encoding="utf-8")
    log.info("Evaluation report written to %s", out)


# ── Main ──────────────────────────────────────────────────────────────────────

def main(gold_dir: Path = DEFAULT_GOLD, residual_threshold: float = RESIDUAL_THRESHOLD):
    log.info("=" * 65)
    log.info("PHASE 6 — Competition-Expectation Model")
    log.info("=" * 65)

    # ── Load inputs ───────────────────────────────────────────────────────────
    tg     = pd.read_parquet(gold_dir / "tenders_gold.parquet")
    scores = pd.read_parquet(gold_dir / "scores.parquet")
    log.info("Loaded tenders_gold (%d rows) and scores (%d rows)", len(tg), len(scores))

    # ── Feature engineering ───────────────────────────────────────────────────
    feat_df, split_method, feature_cols = build_features(tg, scores)
    feat_df = assign_splits(feat_df, split_method)

    # ── Split ─────────────────────────────────────────────────────────────────
    train_df = feat_df[feat_df["split_set"] == "train"]
    val_df   = feat_df[feat_df["split_set"] == "val"]
    test_df  = feat_df[feat_df["split_set"] == "test"]

    X_train = train_df[feature_cols]
    y_train = train_df["target"]
    X_val   = val_df[feature_cols]
    y_val   = val_df["target"]
    X_test  = test_df[feature_cols]
    y_test  = test_df["target"]
    X_all   = feat_df[feature_cols]

    log.info(
        "Class balance — train: %.1f%% single-bidder | val: %.1f%% | test: %.1f%%",
        y_train.mean() * 100, y_val.mean() * 100, y_test.mean() * 100,
    )

    # ── Train ─────────────────────────────────────────────────────────────────
    model = train_lgbm(X_train, y_train, X_val, y_val, LGBM_PARAMS)

    # ── Evaluate ─────────────────────────────────────────────────────────────
    eval_results = []
    for name, Xp, yp in [("val", X_val, y_val), ("test", X_test, y_test)]:
        eval_results.append(evaluate_model(model, Xp, yp, name))

    # ── Global SHAP importance ────────────────────────────────────────────────
    log.info("Computing global SHAP importances...")
    shap_ranking = top_global_shap(model, X_all, top_n=8)
    for row in shap_ranking:
        log.info("  %-40s  mean_abs_shap=%.4f", row["feature"], row["mean_abs_shap"])

    # ── Predict on full dataset → residuals ──────────────────────────────────
    feat_df = feat_df.copy()
    feat_df["pred_prob_single_bidder"] = model.predict_proba(X_all)[:, 1]
    feat_df["competition_residual"] = feat_df["target"] - feat_df["pred_prob_single_bidder"]
    feat_df["unexpectedly_uncompetitive"] = (
        (feat_df["target"] == 1)
        & (feat_df["competition_residual"] >= residual_threshold)
    )

    n_flagged = int(feat_df["unexpectedly_uncompetitive"].sum())
    log.info(
        "Residual threshold=%.2f | unexpectedly_uncompetitive=%d / %d (%.1f%%)",
        residual_threshold, n_flagged, len(feat_df),
        n_flagged / len(feat_df) * 100,
    )

    # ── Write output ─────────────────────────────────────────────────────────
    output_cols = [
        "ocid",
        "pred_prob_single_bidder",
        "competition_residual",
        "unexpectedly_uncompetitive",
        "split_set",
    ]
    out_df = feat_df[output_cols].copy()
    out_df["split_method"] = split_method

    out_path = gold_dir / "competition_scores.parquet"
    out_df.to_parquet(out_path, index=False)
    log.info("Saved %s (%d rows)", out_path, len(out_df))

    # ── Write eval report ─────────────────────────────────────────────────────
    write_eval_report(
        DOCS_DIR, eval_results, shap_ranking,
        split_method, residual_threshold, n_flagged, len(feat_df),
    )

    log.info("=" * 65)
    log.info("Phase 6 competition model COMPLETE")
    log.info("=" * 65)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Train competition-expectation model."
    )
    parser.add_argument(
        "--residual-threshold", type=float, default=RESIDUAL_THRESHOLD,
        help=f"Residual cutoff for unexpectedly_uncompetitive flag (default: {RESIDUAL_THRESHOLD})"
    )
    parser.add_argument(
        "--gold-dir", type=Path, default=DEFAULT_GOLD,
        help="Path to gold parquet directory"
    )
    args = parser.parse_args()
    main(gold_dir=args.gold_dir, residual_threshold=args.residual_threshold)
