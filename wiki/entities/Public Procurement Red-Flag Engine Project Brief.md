# Public Procurement Red-Flag Engine: Project Brief

*End-to-end data science project for MSc applications · October 2026*

## 1. The project in one paragraph

An end-to-end data science system that ingests open government contracting data (published in the Open Contracting Data Standard, OCDS), cleans it, links the buyers and suppliers that appear under inconsistent names, computes transparent risk indicators for every tender and contract, ranks each one against genuinely comparable peers, and serves the results through an interactive dashboard plus a written methodology.

It does **not** claim to detect corruption. It highlights where the procurement record shows patterns that research associates with elevated risk (little competition, rushed tenders, concentrated winners, inflated contract values) so a human can look closer. Being honest about that line is part of what makes the project credible.

**Resume one-liner (add numbers only once you have real results):** Built an end-to-end procurement risk-analytics pipeline on N open contracting records: entity resolution (precision/recall reported), peer-normalized red-flag indicators, anomaly and competition-expectation models, and a public dashboard with documented limitations.

## 2. What it is trying to achieve

**Central question:** Which tenders and buyers look unusual compared with comparable ones, and why?

**Goals**

- Turn raw, nested, messy procurement records into an explainable risk ranking of contracts and buyers.
- Demonstrate a defensible way to validate a risk score when no ground-truth labels exist.
- Deliver something a non-technical person (a journalist, an auditor, an admissions reader) can explore and understand.

**Non-goals**

- Proving corruption or naming wrongdoers.
- A real-time enforcement tool.
- A supervised “fraud classifier” (there are no reliable fraud labels in open data).

## 3. Why this fits your application

Your current resume is research and ML heavy. This project shows the other half of data science: messy real-world data, entity resolution, metric design, validation without labels, communication, and responsible use. It also connects naturally to your AI ethics interest, because risk scores about real organizations carry real consequences and you have to design for that.

The story you can tell in a statement of purpose: *I can take messy public data to a trustworthy decision-support tool, and I know exactly where its limits are.*

## 4. Background to read first (Week 1, a few hours)

- **OCDS structure:** a contracting process (identified by an *ocid*) has stages: planning, tender, awards, contracts, plus a list of *parties* with roles (buyer, tenderer, supplier). Key fields: number of tenderers, tender period start/end, procurement method, estimated value, award value, contract value, amendments.
- **Literature on procurement risk indicators:** work by Mihály Fazekas and colleagues on single bidding and corruption risk indicators; the DIGIWHIST project; the Open Contracting Partnership’s red-flags guidance. (Verify exact titles and cite them properly in your write-up.)
- **Entity resolution:** the Fellegi-Sunter probabilistic matching model, which the Splink library implements.

## 5. Data sources

### 5.1 Main source

The **Open Contracting Partnership Data Registry** (data.open-contracting.org) lists OCDS datasets from over 100 publishers, downloadable in bulk as JSON, CSV, or Excel. Each dataset has a description of its coverage and its known data quality issues. Read those notes before choosing.

### 5.2 Choosing the publisher (the most important early decision)

Pick **one** publisher for version 1, and build the pipeline so a second one is a configuration change (this is your expansion story).

Selection criteria, checked in a Week 1 audit:

- At least 3 years of coverage (5+ is better) and enough volume (roughly 100,000+ contracts) to form meaningful peer groups.
- **Field completeness** for the fields your indicators need: number of tenderers, tender period dates, procurement method, estimated and award values, buyer and supplier identifiers, a sector classification (e.g., CPV codes), and amendments.
- Stable supplier identifiers (tax or registration numbers), which make entity resolution far more reliable.
- A licence that permits reuse and documentation you can read.

Candidates worth auditing (all need verification, none are guaranteed to qualify): Ukraine’s ProZorro (large, continuously published, but wartime disruption and policy changes after 2022 need careful handling), Georgia (bulk JSON archive), the UK’s Contracts Finder (OCDS API and bulk files; check how often bidder counts are present), and other publishers in the registry.

**Hard rule:** if a publisher does not record the number of bidders, you cannot compute the competition indicators. Drop it.

### 5.3 Optional enrichment (later)

Company registry data (incorporation dates, ownership), classification code reference tables, inflation and exchange-rate series (to compare values across years), public holiday calendars.

### 5.4 Data quality realities to expect

Missing fields, duplicate releases, schema version changes, mixed currencies, placeholder values (a contract value of 0 or 1), name variants for the same company, test tenders, cancelled tenders. Keep a **data issues log**: each issue, how you detected it, what you decided. It becomes a strong section of your write-up.

## 6. Pipeline architecture

```
RAW      immutable bulk files (source URL, date, checksum recorded)
  ↓
BRONZE   parsed, flattened relational tables in Parquet
         (releases, parties, tenders, tenderers, awards, contracts, amendments)
  ↓
SILVER   cleaned and conformed: deduplicated, typed, currency-normalized,
         placeholder values flagged, entity-resolved buyer and supplier tables
  ↓
GOLD     peer-group baselines, indicator tables, risk scores, model outputs
  ↓
SERVING  dashboard, CSV/Parquet exports, methodology page
```

### 6.1 Step by step

1. **Ingestion:** scripted, idempotent downloads. Record where each file came from and when. Never edit raw files.
2. **Parsing and flattening:** convert nested OCDS JSON into relational tables. OCP and Open Data Services maintain tools for working with OCDS (for example *ocdskit* and *flatten-tool*; verify they fit your publisher), or write your own flattening code.
3. **Cleaning:** deduplicate repeated releases; parse and validate dates; convert currencies; flag placeholder and implausible values; remove test and cancelled tenders (documented); keep a record of every row dropped and why.
4. **Entity resolution:** use official identifiers first. For the rest, normalize names (case, punctuation, legal suffixes), generate candidate pairs by *blocking* (shared tokens, region, ID prefix), score similarity (RapidFuzz string similarity, or probabilistic matching with Splink), and cluster. Hand-label a sample of 300-500 candidate pairs to measure precision and recall. Keep an audit table of every merge.
5. **Peer groups:** define comparison groups by procurement method × sector × value band × year (and region type if available). Set a minimum group size with a fallback hierarchy (merge to broader groups when too small). Peer normalization is what stops small rural buyers, specialist purchases, and emergency procedures from being unfairly flagged.
6. **Indicators:** computed at tender/contract level and aggregated to buyer level (Section 7).
7. **Modeling layers:** Section 8.
8. **Data tests:** automated checks (row counts, uniqueness, referential integrity, value ranges) using pandera or Great Expectations, run on every refresh.
9. **Orchestration:** a Makefile or a lightweight workflow tool, with a scheduled GitHub Actions job if you want periodic refreshes.

## 7. The indicators

For each one, document: the definition, why it matters, innocent explanations, and how it is normalized against peers.

**A. Competition**

- *Single bidder:* exactly one tenderer.
- *No open competition:* direct award or restricted procedure share.
- *Low bidder count versus peers.*

**B. Timing and procedure**

- *Short submission window* relative to peers (for example below the 10th percentile for its method, sector, and value band).
- *Procedure type anomalies:* unusually frequent use of non-open procedures by a buyer.

**C. Concentration**

- *Supplier share of a buyer’s spend* and a concentration index (Herfindahl-Hirschman).
- *Repeat winner:* the same supplier winning a high share of a buyer’s contracts over time.

**D. Value and price**

- *Award value relative to estimated value* (suspiciously close, or well above).
- *Post-award value increases* through amendments.
- *Threshold bunching:* contract values clustering just under the limit that triggers a stricter procedure, and *possible contract splitting* (several awards to the same supplier by the same buyer in a short window that sum above the threshold).

**E. Opacity (reported separately, not part of the risk score)**

- Share of key fields missing per buyer. This is a transparency measure, not evidence of wrongdoing, so keep it out of the risk score.

**Innocent explanations to document:** genuine emergencies, specialized goods with few suppliers, small or remote buyers with few local bidders, framework agreements, data entry practices.

## 8. Models and methods

The design principle: **interpretability first, ML as a second opinion.** There are no labels, so heavy black-box models would be both unvalidatable and hard to defend.

**Layer 1: Transparent composite score.** Combine the indicators into a 0-100 risk percentile within each peer group. Start with equal weights, then try literature-informed weights, and run a sensitivity analysis showing how rankings change.

**Layer 2: Unsupervised anomaly detection.** Isolation Forest (and a robust-statistics alternative such as a robust Mahalanobis distance) on peer-normalized indicator vectors. Compare its flags with Layer 1 and explain each flag by its top contributing features.

**Layer 3: Competition-expectation model.** Train gradient boosting (LightGBM) to predict the probability of a single-bidder outcome (or the expected number of bidders) from information known *before* the outcome: procedure, sector, value band, window length, buyer history, season. Use a temporal train/validation/test split, report precision-recall metrics and calibration, and explain with SHAP. Tenders that had a single bidder when the model strongly expected competition are “unexpectedly uncompetitive” and become an additional signal. Keep the single-bidder indicator out of its own feature set to avoid circularity.

**Layer 4 (optional extension): Buyer-supplier network.** Build a graph of who buys from whom, compute concentration and centrality measures, and look for tightly connected clusters of co-bidders.

## 9. How you validate without ground truth

This section is what separates the project from a tutorial.

- **Entity resolution quality:** precision, recall, and F1 on your hand-labeled sample.
- **Convergent validity:** do high-risk scores correlate with independent proxies you *held out* of the score (for example post-award price increases)?
- **Known-case check:** compile publicly reported procurement cases from the country and see where they rank. Small sample, so report it as illustrative, not as a performance figure.
- **Stability:** how much do rankings change across weights, years, and bootstrap resamples of peer groups?
- **Manual review:** read the top 25-50 flagged records and categorize how many have a plausible innocent explanation. This is your honest false-positive estimate.
- **Temporal back-test** of the competition model on later years.
- **Baseline comparison:** show what the full score adds over a naive ranking by single-bidder rate alone.

## 10. Technical stack

- **Language and data:** Python, DuckDB (local analytical SQL engine over Parquet), pandas or Polars. DuckDB handles millions of rows on a laptop, so you do not need Spark or cloud infrastructure.
- **Transformations:** plain SQL or Python; dbt with DuckDB is optional and a nice way to show layered modeling.
- **Entity resolution:** RapidFuzz, Splink.
- **Modeling:** scikit-learn (Isolation Forest), LightGBM, SHAP.
- **Validation and testing:** pandera or Great Expectations, pytest.
- **Graph (optional):** NetworkX.
- **Dashboard:** Streamlit (or Plotly Dash), deployed on Streamlit Community Cloud or Hugging Face Spaces, with precomputed Parquet outputs so it loads fast.
- **Automation:** Makefile plus GitHub Actions.
- **Deliberately excluded:** cloud data lakes and distributed compute. They would be padding at this scale.

## 11. Implementation plan (about 8 weeks, part-time)

- **Week 1: Data audit and go/no-go.** Download candidate datasets, produce a field-completeness report, pick the publisher. *Done when:* you have one chosen dataset and a documented reason. If no candidate has bidder counts and usable dates, stop and choose another publisher before going further.
- **Week 2: Ingestion and parsing.** Raw, bronze tables, first data tests. *Done when:* one command rebuilds bronze from raw.
- **Week 3: Cleaning and entity resolution.** Silver tables, labeled sample, ER metrics. *Done when:* you can state ER precision and recall.
- **Week 4: Peer groups and indicators.** Indicator tables plus descriptive findings. *Done when:* every indicator has a definition, a distribution plot, and an innocent-explanations note.
- **Week 5: Composite score and anomaly layer.** Sensitivity analysis. *Done when:* rankings are reproducible and you can explain any flagged record.
- **Week 6: Competition-expectation model.** Temporal validation and SHAP. *If time is short, this is the layer to cut or simplify.*
- **Week 7: Validation and ethics.** Convergent checks, known cases, manual review, limitations section.
- **Week 8: Dashboard, README, write-up, deployment.** *Done when:* a stranger can open the link, understand it in two minutes, and reproduce the pipeline from the README.

## 12. The final output

The answer to “numbers or dashboard” is both: the **validated numbers are the substance**, and the **dashboard is the presentation layer**.

### 12.1 Numerical outputs

- A contract-level table: identifiers, the value of each indicator, peer-group percentile for each, composite risk percentile, anomaly score, competition-model residual, and a list of which flags fired.
- A buyer-level table aggregating the above, with sample sizes and uncertainty indicators.
- A supplier-level table (concentration, repeat wins), shown only in aggregate form.
- An evaluation report: ER precision/recall, validation correlations, stability results, manual-review false-positive estimate, model metrics.

### 12.2 Dashboard pages

1. **Overview:** contracts analyzed, total value, share flagged, trends over time.
2. **Buyer league table:** filterable by year, sector, and region, with sample size shown so small buyers are not over-read.
3. **Contract drill-down:** the record’s indicators, its percentile versus peers, and a plain-language “why this was flagged.”
4. **Buyer-supplier view:** a relationship graph for a chosen buyer.
5. **Methodology and limitations:** definitions, validation results, innocent explanations.
6. **Data and downloads.**

### 12.3 Illustrative record card (format only, not real results)

> Contract: \[id\] · Peer group: open procedure × works × mid-value × 2024 Composite risk percentile: \[X\] of 100 within peer group Flags: single bidder; submission window in bottom decile for peers Not flagged: price close to estimate, no amendments Possible innocent explanations: \[auto-generated checklist\]

### 12.4 Written deliverables

A README (what it is, how to run it), a 4-8 page methods and findings report, a data issues log, and a short model-card-style note on responsible use.

### 12.5 Suggested repository structure

`data/` (raw, interim, processed, gitignored), `pipeline/` (ingest, clean, resolve, indicators, models), `tests/`, `app/` (dashboard), `docs/` (methods, issues log, validation report), `Makefile`, `README.md`.

## 13. Ethics and responsible use

This section matters for the project and for your application.

- A flag is **not** an accusation. State this on every page that shows a ranking.
- Show sample sizes and uncertainty, and avoid ranking tiny buyers whose scores are noisy.
- Aggregate first. Do not highlight individuals, and think carefully before naming specific companies.
- Open data has coverage gaps (below-threshold contracts are often unpublished) and uneven reporting quality across buyers. Acknowledge that the data reflects what is published, not everything that happened.
- Check whether your indicators penalize certain groups unfairly (small local suppliers, remote regions) and report the result.
- Consider gaming: once published, indicators can be gamed (for example, bunching just under a threshold changes to something else).
- Publish the methodology and limitations openly.

## 14. Risks and mitigations

- **Missing key fields (bidder counts, dates):** audit first; switch publisher if needed.
- **No ground truth:** use the multi-pronged validation plan and phrase results honestly.
- **Entity resolution errors distort concentration metrics:** measure ER quality and show sensitivity.
- **Scope creep (networks, NLP, more countries):** treat as extensions after a working v1.
- **Publisher changes its API or schema:** keep raw files and parsing code versioned.
- **Ethical or reputational misuse:** conservative framing, aggregation, disclaimers.
- **Time:** Week 6 (the ML layer) is the designated cut.

## 15. How it can be expanded

- **Second country or publisher:** a config change if your pipeline is OCDS-generic, enabling cross-country comparison.
- **Company registry enrichment:** flag very new companies winning large contracts; build ownership networks.
- **NLP on tender text:** classify items and benchmark unit prices (a place to use your NLP strength).
- **Graph analytics:** co-bidding networks and community detection for possible bid-rigging patterns.
- **Near-real-time scoring:** score new tenders as they are published through the API.
- **Causal analysis of reforms:** did a policy change affect single-bidding rates? (Links to causal inference.)
- **Release the cleaned dataset and code** for others to reuse, or submit the work to a data-for-policy workshop.

## 16. Presenting it

**Resume bullets (template, fill with real results):**

- Built an end-to-end pipeline processing N OCDS contracting records into a layered Parquet/DuckDB warehouse with automated data-quality tests.
- Developed probabilistic entity resolution for buyers and suppliers (precision X%, recall Y% on a hand-labeled sample).
- Designed K peer-normalized red-flag indicators and a composite score, validated through held-out proxies, stability analysis, and manual review.
- Deployed an interactive dashboard with documented limitations and responsible-use guidance.

**Interview talking points:** why peer normalization matters; how you validated a score with no labels; the hardest data quality issue you hit; why you chose interpretable methods; what you would do about false positives.

## 17. Definition of done, and first steps

**Done means:** a reproducible pipeline, tested data layers, reported ER and validation metrics, a deployed dashboard, a methods write-up with limitations, and a clean public repository.

**This week:**

1. Read the OCDS documentation and one or two papers on procurement risk indicators.
2. Pull 3 candidate datasets from the OCP Data Registry and compute field-completeness for bidder counts, tender dates, values, and supplier identifiers.
3. Choose the publisher, and write down the reason.
