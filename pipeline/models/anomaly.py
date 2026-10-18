"""
anomaly.py
----------
Phase 5 — ML Layer, Step 2: Unsupervised Anomaly Detection

Reads:
  data/gold/features.parquet     (produced by features.py)
  data/gold/scores.parquet       (for metadata join)

Fits two complementary anomaly detectors:

  1. Isolation Forest (IF)
       Global outlier detection via random recursive partitioning.
       Contracts that require fewer splits to isolate are anomalous.
       contamination=0.05 (top 5% treated as anomalies).

  2. Local Outlier Factor (LOF)
       Local density estimation: a contract is anomalous if it is
       much less dense than its k-nearest neighbours.
       novelty=False (transductive), contamination=0.05.

Ensemble strategy:
  anomaly_score = 0.6 × IF_score + 0.4 × LOF_score
  (IF weighted higher: more stable at n=3,000; LOF better for dense clusters)

  anomaly_score is normalized to [0, 1] across the dataset.
  anomaly_flag = True if anomaly_score ≥ anomaly_threshold (default: top 10%).

Outputs per tender:
  if_score          float   raw Isolation Forest anomaly score (higher = more anomalous)
  lof_score         float   raw LOF anomaly score (higher = more anomalous)
  anomaly_score     float   ensemble score in [0, 1]
  anomaly_flag      bool    True if contract is in top anomaly_pct of all tenders
  anomaly_rank      int     rank (1 = most anomalous) across all tenders

Writes:
  data/gold/anomaly_scores.parquet
    columns: ocid + anomaly output columns + metadata for dashboard use

Usage
-----
    python pipeline/models/anomaly.py
    python pipeline/models/anomaly.py --contamination 0.05 --anomaly-pct 0.10
"""

from __future__ import annotations

import argparse
import logging
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest
from sklearn.neighbors import LocalOutlierFactor
from sklearn.preprocessing import RobustScaler

ROOT         = Path(__file__).parents[2]
DEFAULT_GOLD = ROOT / "data" / "gold"

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger("anomaly")

# ── Default hyperparameters ───────────────────────────────────────────────────

DEFAULT_CONTAMINATION = 0.05   # fraction of training data assumed to be anomalies
DEFAULT_IF_ESTIMATORS = 200    # n_estimators for Isolation Forest
DEFAULT_LOF_NEIGHBORS = 20     # n_neighbors for LOF
DEFAULT_ANOMALY_PCT   = 0.10   # operational triage budget: top fraction flagged for investigation
IF_WEIGHT  = 0.6
LOF_WEIGHT = 0.4


# ── Model helpers ─────────────────────────────────────────────────────────────

def fit_isolation_forest(
    X: np.ndarray,
    contamination: float = DEFAULT_CONTAMINATION,
    n_estimators: int = DEFAULT_IF_ESTIMATORS,
    random_state: int = 42,
) -> np.ndarray:
    """
    Fit Isolation Forest and return anomaly scores in [0, 1] (higher = more anomalous).
    sklearn returns decision_function where lower values = more anomalous → invert and scale.
    """
    clf = IsolationForest(
        n_estimators=n_estimators,
        contamination=contamination,
        random_state=random_state,
        n_jobs=-1,
    )
    clf.fit(X)
    raw_scores = clf.decision_function(X)   # higher = more normal
    # Invert so that higher score = more anomalous; scale to [0, 1]
    inverted = -raw_scores
    scaled = (inverted - inverted.min()) / (inverted.max() - inverted.min() + 1e-12)
    return scaled.astype(float)


def fit_lof(
    X: np.ndarray,
    contamination: float = DEFAULT_CONTAMINATION,
    n_neighbors: int = DEFAULT_LOF_NEIGHBORS,
) -> np.ndarray:
    """
    Fit Local Outlier Factor (transductive) and return anomaly scores in [0, 1].
    """
    clf = LocalOutlierFactor(
        n_neighbors=n_neighbors,
        contamination=contamination,
        n_jobs=-1,
    )
    clf.fit_predict(X)                      # required to populate negative_outlier_factor_
    raw_scores = clf.negative_outlier_factor_  # more negative = more anomalous
    inverted = -raw_scores
    scaled = (inverted - inverted.min()) / (inverted.max() - inverted.min() + 1e-12)
    return scaled.astype(float)


def ensemble_scores(
    if_scores: np.ndarray,
    lof_scores: np.ndarray,
    if_weight: float = IF_WEIGHT,
    lof_weight: float = LOF_WEIGHT,
) -> np.ndarray:
    """
    Weighted linear ensemble of IF and LOF scores, re-normalised to [0, 1].
    """
    combined = if_weight * if_scores + lof_weight * lof_scores
    scaled = (combined - combined.min()) / (combined.max() - combined.min() + 1e-12)
    return scaled.astype(float)


# ── Main ──────────────────────────────────────────────────────────────────────

def main() -> None:
    parser = argparse.ArgumentParser(description="Phase 5 Step 2: Anomaly Detection")
    parser.add_argument("--gold",          type=Path,  default=DEFAULT_GOLD)
    parser.add_argument("--contamination", type=float, default=DEFAULT_CONTAMINATION,
                        help="Assumed fraction of anomalies (for IF and LOF)")
    parser.add_argument("--anomaly-pct",   type=float, default=DEFAULT_ANOMALY_PCT,
                        help="Top fraction to flag as anomalous in output (default: 0.10)")
    parser.add_argument("--random-state",  type=int,   default=42)
    args = parser.parse_args()

    log.info("=== Phase 5 — Step 2: Unsupervised Anomaly Detection ===")
    log.info("Gold dir          : %s", args.gold)
    log.info("IF contamination  : %.2f", args.contamination)
    log.info("Anomaly flag pct  : %.2f", args.anomaly_pct)

    # ── Load features ─────────────────────────────────────────────────────────
    feat_path = args.gold / "features.parquet"
    if not feat_path.exists():
        log.error("features.parquet not found — run features.py first")
        raise SystemExit(1)

    feat_df = pd.read_parquet(feat_path)
    feat_cols = [c for c in feat_df.columns if c != "ocid"]
    X_raw = feat_df[feat_cols].values.astype(float)

    log.info("Loaded features.parquet (%d rows, %d features)", *X_raw.shape)

    # ── Scale features ────────────────────────────────────────────────────────
    # RobustScaler uses median and IQR — resistant to outliers in feature space
    scaler = RobustScaler()
    X = scaler.fit_transform(X_raw)
    log.info("Features scaled with RobustScaler")

    # ── Fit models ────────────────────────────────────────────────────────────
    log.info("")
    log.info("Fitting Isolation Forest (n_estimators=%d) ...", DEFAULT_IF_ESTIMATORS)
    if_scores = fit_isolation_forest(
        X,
        contamination=args.contamination,
        n_estimators=DEFAULT_IF_ESTIMATORS,
        random_state=args.random_state,
    )
    log.info("  IF score: mean=%.4f  p90=%.4f  p99=%.4f",
             if_scores.mean(), np.percentile(if_scores, 90), np.percentile(if_scores, 99))

    log.info("Fitting Local Outlier Factor (n_neighbors=%d) ...", DEFAULT_LOF_NEIGHBORS)
    lof_scores = fit_lof(
        X,
        contamination=args.contamination,
        n_neighbors=min(DEFAULT_LOF_NEIGHBORS, len(X) - 1),
    )
    log.info("  LOF score: mean=%.4f  p90=%.4f  p99=%.4f",
             lof_scores.mean(), np.percentile(lof_scores, 90), np.percentile(lof_scores, 99))

    # ── Ensemble ──────────────────────────────────────────────────────────────
    anomaly_scores = ensemble_scores(if_scores, lof_scores)
    log.info("  Ensemble score: mean=%.4f  p90=%.4f  p99=%.4f",
             anomaly_scores.mean(),
             np.percentile(anomaly_scores, 90),
             np.percentile(anomaly_scores, 99))

    # ── Flag and rank ─────────────────────────────────────────────────────────
    threshold = np.quantile(anomaly_scores, 1.0 - args.anomaly_pct)
    anomaly_flag = anomaly_scores >= threshold
    # rank: 1 = most anomalous
    anomaly_rank = pd.Series(anomaly_scores).rank(ascending=False, method="min").astype(int).values

    log.info("")
    log.info("  Anomaly threshold (top %.0f%%): %.4f", args.anomaly_pct * 100, threshold)
    log.info("  Tenders flagged: %d (%.1f%%)",
             int(anomaly_flag.sum()), 100 * anomaly_flag.mean())

    # ── Load scores metadata for join ─────────────────────────────────────────
    scores_df = pd.read_parquet(args.gold / "scores.parquet",
                                columns=["ocid", "buyer_id", "buyer_name",
                                         "year", "procurement_method",
                                         "value_amount_eur", "peer_group_id",
                                         "risk_tier", "composite_pctile"])

    # ── Assemble output ───────────────────────────────────────────────────────
    out = feat_df[["ocid"]].copy()
    out["if_score"]      = if_scores
    out["lof_score"]     = lof_scores
    out["anomaly_score"] = anomaly_scores
    out["anomaly_flag"]  = anomaly_flag
    out["anomaly_rank"]  = anomaly_rank

    out = out.merge(scores_df, on="ocid", how="left")

    out_path = args.gold / "anomaly_scores.parquet"
    out.to_parquet(out_path, index=False)
    log.info("Wrote anomaly_scores.parquet (%d rows, %d cols)", len(out), len(out.columns))

    # ── Quick cross-tabulation: anomaly flag vs composite risk tier ───────────
    log.info("")
    log.info("=== Anomaly flag × Risk tier cross-tab ===")
    cross = pd.crosstab(out["risk_tier"], out["anomaly_flag"],
                        margins=True, margins_name="Total")
    log.info("\n%s", cross.to_string())

    log.info("")
    log.info("=== Phase 5 Step 2 complete — next: run explain.py ===")


if __name__ == "__main__":
    main()
