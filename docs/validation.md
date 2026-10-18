# Validation Report — Phase 5

> Auto-generated and audited by `pipeline/models/validate.py`

## Strategy
In the absence of ground-truth corruption or fraud labels in public procurement data, validation relies on a **multi-pronged label-free validation framework**. Rather than claiming definitive detection accuracy, the validation strategy tests internal stability, layer concordance, proxy convergence, and methodological limitations to establish defensible boundaries for operational triage.

## Results

| Test | Spearman ρ | p-value | Interpretation |
|------|-----------|---------|----------------|
| rank_correlation_composite_vs_anomaly | -0.0801 | 1.06e-15 | Low concordance — scoring layers isolate structurally distinct contract subsets |
| weight_perturbation_stability | 0.9261 | — | High stability (min_rho=0.4914) — rank order robust to weight specification |
| convergent_validity_award_overrun | 0.0307 | 2.17e-03 | Marginal positive correlation (severely constrained by 0.1% base rate) |
| peer_group_rank_stability | 0.0402 | — | Low intra-group correlation expected (within-group variation is target signal) |

## Test Interpretations & Methodological Notes

### TEST 1: Rank Correlation Between Scoring Layers (ρ = -0.0801)
- **Mechanism:** Evaluates rank concordance between the rule-based composite percentile (Phase 4) and the unsupervised ML ensemble anomaly score (Phase 5: Isolation Forest + LOF).
- **Interpretation:** The near-zero rank correlation indicates that the two layers prioritize substantially different subsets of contracts. The composite score targets directional rule-based red flags (single bidding, short window, high HHI), whereas the unsupervised anomaly ensemble isolates multivariate geometric outliers in the 21-feature space regardless of individual indicator direction.
- **Caveat:** Low concordance means the two scores serve as **independent, complementary triage inputs** for human investigators, rather than mutually reinforcing signals. A low correlation does not guarantee that either layer is error-free; each must be evaluated independently by auditors.

### TEST 2: Weight Perturbation Stability (ρ = 0.9261)
- **Mechanism:** Recomputes composite risk ranks across 500 perturbed weight draws sampled from a Dirichlet distribution centered around base heuristic weights.
- **Interpretation:** The mean Spearman rank correlation of 0.9261 (minimum 0.4914) demonstrates that contract prioritization is **structurally insensitive to moderate indicator weight variation**.
- **Caveat:** This stability is a mathematical property of the underlying indicator correlation structure. It demonstrates **weight-insensitivity**, not external construct validity against verified fraud or judicial outcomes.

### TEST 3: Convergent Validity with Held-Out Signal (ρ = 0.0307, p = 0.0022)
- **Mechanism:** Evaluates rank correlation between the ML anomaly score and `ind_award_overrun` (award value exceeding estimated budget), a signal withheld from composite score construction.
- **Interpretation & Power Limitation:** While the positive correlation is statistically significant ($p = 0.0022$), its magnitude is near zero ($\rho = 0.0307$). In this ProZorro sample, only 8 out of 10,000 contracts (0.1%) exhibit an award overrun. Linear rank correlation has minimal statistical power against an indicator that is 99.9% zero. This test is reported transparently as a known limitation of low-prevalence signals.

### TEST 4: Within-Peer-Group Rank Stability (ρ = 0.0402)
- **Mechanism:** Computes Spearman correlation between composite percentile and anomaly score within each peer group with $N \ge 5$ contracts (91 groups).
- **Interpretation:** Near-zero mean within-group correlation confirms that the ML anomaly score is not simply recapitulating within-group composite ranks. Variation within peer cohorts is the intended signal.

---

## Documented Validation Gaps & Honest Limitations

1. **Absence of Ground-Truth Labels:**
   No judicial, audit, or investigative fraud determinations exist in the open dataset. All model outputs represent risk indicators for investigative prioritization, not proof of wrongdoing or automated sanctions.

2. **Entity Resolution Validation Coverage vs. Precision/Recall:**
   The deterministic state registry pass achieved **99.6% linkage coverage** (matching parties to official EDRPOU or IPN codes). However, **precision and recall against a hand-labeled ground-truth sample have not been formally evaluated**. Undetected merge errors or false linkages could introduce bias into buyer-level concentration metrics (Supplier HHI and repeat-winner rates).

3. **Absence of Qualitative Ground-Truth Review (False-Positive Rate):**
   The top 30–50 flagged contracts (highest composite risk and highest anomaly scores) have not yet undergone manual qualitative review against original procurement notices, tender dossiers, or audit agency records. Consequently, an empirical false-positive rate cannot be asserted.

4. **Single-Month Peacetime Scope:**
   The current evaluation covers June 2021 (10,000 tenders). Multi-year longitudinal data is required to evaluate temporal stability and model drift across shifting economic and regulatory regimes.

---
*Dataset: 10,000 tenders · ProZorro Ukraine · June 2021 · Pipeline version 0.2.0*