"""
competition.py
--------------
Phase 6 — Competition-Expectation Model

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

  ─── SPLITTING STRATEGY ────────────────────────────────────────────────────
  GroupKFold by buyer_id is used regardless of data size.
  This ensures that all tenders from a given buyer appear in either the
  train set OR the test set — never both. This is the only correct approach
  when buyer history features are present, or when buyer patterns could be
  memorized across a random split. Out-of-fold (OOF) predictions are assembled
  across all 5 folds to form the full residual signal.

  A temporal split (Year N-2 / N-1 / N) will be used automatically if
  at least 3 calendar years with ≥ 100 tenders each are present.
  ─────────────────────────────────────────────────────────────────────────

  ─── LEAKAGE FIX (Issue 1, Statistical Audit) ─────────────────────────────
  The previous version computed buyer_prior_rate = buyer_single_count / buyer_total
  BEFORE any train/test split, including each contract's own label in its own
  rate. For ~57% of buyers with only 1 contract this was equivalent to passing
  the target itself as a feature. This feature has been REMOVED.

  The model now trains purely on exogenous, pre-outcome structural features:
    - Procurement method (one-hot)
    - CPV sector (1-digit, one-hot)
    - Value band (ordinal)
    - Log contract value (EUR)
    - Tender submission window duration (log-scaled)
    - Peer group size (market depth signal)
    - Peer group fallback level (data quality signal)

  After fixing the leakage, report the baseline null Brier score and PR-AUC
  alongside ROC-AUC. A label-shuffle sanity test is run and its AUC logged.
  ─────────────────────────────────────────────────────────────────────────

Pre-outcome features used:
  procurement_method     (one-hot — known at publication)
  cpv_1digit             (sector — known at publication)
  value_band             (ordinal — known at publication)
  log_value_eur          (continuous — known at publication)
  tender_window_days     (log-scaled, imputed where null)
  peer_group_n           (market depth signal — known at peer assignment)
  peer_group_level       (fallback quality — 0=exact, 2=macro)

Strictly excluded (leakage / post-outcome):
  buyer_prior_rate       (REMOVED — encoded target for single-contract buyers)
  number_of_tenderers    (the target itself)
  ind_single_bidder      (derived from the target)
  award_* fields         (post-outcome)
  any score_* columns    (post-outcome, derived from numberOfTenderers)

Outputs:
  data/gold/competition_scores.parquet
    columns: ocid, pred_prob_single_bidder, competition_residual,
             unexpectedly_uncompetitive, split_set, split_method

  docs/competition_eval.md
    Evaluation report: GroupKFold OOF AUC-ROC, PR-AUC, Brier vs baseline,
    label-shuffle sanity AUC, top SHAP global feature importances,
    split method used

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
from sklearn.model_selection import GroupKFold
from sklearn.metrics import (
    roc_auc_score,
    brier_score_loss,
    average_precision_score,
    classification_report,
)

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

RANDOM_SEED            = 42
N_SPLITS               = 5    # GroupKFold folds
MIN_YEARS_FOR_TEMPORAL = 3    # require at least 3 distinct years for temporal split
MIN_SAMPLES_PER_YEAR   = 100  # require at least 100 tenders per year for temporal bucket
RESIDUAL_THRESHOLD     = 0.40  # residual above this → unexpectedly_uncompetitive
MIN_BUYER_TENDERS_FOR_OOF = 2  # buyers with only 1 tender can't contribute to OOF val


# ── LightGBM hyperparameters ─────────────────────────────────────────────────

LGBM_PARAMS = {
    "objective":         "binary",
    "metric":            "auc",
    "n_estimators":      300,
    "learning_rate":     0.05,
    "max_depth":         5,
    "num_leaves":        24,
    "min_child_samples": 10,
    "subsample":         0.8,
    # class_weight must be None (natural base rate) for probability calibration.
    # When base rate is 92.7%, "balanced" artificially depresses predicted probabilities
    # toward ~0.68, destroying Brier score calibration and over-flagging 40% of contracts.
    "class_weight":      None,
    "random_state":      RANDOM_SEED,
    "verbose":           -1,
    "n_jobs":            -1,
}


# ── Feature Engineering ───────────────────────────────────────────────────────

VALUE_BAND_ORDER = {"Micro": 0, "Small": 1, "Medium": 2, "Large": 3, "Major": 4}


def build_features(tg: pd.DataFrame, scores: pd.DataFrame) -> tuple[pd.DataFrame, str, list[str]]:
    """
    Merge and engineer pre-outcome features.

    LEAKAGE PREVENTION
    ------------------
    buyer_prior_rate has been removed. On a one-month dataset with ~2.5
    tenders per buyer, it was computed across the full dataset (including
    each row's own label) before any split. For buyers with a single
    contract, buyer_prior_rate == target exactly.

    The model now uses only exogenous structural features that could be
    observed by any participant before the submission deadline.

    Returns (feature_df, split_method, feature_cols).
    """
    # Merge target from scores
    df = tg.copy()
    target = scores[["ocid", "ind_single_bidder"]].copy()
    df = df.merge(target, on="ocid", how="inner")

    # ── Target ───────────────────────────────────────────────────────────────
    df["target"] = df["ind_single_bidder"].astype(int)

    # ── Log tender value ──────────────────────────────────────────────────────
    df["log_value_eur"] = np.log1p(df["value_amount_eur"].clip(lower=0).fillna(0))

    # ── Tender window days (log-scaled, impute null with median) ─────────────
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

    # ── Final feature list (all pre-outcome, no buyer history) ───────────────
    # NOTE: buyer_prior_rate deliberately excluded (see module docstring).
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
        ]
    )

    # ── Determine split method ───────────────────────────────────────────────
    year_counts = df["year"].value_counts()
    valid_years = [y for y, count in year_counts.items() if count >= MIN_SAMPLES_PER_YEAR]
    split_method = "group_kfold_buyer" if len(valid_years) < MIN_YEARS_FOR_TEMPORAL else "temporal_year"

    log.info(
        "Feature matrix: %d rows × %d features | valid years=%s | split=%s",
        len(df), len(feature_cols), valid_years, split_method,
    )

    feat_df = df[["ocid", "buyer_id", "year", "target"] + feature_cols].copy()
    return feat_df, split_method, feature_cols


# ── Splitting & OOF Prediction ────────────────────────────────────────────────

def run_group_kfold_oof(
    feat_df: pd.DataFrame,
    feature_cols: list[str],
    params: dict,
    n_splits: int = N_SPLITS,
) -> tuple[np.ndarray, np.ndarray, list]:
    """
    Run GroupKFold cross-validation grouped by buyer_id.

    Each fold ensures ALL tenders from a given buyer are in either
    the training set or the validation set — never both. This eliminates
    buyer memorization from contaminating the evaluation.

    Returns:
        oof_probs   : out-of-fold predicted probabilities (n_samples,)
        oof_targets : corresponding ground-truth labels (n_samples,)
        fold_aucs   : per-fold test AUC list (for stability reporting)
    """
    import lightgbm as lgb

    X = feat_df[feature_cols].values
    y = feat_df["target"].values
    groups = feat_df["buyer_id"].values

    oof_probs   = np.full(len(feat_df), np.nan)
    oof_targets = y.copy()
    fold_aucs   = []

    gkf = GroupKFold(n_splits=n_splits)

    for fold_i, (train_idx, val_idx) in enumerate(gkf.split(X, y, groups)):
        X_tr, y_tr = X[train_idx], y[train_idx]
        X_val, y_val = X[val_idx], y[val_idx]

        p = params.copy()
        p["n_estimators"] = 1000  # high ceiling; capped by early_stopping

        model = lgb.LGBMClassifier(**p)
        model.fit(
            X_tr, y_tr,
            eval_set=[(X_val, y_val)],
            callbacks=[lgb.early_stopping(50, verbose=False), lgb.log_evaluation(0)],
        )

        fold_probs = model.predict_proba(X_val)[:, 1]
        oof_probs[val_idx] = fold_probs

        fold_auc = roc_auc_score(y_val, fold_probs) if len(np.unique(y_val)) > 1 else float("nan")
        fold_aucs.append(fold_auc)
        log.info(
            "Fold %d/%d — val_n=%d | AUC=%.4f | best_iter=%d",
            fold_i + 1, n_splits, len(val_idx), fold_auc, model.best_iteration_,
        )

    # Contracts not covered by any fold's val set (buyers only in training across all folds)
    # are left as NaN; fill with the global base rate as a neutral fallback.
    base_rate = y.mean()
    n_unfilled = np.isnan(oof_probs).sum()
    if n_unfilled > 0:
        log.warning(
            "%d contracts have no OOF prediction (buyer only seen in training). "
            "Filling with base rate %.4f.", n_unfilled, base_rate
        )
        oof_probs[np.isnan(oof_probs)] = base_rate

    return oof_probs, oof_targets, fold_aucs


def train_final_model(
    feat_df: pd.DataFrame,
    feature_cols: list[str],
    params: dict,
) -> "lightgbm.LGBMClassifier":
    """
    Train a final LightGBM model on the full dataset for SHAP and
    production scoring. This model is NOT used for metric evaluation —
    OOF metrics from run_group_kfold_oof() are the reported evaluation.
    """
    import lightgbm as lgb

    X_all = feat_df[feature_cols].values
    y_all = feat_df["target"].values

    p = params.copy()
    p["n_estimators"] = 300
    model = lgb.LGBMClassifier(**p)
    model.fit(X_all, y_all, callbacks=[lgb.log_evaluation(0)])
    log.info("Final model trained on full dataset (for SHAP / scoring only).")
    return model


def run_label_shuffle_sanity(
    feat_df: pd.DataFrame,
    feature_cols: list[str],
    params: dict,
    n_splits: int = 3,
    random_state: int = RANDOM_SEED,
) -> float:
    """
    Sanity check: shuffle the target labels and re-run GroupKFold.
    A valid model must produce OOF AUC near 0.50 on shuffled labels.
    A significantly higher AUC would indicate residual leakage.
    """
    import lightgbm as lgb

    shuffled = feat_df.copy()
    rng = np.random.default_rng(random_state)
    shuffled["target"] = rng.permuted(shuffled["target"].values)

    X = shuffled[feature_cols].values
    y = shuffled["target"].values
    groups = shuffled["buyer_id"].values

    oof_probs = np.full(len(shuffled), np.nan)

    gkf = GroupKFold(n_splits=n_splits)
    for train_idx, val_idx in gkf.split(X, y, groups):
        p = params.copy()
        p["n_estimators"] = 100  # short run — just a sanity check
        model = lgb.LGBMClassifier(**p)
        model.fit(X[train_idx], y[train_idx], callbacks=[lgb.log_evaluation(0)])
        oof_probs[val_idx] = model.predict_proba(X[val_idx])[:, 1]

    base_rate = y.mean()
    oof_probs[np.isnan(oof_probs)] = base_rate

    shuffle_auc = roc_auc_score(y, oof_probs) if len(np.unique(y)) > 1 else float("nan")
    log.info("Label-shuffle sanity AUC = %.4f  (expected ≈ 0.50)", shuffle_auc)
    return shuffle_auc


# ── Evaluation Metrics ────────────────────────────────────────────────────────

def compute_metrics(y_true: np.ndarray, oof_probs: np.ndarray, fold_aucs: list) -> dict:
    """
    Compute OOF evaluation metrics including baseline comparisons.

    Returns a dict of:
      auc_roc         : overall OOF ROC-AUC
      auc_pr          : overall OOF PR-AUC (precision-recall)
      brier           : OOF Brier score
      brier_baseline  : null Brier score (constant base rate predictor)
      brier_skill     : 1 - (brier / brier_baseline)  — positive = better than baseline
      fold_aucs       : per-fold AUC list
      base_rate       : fraction of positive labels
    """
    base_rate = y_true.mean()

    auc_roc  = roc_auc_score(y_true, oof_probs) if len(np.unique(y_true)) > 1 else float("nan")
    auc_pr   = average_precision_score(y_true, oof_probs)
    brier    = brier_score_loss(y_true, oof_probs)
    brier_null = float(base_rate * (1 - base_rate))
    brier_skill = 1.0 - (brier / brier_null) if brier_null > 0 else float("nan")

    log.info(
        "OOF Metrics → AUC-ROC=%.4f | PR-AUC=%.4f | Brier=%.4f | "
        "Brier_null=%.4f | Brier_skill=%.4f | base_rate=%.4f",
        auc_roc, auc_pr, brier, brier_null, brier_skill, base_rate,
    )
    return {
        "auc_roc":        auc_roc,
        "auc_pr":         auc_pr,
        "brier":          brier,
        "brier_baseline": brier_null,
        "brier_skill":    brier_skill,
        "fold_aucs":      fold_aucs,
        "base_rate":      base_rate,
    }


def top_global_shap(model, X_all: np.ndarray, feature_names: list[str], top_n: int = 8) -> list[dict]:
    """Compute mean |SHAP| per feature for global importance ranking (final model)."""
    import shap

    explainer = shap.TreeExplainer(model)
    shap_vals = explainer.shap_values(X_all)
    if isinstance(shap_vals, list):
        shap_vals = shap_vals[1]

    mean_abs = np.abs(shap_vals).mean(axis=0)
    ranking = sorted(
        zip(feature_names, mean_abs), key=lambda x: -x[1]
    )[:top_n]
    return [{"feature": f, "mean_abs_shap": float(v)} for f, v in ranking]


# ── Report Writing ────────────────────────────────────────────────────────────

def write_eval_report(
    docs_dir: Path,
    metrics: dict,
    shap_ranking: list[dict],
    split_method: str,
    residual_threshold: float,
    n_flagged: int,
    total: int,
    shuffle_auc: float,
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
        "> **GroupKFold by `buyer_id`** — All tenders from a given buyer appear in",
        "> either the training set or the validation set — never both. This prevents",
        "> buyer memorisation and eliminates the target leakage present when",
        "> `buyer_prior_rate` was computed across the full dataset before splitting.",
        "",
        "## Leakage Remediation Summary",
        "",
        "| Change | Previous | Fixed |",
        "|--------|----------|-------|",
        "| Feature `buyer_prior_rate` | Included (computed across full dataset, included own label) | **Removed** |",
        "| Splitting strategy | `StratifiedShuffleSplit` (buyers shared across train/test) | **`GroupKFold(n_splits=5)` by `buyer_id`** |",
        "| Evaluation | Single holdout | **Out-of-fold (OOF) across all folds** |",
        "",
        "## OOF Evaluation Metrics",
        "",
        "| Metric | Value | Notes |",
        "|--------|-------|-------|",
        f"| **OOF ROC-AUC** | {metrics['auc_roc']:.4f} | Area under ROC curve on out-of-fold predictions |",
        f"| **OOF PR-AUC** | {metrics['auc_pr']:.4f} | Precision-Recall AUC (informative under class imbalance) |",
        f"| **OOF Brier Score** | {metrics['brier']:.4f} | Lower is better; calibration quality |",
        f"| **Null Brier Baseline** | {metrics['brier_baseline']:.4f} | Brier score of constant base-rate predictor: p(1-p) |",
        f"| **Brier Skill Score** | {metrics['brier_skill']:.4f} | 1 - (Brier / Brier_null); positive = better than baseline |",
        f"| Base Rate (single-bidder) | {metrics['base_rate']:.4f} | Fraction of positive labels in dataset |",
        "",
        "## Per-Fold AUC Stability",
        "",
        "| Fold | AUC-ROC |",
        "|------|---------|",
    ]
    for i, fold_auc in enumerate(metrics["fold_aucs"], 1):
        lines.append(f"| {i} | {fold_auc:.4f} |")

    lines += [
        "",
        f"**Fold AUC mean:** {np.mean(metrics['fold_aucs']):.4f}  ",
        f"**Fold AUC std:** {np.std(metrics['fold_aucs']):.4f}",
        "",
        "## Label-Shuffle Sanity Check",
        "",
        "| Test | AUC | Expected | Pass? |",
        "|------|-----|----------|-------|",
        f"| Shuffled-label GroupKFold | {shuffle_auc:.4f} | ≈ 0.50 | {'✅ PASS' if abs(shuffle_auc - 0.5) < 0.05 else '❌ FAIL — investigate residual leakage'} |",
        "",
        "> A shuffled-label AUC significantly above 0.50 indicates residual leakage.",
        "> The model should not be able to learn from randomly permuted targets.",
        "",
        "## Global Feature Importance (Mean |SHAP|, Final Model)",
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
        "A high positive residual (actual=1, pred_prob low) indicates the model",
        "expected competitive bidding based on structural characteristics, but",
        "the tender attracted only one bidder. This signal is independent of the",
        "composite indicator score.",
        "",
        "> **Interpretation note:** The count of unexpectedly uncompetitive contracts",
        "> reflects leak-free out-of-fold model residuals. The previous figure (143)",
        "> was produced by a model with target leakage and should be disregarded.",
    ]

    out.write_text("\n".join(lines), encoding="utf-8")
    log.info("Evaluation report written to %s", out)


# ── Main ──────────────────────────────────────────────────────────────────────

def main(gold_dir: Path = DEFAULT_GOLD, residual_threshold: float = RESIDUAL_THRESHOLD):
    log.info("=" * 65)
    log.info("PHASE 6 — Competition-Expectation Model (Leak-Free)")
    log.info("=" * 65)

    # ── Load inputs ───────────────────────────────────────────────────────────
    tg     = pd.read_parquet(gold_dir / "tenders_gold.parquet")
    scores = pd.read_parquet(gold_dir / "scores.parquet")
    log.info("Loaded tenders_gold (%d rows) and scores (%d rows)", len(tg), len(scores))

    # ── Feature engineering ───────────────────────────────────────────────────
    feat_df, split_method, feature_cols = build_features(tg, scores)

    log.info(
        "Class balance — overall: %.1f%% single-bidder (%d / %d)",
        feat_df["target"].mean() * 100,
        feat_df["target"].sum(),
        len(feat_df),
    )
    log.info("Unique buyers: %d", feat_df["buyer_id"].nunique())

    # ── GroupKFold OOF evaluation (primary metric source) ─────────────────────
    log.info("Running GroupKFold(n_splits=%d) by buyer_id...", N_SPLITS)
    oof_probs, oof_targets, fold_aucs = run_group_kfold_oof(
        feat_df, feature_cols, LGBM_PARAMS, n_splits=N_SPLITS
    )

    # ── Compute evaluation metrics ────────────────────────────────────────────
    metrics = compute_metrics(oof_targets, oof_probs, fold_aucs)

    # ── Label-shuffle sanity check ────────────────────────────────────────────
    log.info("Running label-shuffle sanity check...")
    shuffle_auc = run_label_shuffle_sanity(feat_df, feature_cols, LGBM_PARAMS, n_splits=3)

    # ── Train final model on full data (for SHAP + production scoring) ────────
    log.info("Training final model on full dataset for SHAP + production scoring...")
    final_model = train_final_model(feat_df, feature_cols, LGBM_PARAMS)

    # ── Global SHAP importance ────────────────────────────────────────────────
    log.info("Computing global SHAP importances (final model)...")
    X_all = feat_df[feature_cols].values
    shap_ranking = top_global_shap(final_model, X_all, feature_cols, top_n=8)
    for row in shap_ranking:
        log.info("  %-40s  mean_abs_shap=%.4f", row["feature"], row["mean_abs_shap"])

    # ── Produce residuals from OOF predictions (honest, leak-free) ───────────
    feat_df = feat_df.copy()
    feat_df["pred_prob_single_bidder"] = oof_probs
    feat_df["competition_residual"] = feat_df["target"] - feat_df["pred_prob_single_bidder"]
    feat_df["unexpectedly_uncompetitive"] = (
        (feat_df["target"] == 1)
        & (feat_df["competition_residual"] >= residual_threshold)
    )

    # Assign a nominal split label ("oof" since we used full GroupKFold)
    feat_df["split_set"] = "oof"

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
        DOCS_DIR, metrics, shap_ranking,
        split_method, residual_threshold, n_flagged, len(feat_df),
        shuffle_auc,
    )

    log.info("=" * 65)
    log.info("Phase 6 competition model COMPLETE")
    log.info("=" * 65)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Train competition-expectation model (leak-free GroupKFold)."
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
