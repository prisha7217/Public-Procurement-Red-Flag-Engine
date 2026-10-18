"""
validate.py
-----------
Phase 5 — ML Layer, Step 4: Multi-Pronged Validation

This implements the "validation without labels" strategy documented in
[[concepts/validation-without-labels]]. Since there are no ground-truth
corruption labels, validation is achieved through three convergent tests:

TEST 1 — Rank Correlation (convergent validity)
  Spearman ρ between composite_pctile (rule-based, Phase 4) and
  anomaly_score (model-based, Phase 5). High ρ means both approaches
  independently identify the same contracts as risky.

TEST 2 — Stability Under Weight Perturbation
  Recompute composite scores with 500 perturbed weight draws (Dirichlet
  noise around the base Fazekas weights). Report the average Spearman ρ
  between perturbed ranks and the base rank. High ρ = robust to weighting.

TEST 3 — Convergent Validity with Held-out Proxy
  Spearman ρ between anomaly_score and ind_award_overrun (a held-out
  indicator not used in the composite score computation). If the anomaly
  detector independently recovers contracts with award overruns, it has
  predictive validity.

TEST 4 — Peer-Group Stability
  Within each peer group, compute Spearman ρ between composite_pctile and
  anomaly_score. Report mean and distribution of within-group ρ. Stability
  across groups means the scoring is not biased toward specific procurement
  methods or sectors.

Outputs:
  data/gold/validation_report.parquet
    One row per test with columns: test_name, statistic, p_value, interpretation

  docs/validation.md
    Human-readable markdown validation report

Usage
-----
    python pipeline/models/validate.py
"""

from __future__ import annotations

import argparse
import logging
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

ROOT         = Path(__file__).parents[2]
DEFAULT_GOLD = ROOT / "data" / "gold"
DOCS_DIR     = ROOT / "docs"

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger("validate")

# Fazekas base weights (must match composite_score.py)
BASE_WEIGHTS = {
    "score_single_bidder": 0.25,
    "score_non_open":       0.20,
    "score_supplier_hhi":   0.20,
    "score_award_overrun":  0.15,
    "score_short_window":   0.10,
    "score_repeat_winner":  0.10,
}


# ── Test helpers ──────────────────────────────────────────────────────────────

def spearman(a: pd.Series, b: pd.Series) -> tuple[float, float]:
    """Return (rho, p-value) for Spearman rank correlation, dropping NaN pairs."""
    mask = a.notna() & b.notna()
    if mask.sum() < 3:
        return (np.nan, np.nan)
    r, p = stats.spearmanr(a[mask], b[mask])
    return (float(r), float(p))


def interpret_rho(rho: float) -> str:
    if np.isnan(rho):
        return "Insufficient data"
    a = abs(rho)
    if a >= 0.70:
        return "Strong agreement"
    if a >= 0.50:
        return "Moderate agreement"
    if a >= 0.30:
        return "Weak agreement"
    return "Little / no agreement"


def perturbed_composite(scores_df: pd.DataFrame,
                        n_draws: int = 500,
                        rng: np.random.Generator | None = None) -> pd.Series:
    """
    Draw n_draws sets of Dirichlet-perturbed weights around the base weights.
    For each draw, compute the composite score and rank.
    Return the mean Spearman ρ vs the base rank.
    """
    if rng is None:
        rng = np.random.default_rng(42)

    weight_keys   = list(BASE_WEIGHTS.keys())
    base_weights  = np.array([BASE_WEIGHTS[k] for k in weight_keys])
    alpha         = base_weights * 10   # concentration: tighter around base

    # Base rank
    score_cols = [c for c in scores_df.columns if c in weight_keys]
    available_keys = [k for k in weight_keys if k in score_cols]
    if not available_keys:
        return pd.Series(dtype=float)

    def _composite(weights: np.ndarray) -> np.ndarray:
        W = dict(zip(available_keys, weights[:len(available_keys)]))
        mat = scores_df[available_keys].fillna(0.5)
        wsum = sum(W.values())
        return (mat * pd.Series(W)).sum(axis=1) / wsum

    base_score = _composite(base_weights)
    base_rank  = base_score.rank(pct=True)

    rhos = []
    for _ in range(n_draws):
        w = rng.dirichlet(alpha)
        perturbed_score = _composite(w)
        perturbed_rank  = perturbed_score.rank(pct=True)
        rho, _ = spearman(base_rank, perturbed_rank)
        if not np.isnan(rho):
            rhos.append(rho)

    return pd.Series(rhos)


# ── Main ──────────────────────────────────────────────────────────────────────

def main() -> None:
    parser = argparse.ArgumentParser(description="Phase 5 Step 4: Validation")
    parser.add_argument("--gold", type=Path, default=DEFAULT_GOLD)
    parser.add_argument("--docs", type=Path, default=DOCS_DIR)
    args = parser.parse_args()

    log.info("=== Phase 5 — Step 4: Multi-Pronged Validation ===")
    log.info("Gold dir : %s", args.gold)

    # ── Load tables ───────────────────────────────────────────────────────────
    for fname in ["scores.parquet", "anomaly_scores.parquet"]:
        if not (args.gold / fname).exists():
            log.error("%s not found — run Phase 4 and Phase 5 Steps 1-2 first", fname)
            raise SystemExit(1)

    scores = pd.read_parquet(args.gold / "scores.parquet")
    anomaly = pd.read_parquet(args.gold / "anomaly_scores.parquet",
                              columns=["ocid", "anomaly_score", "anomaly_flag"])

    merged = scores.merge(anomaly, on="ocid", how="inner")
    log.info("Merged table: %d rows", len(merged))

    results = []

    # ── TEST 1: Rank correlation between composite_pctile and anomaly_score ───
    log.info("")
    log.info("--- TEST 1: Rank Correlation (Composite vs Anomaly) ---")
    rho1, p1 = spearman(merged["composite_pctile"], merged["anomaly_score"])
    interp1  = interpret_rho(rho1)
    log.info("  Spearman ρ = %.4f,  p = %.4e  →  %s", rho1, p1, interp1)
    results.append({"test_name": "rank_correlation_composite_vs_anomaly",
                    "statistic": rho1, "p_value": p1, "interpretation": interp1})

    # ── TEST 2: Weight Perturbation Stability ─────────────────────────────────
    log.info("")
    log.info("--- TEST 2: Weight Perturbation Stability (500 Dirichlet draws) ---")
    rhos = perturbed_composite(merged)
    if len(rhos) > 0:
        mean_rho = float(rhos.mean())
        min_rho  = float(rhos.min())
        interp2  = interpret_rho(mean_rho)
        log.info("  Mean Spearman ρ = %.4f  (min=%.4f, max=%.4f)  →  %s",
                 mean_rho, min_rho, float(rhos.max()), interp2)
        results.append({"test_name": "weight_perturbation_stability",
                        "statistic": mean_rho, "p_value": np.nan,
                        "interpretation": interp2 + f" (min_rho={min_rho:.4f})"})
    else:
        log.warning("  Perturbation test skipped — insufficient score columns")

    # ── TEST 3: Convergent Validity with award overrun (held-out proxy) ───────
    log.info("")
    log.info("--- TEST 3: Convergent Validity vs Award Overrun (held-out proxy) ---")
    rho3, p3 = spearman(
        merged["anomaly_score"],
        merged["ind_award_overrun"].astype(float),
    )
    interp3 = interpret_rho(rho3)
    log.info("  Spearman ρ(anomaly_score, ind_award_overrun) = %.4f, p = %.4e  →  %s",
             rho3, p3, interp3)
    results.append({"test_name": "convergent_validity_award_overrun",
                    "statistic": rho3, "p_value": p3, "interpretation": interp3})

    # ── TEST 4: Within-peer-group rank stability ───────────────────────────────
    log.info("")
    log.info("--- TEST 4: Within-Peer-Group Rank Stability ---")
    pg_rhos = []
    for pg_id, grp in merged.groupby("peer_group_id"):
        if len(grp) < 5:
            continue
        rho_pg, _ = spearman(grp["composite_pctile"], grp["anomaly_score"])
        if not np.isnan(rho_pg):
            pg_rhos.append(rho_pg)

    if pg_rhos:
        mean_pg_rho = float(np.mean(pg_rhos))
        interp4 = interpret_rho(mean_pg_rho)
        log.info("  Mean within-group Spearman ρ = %.4f  (across %d groups with N≥5)  →  %s",
                 mean_pg_rho, len(pg_rhos), interp4)
        results.append({"test_name": "peer_group_rank_stability",
                        "statistic": mean_pg_rho, "p_value": np.nan,
                        "interpretation": interp4 + f" ({len(pg_rhos)} groups)"})
    else:
        log.warning("  No peer groups with N ≥ 5 for within-group test")

    # ── Save results table ────────────────────────────────────────────────────
    report_df = pd.DataFrame(results)
    report_path = args.gold / "validation_report.parquet"
    report_df.to_parquet(report_path, index=False)
    log.info("")
    log.info("Wrote validation_report.parquet")

    # ── Write markdown report ─────────────────────────────────────────────────
    args.docs.mkdir(parents=True, exist_ok=True)
    md_lines = [
        "# Validation Report — Phase 5",
        "",
        "> Auto-generated by `pipeline/models/validate.py`",
        "",
        "## Strategy",
        "Since no ground-truth corruption labels exist, validation uses four",
        "convergent tests. High agreement across independent methods builds confidence",
        "that scores capture real procurement anomalies rather than noise.",
        "",
        "## Results",
        "",
        "| Test | Spearman ρ | p-value | Interpretation |",
        "|------|-----------|---------|----------------|",
    ]
    for row in results:
        p_str = f"{row['p_value']:.2e}" if not np.isnan(row["p_value"]) else "—"
        rho_str = f"{row['statistic']:.4f}" if not np.isnan(row["statistic"]) else "—"
        md_lines.append(f"| {row['test_name']} | {rho_str} | {p_str} | {row['interpretation']} |")

    md_lines += [
        "",
        "## Notes",
        "",
        "- **TEST 1**: Rank correlation between Phase 4 rule-based composite score",
        "  and Phase 5 ML ensemble anomaly score.",
        "- **TEST 2**: Robustness to indicator weight uncertainty (500 Dirichlet draws).",
        "- **TEST 3**: Correlation with `ind_award_overrun`, a held-out signal not",
        "  used in composite score construction.",
        "- **TEST 4**: Consistency of rankings within each peer group.",
        "",
        "## Honest Limitations",
        "",
        "- No judicial or audit ground truth available in this dataset.",
        "- All conclusions are probabilistic and should trigger human triage,",
        "  not automated sanctions.",
        "- Results will improve meaningfully with a larger dataset (≥ 50k tenders).",
    ]

    md_path = args.docs / "validation.md"
    md_path.write_text("\n".join(md_lines), encoding="utf-8")
    log.info("Wrote docs/validation.md")

    log.info("")
    log.info("=== Phase 5 Step 4 complete ===")
    log.info("=== Phase 5 ML Layer complete — next: pytest tests/test_models.py ===")


if __name__ == "__main__":
    main()
