---
title: "Isolation Forest and Outlier Ensembling"
type: concept
tags: [anomaly-detection, isolation-forest, local-outlier-factor, unsupervised-ml, phase-5]
sources: []
last_updated: 2026-10-18
---

# Isolation Forest and Outlier Ensembling

## What It Is

**Isolation Forest (IF)** is an unsupervised anomaly detection algorithm based on decision trees. Rather than modeling the normal data distribution or computing pairwise point distances, it isolates anomalies by randomly selecting a feature and randomly splitting value ranges between the minimum and maximum of that feature. 

Because anomalous data points are few and feature-atypical, they require fewer random recursive partitions to isolate from the rest of the dataset. Their average path length from root to leaf in an ensemble of isolation trees is significantly shorter than that of nominal points.

In our procurement pipeline, we ensemble Isolation Forest with **Local Outlier Factor (LOF)**, a density-based algorithm that measures the local deviation of a given tender relative to its $k$-nearest neighbors.

## Why It Matters for This Project

The rule-based composite score ([[concepts/composite-score]]) evaluates indicators linearly against pre-defined peer group percentiles. However:
1. **Multivariate non-linear interactions:** A contract might not be in the 95th percentile on any single indicator, but may exhibit an unusual combination (e.g., slightly compressed window + elevated supplier HHI + moderately high value for that buyer) that never occurs in normal procurement.
2. **Complementary validation:** Comparing unsupervised ML anomaly flags with rule-based composite risk tiers enables convergent validity testing ([[concepts/validation-without-labels]]) without ground-truth labels.
3. **Robustness to high dimensions:** Isolation Forest scales with sub-linear complexity $O(n \log n)$ and is insensitive to irrelevant or collinear features compared to distance-based methods.

## Technical Details

### 1. Isolation Forest Scoring
- **Ensemble size:** $T = 200$ isolation trees.
- **Contamination rate:** Set conservatively to $\alpha = 0.05$ during model fitting.
- **Anomaly score mapping:** The raw decision function $s(x, n) = 2^{-\frac{E(h(x))}{c(n)}}$ is inverted and mapped into a unit interval $[0, 1]$ where 1.0 represents the most anomalous contract.

### 2. Local Outlier Factor (LOF)
- **Neighbors:** $k = 20$.
- **Distance metric:** Euclidean distance across RobustScaled feature vectors.
- Raw negative outlier factors are inverted and scaled to $[0, 1]$.

### 3. Ensemble Scoring
The final anomaly score is a weighted ensemble:
$$S_{\text{ensemble}} = 0.6 \cdot S_{\text{IF}} + 0.4 \cdot S_{\text{LOF}}$$
Tenders in the top 10% ($p90$) of $S_{\text{ensemble}}$ are flagged with `anomaly_flag = True`.

## Innocent Explanations / Caveats

1. **Unique legitimate tenders:** Specialized technical procurements (e.g., custom medical equipment, power grid engineering) legitimately feature unique procurement methods, specialized bidders, and long execution timelines, which tree partitions quickly isolate as outliers without indicating corrupt intent.
2. **Emergency or crisis spending:** As observed under wartime ProZorro regulations (CMU Resolution 1178), legal direct negotiations produce clusters of single-bidder, non-open awards that unsupervised algorithms might treat as anomalous if baseline distributions shift.
3. **Scale sensitivity:** Features must be scaled with `RobustScaler` (median and IQR) rather than standard scaling to avoid extreme contract value outliers distorting partition distributions.

## Sources
- [[sources/fazekas-corruption-risk-indicators]]
- [[sources/ocp-red-flags-guidance]]

## Related Concepts
- [[concepts/composite-score]]
- [[concepts/lightgbm-shap]]
- [[concepts/validation-without-labels]]
- [[concepts/peer-normalization]]
