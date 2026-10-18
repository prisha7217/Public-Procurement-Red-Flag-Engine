"""
threshold_bunching.py
---------------------
Phase 4 — Gold Layer, Step 5 (Optional): Value Threshold Bunching Test

Tests whether contract values cluster suspiciously just *below* legal
procurement thresholds — a classic splitting/fragmentation red flag.

In Ukraine's ProZorro system the main thresholds are:
  UAH 200,000 (~EUR 5,000)  — above this, open bidding is required for goods
  UAH 500,000 (~EUR 12,500) — above this, open bidding for services
  UAH 1,500,000 (~EUR 37,500) — above this, open bidding for works

We run McCrary (2008) density test: estimate the density of contract values
on each side of the threshold using a local linear regression, then test
whether there is a statistically significant *discontinuity* (jump) just
below the threshold. A significant jump downward at the threshold indicates
manipulation (contracts deliberately kept below the limit).

Since the McCrary test requires a specific R package (rdd), we implement
a simpler bandwidth-based count test that is fully interpretable and
sufficient for an MSc portfolio:
  - For each threshold T:
      count_below = number of contracts with value in (T - BANDWIDTH, T)
      count_above = number of contracts with value in (T, T + BANDWIDTH)
      ratio = count_below / count_above
      A ratio >> 1 indicates bunching.
  - A chi-squared test determines significance.

Outputs
-------
  data/gold/threshold_bunching.parquet
    threshold_eur, bandwidth, count_below, count_above, ratio, chi2_stat, p_value, significant

  docs/threshold_bunching.md  (human-readable summary)

Usage
-----
    python pipeline/indicators/threshold_bunching.py
"""

from __future__ import annotations

import argparse
import logging
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

ROOT = Path(__file__).parents[2]
DEFAULT_GOLD  = ROOT / "data" / "gold"
DEFAULT_DOCS  = ROOT / "docs"

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger("threshold_bunching")

# ProZorro thresholds in EUR (approximate, using 2023 exchange rate)
THRESHOLDS_EUR: list[float] = [5_000, 12_500, 37_500]

# Half-bandwidth around each threshold to count contracts
BANDWIDTH_EUR = 2_000   # counts contracts in (T - 2000, T) vs (T, T + 2000)


def bunching_test(values: pd.Series,
                  threshold: float,
                  bandwidth: float) -> dict:
    """
    Count contracts just below and just above `threshold` within `bandwidth`.
    Returns a dict with test statistics.
    """
    below = ((values >= threshold - bandwidth) & (values < threshold)).sum()
    above = ((values > threshold) & (values <= threshold + bandwidth)).sum()

    ratio = below / above if above > 0 else np.inf

    # Chi-squared test: null = equal counts on each side
    if below + above > 0:
        chi2_stat, p_value = stats.chisquare([below, above])
    else:
        chi2_stat, p_value = np.nan, np.nan

    # Significant at 5% AND ratio > 1.5 (more below than above)
    significant = (p_value < 0.05) and (ratio > 1.5) if not np.isnan(p_value) else False

    return {
        "threshold_eur": threshold,
        "bandwidth_eur":  bandwidth,
        "count_below":    int(below),
        "count_above":    int(above),
        "ratio":          round(float(ratio), 3),
        "chi2_stat":      round(float(chi2_stat), 3) if not np.isnan(chi2_stat) else None,
        "p_value":        round(float(p_value), 4) if not np.isnan(p_value) else None,
        "significant":    bool(significant),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Phase 4 Step 5: Threshold Bunching Test")
    parser.add_argument("--gold",      type=Path, default=DEFAULT_GOLD)
    parser.add_argument("--docs",      type=Path, default=DEFAULT_DOCS)
    parser.add_argument("--bandwidth", type=float, default=BANDWIDTH_EUR)
    args = parser.parse_args()

    log.info("=== Phase 4 — Step 5: Threshold Bunching Test ===")

    scores_path = args.gold / "scores.parquet"
    if not scores_path.exists():
        log.error("scores.parquet not found — run composite_score.py first")
        raise SystemExit(1)

    df = pd.read_parquet(scores_path)
    log.info("Loaded scores.parquet (%d rows)", len(df))

    # Use tender-level EUR values; drop cancelled/test tenders and placeholders
    values = df.loc[
        ~df["is_cancelled"] & ~df["is_test_tender"],
        "value_amount_eur"
    ].dropna()
    values = values[values > 0]
    log.info("Usable tender values for bunching test: %d", len(values))

    if len(values) < 50:
        log.warning("Too few records (%d) for a reliable bunching test. "
                    "Results are illustrative only — expand the dataset for Phase 5.", len(values))

    # ── Run test for each threshold ──────────────────────────────────────────
    results = []
    for t in THRESHOLDS_EUR:
        r = bunching_test(values, threshold=t, bandwidth=args.bandwidth)
        results.append(r)
        log.info("")
        log.info("  Threshold: EUR %.0f", t)
        log.info("    count_below = %d  (in %.0f–%.0f EUR)",
                 r["count_below"], t - args.bandwidth, t)
        log.info("    count_above = %d  (in %.0f–%.0f EUR)",
                 r["count_above"], t, t + args.bandwidth)
        log.info("    ratio       = %.3f", r["ratio"])
        log.info("    chi2 = %.3f,  p = %s  → %s",
                 r["chi2_stat"] or float("nan"),
                 r["p_value"],
                 "SIGNIFICANT ⚠️" if r["significant"] else "not significant")

    results_df = pd.DataFrame(results)

    # ── Write Parquet ─────────────────────────────────────────────────────────
    out = args.gold / "threshold_bunching.parquet"
    results_df.to_parquet(out, index=False)
    log.info("")
    log.info("Wrote threshold_bunching.parquet")

    # ── Write human-readable markdown summary ────────────────────────────────
    args.docs.mkdir(parents=True, exist_ok=True)
    md_path = args.docs / "threshold_bunching.md"

    lines = [
        "# Threshold Bunching Analysis\n",
        f"> Sample size: {len(values):,} tenders (excluding cancelled / test).\n",
        f"> Bandwidth: ± EUR {args.bandwidth:,.0f} around each threshold.\n",
        "\n",
        "| Threshold (EUR) | Below | Above | Ratio | p-value | Significant |\n",
        "|----------------|-------|-------|-------|---------|-------------|\n",
    ]
    for r in results:
        sig = "⚠️ Yes" if r["significant"] else "No"
        lines.append(
            f"| {r['threshold_eur']:>15,.0f} | {r['count_below']:>5} | "
            f"{r['count_above']:>5} | {r['ratio']:>5.2f} | "
            f"{r['p_value'] or '—':>7} | {sig:>11} |\n"
        )

    if len(values) < 50:
        lines.append(
            "\n> ⚠️ **Warning:** Fewer than 50 records near thresholds. "
            "Results are illustrative only. Expand dataset before reporting.\n"
        )

    md_path.write_text("".join(lines), encoding="utf-8")
    log.info("Wrote docs/threshold_bunching.md")


if __name__ == "__main__":
    main()
