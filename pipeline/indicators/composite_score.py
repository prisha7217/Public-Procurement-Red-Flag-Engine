"""
composite_score.py
------------------
Phase 4 — Gold Layer, Step 4: Composite Risk Score

Reads:
  data/gold/indicators_normalised.parquet

Computes a composite risk score per tender as a weighted average of
peer-normalised indicator scores, then re-ranks to a final 0–100 percentile.

Weights (Fazekas et al. 2016, equal-weight fallback):
  single_bidder   0.25   (strongest corruption signal in literature)
  non_open        0.20
  supplier_hhi    0.20
  award_overrun   0.15
  short_window    0.10
  repeat_winner   0.10

  window_days is not included in composite (it overlaps with short_window).

Outputs
-------
  data/gold/scores.parquet
    ocid, buyer_id, buyer_name, year, peer_group_id, peer_group_n,
    procurement_method, value_amount_eur,
    [all ind_* and score_* columns],
    composite_raw      : float   weighted average of available score_* values (0.0–1.0)
    composite_pctile   : float   dataset-wide percentile rank (0.0–1.0)
    risk_tier          : str     Low / Medium / High / Critical

Usage
-----
    python pipeline/indicators/composite_score.py
"""

from __future__ import annotations

import argparse
import logging
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).parents[2]
DEFAULT_GOLD = ROOT / "data" / "gold"

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger("composite_score")

# Indicator weights (must sum to 1.0)
WEIGHTS: dict[str, float] = {
    "score_single_bidder": 0.25,
    "score_non_open":      0.20,
    "score_supplier_hhi":  0.20,
    "score_award_overrun": 0.15,
    "score_short_window":  0.10,
    "score_repeat_winner": 0.10,
}

# Pre-configured operational triage thresholds (based on composite_pctile).
# Note: These cutoffs define investigative capacity allocations (e.g. top 10% Critical,
# top 25% combined High + Critical) calibrated to auditor review bandwidth, rather than
# empirical rate discoveries.
TIER_THRESHOLDS: list[tuple[float, str]] = [
    (0.90, "Critical"),  # Top 10% priority capacity
    (0.75, "High"),      # Top 25% combined high-priority capacity
    (0.50, "Medium"),
    (0.00, "Low"),
]


def assign_risk_tier(pctile: float | None) -> str:
    """Map a composite percentile to a risk tier label."""
    if pctile is None or np.isnan(pctile):
        return "Unknown"
    for threshold, label in TIER_THRESHOLDS:
        if pctile >= threshold:
            return label
    return "Low"


def compute_composite(df: pd.DataFrame,
                      weights: dict[str, float]) -> pd.DataFrame:
    """
    Compute composite_raw as a weighted average over available score columns.
    Missing scores are excluded from the average and the weights are re-normalised
    so the result is always in [0, 1].
    """
    df = df.copy()

    available = {col: w for col, w in weights.items() if col in df.columns}
    if not available:
        log.error("No score columns found — run normalize.py first")
        raise ValueError("No score columns available")

    score_matrix = df[list(available.keys())].astype(float)
    weight_array = np.array(list(available.values()))

    # Weighted average ignoring NaN
    def _weighted_row(row: np.ndarray) -> float:
        mask = ~np.isnan(row)
        if not mask.any():
            return np.nan
        w = weight_array[mask]
        return float(np.dot(row[mask], w) / w.sum())

    df["composite_raw"] = score_matrix.apply(
        lambda row: _weighted_row(row.values), axis=1
    )

    # Dataset-wide percentile rank
    df["composite_pctile"] = df["composite_raw"].rank(method="average", pct=True, na_option="keep")

    # Risk tier
    df["risk_tier"] = df["composite_pctile"].apply(assign_risk_tier)

    return df


def main() -> None:
    parser = argparse.ArgumentParser(description="Phase 4 Step 4: Composite Risk Score")
    parser.add_argument("--gold", type=Path, default=DEFAULT_GOLD)
    args = parser.parse_args()

    log.info("=== Phase 4 — Step 4: Composite Risk Score ===")
    log.info("Gold dir: %s", args.gold)

    norm_path = args.gold / "indicators_normalised.parquet"
    if not norm_path.exists():
        log.error("indicators_normalised.parquet not found — run normalize.py first")
        raise SystemExit(1)

    df = pd.read_parquet(norm_path)
    log.info("Loaded indicators_normalised.parquet (%d rows)", len(df))

    # Weights summary
    log.info("")
    log.info("Indicator weights:")
    for col, w in WEIGHTS.items():
        avail = "✓" if col in df.columns else "✗ MISSING"
        log.info("  %-30s  %.2f  %s", col, w, avail)

    df = compute_composite(df, WEIGHTS)

    # ── Summary ──────────────────────────────────────────────────────────────
    log.info("")
    log.info("=== Composite score summary ===")
    log.info("  composite_raw   mean=%.3f  p50=%.3f  p90=%.3f",
             df["composite_raw"].mean(),
             df["composite_raw"].quantile(0.50),
             df["composite_raw"].quantile(0.90))
    log.info("")
    log.info("  Risk tier distribution:")
    for tier, count in df["risk_tier"].value_counts().items():
        log.info("    %-10s  %d  (%.1f%%)", tier, count, 100 * count / len(df))

    # ── Write output ──────────────────────────────────────────────────────────
    # Select the most useful columns for downstream models and dashboard
    keep_cols = [
        "ocid", "buyer_id", "buyer_name", "year", "procurement_method",
        "value_amount_eur", "cpv_id", "cpv_2digit",
        "peer_group_id", "peer_group_level", "peer_group_n",
        "is_cancelled", "is_test_tender",
        "number_of_tenderers",
        "tender_window_days", "flag_negative_window", "flag_implausible_date",
        "flag_award_overrun" if "flag_award_overrun" in df.columns else None,
    ]
    keep_cols = [c for c in keep_cols if c is not None and c in df.columns]

    ind_cols   = [c for c in df.columns if c.startswith("ind_")]
    score_cols = [c for c in df.columns if c.startswith("score_")]
    final_cols = keep_cols + ind_cols + score_cols + [
        "composite_raw", "composite_pctile", "risk_tier"
    ]
    # Deduplicate preserving order
    seen: set[str] = set()
    final_cols = [c for c in final_cols if not (c in seen or seen.add(c))]  # type: ignore[func-returns-value]

    out = args.gold / "scores.parquet"
    df[final_cols].to_parquet(out, index=False)
    log.info("")
    log.info("Wrote scores.parquet (%d rows, %d cols)", len(df), len(final_cols))
    log.info("")
    log.info("=== Phase 4 Gold Layer complete ===")
    log.info("Next step: run tests/test_gold.py, then proceed to Phase 5 (ML models).")


if __name__ == "__main__":
    main()
