# CLAUDE.md — Wiki Schema for Public Procurement Red-Flag Engine

> This file tells Claude (and compatible LLMs) how to maintain this wiki. Read it at the start of every session before touching any wiki files.
>
> This file is identical in content to AGENTS.md — maintained separately for tool compatibility.

---

## Project Overview

This is the LLM-maintained knowledge wiki for the **Public Procurement Red-Flag Engine**, an MSc portfolio data science project. The wiki covers: open contracting data (OCDS), entity resolution, procurement risk indicators, peer normalization, anomaly detection, and responsible use of risk scores.

**The LLM writes and maintains all wiki pages. Prisha curates sources, asks questions, and directs analysis. Prisha never edits wiki pages directly.**

---

## Directory Structure

```
wiki/
  index.md          # Master catalog — always update after any page change
  log.md            # Append-only chronological record — always update
  overview.md       # High-level synthesis — update after major ingestion batches
  sources/          # One page per paper, report, or reference ingested
  concepts/         # Technical and domain concept pages
  entities/         # Publisher profiles, organizations
  questions/        # Open research questions
  data/             # Publisher audits, field-completeness reports
  connections/      # Synthesis pages linking concepts across sources
  _templates/       # Page templates (read-only reference)

raw/                # Immutable source documents — LLM reads, never writes
output/             # Analysis outputs from LLM-user interactions
infranodus/         # Knowledge graph ontology files (one per wiki folder)
todos/              # Prioritized research workstreams
```

---

## Page Templates

### Source Summary (`wiki/sources/<kebab-case-title>.md`)

```markdown
---
title: "<Full title>"
type: source
date_ingested: YYYY-MM-DD
source_url: ""
authors: ""
year: YYYY
tags: []
status: ingested
---

# <Title>

## One-Sentence Summary

## Key Takeaways
- 

## Concepts Referenced
- [[concepts/...]]

## Quotes Worth Preserving

## Contradictions with Existing Wiki

## Open Questions Raised
- → [[questions/...]]
```

### Concept Page (`wiki/concepts/<kebab-case-concept>.md`)

```markdown
---
title: "<Concept name>"
type: concept
tags: []
sources: []
last_updated: YYYY-MM-DD
---

# <Concept Name>

## What It Is
(Plain-language definition)

## Why It Matters for This Project
(Specific relevance to the pipeline)

## Technical Details
(Formulas, algorithms, implementation notes)

## Innocent Explanations / Caveats
(Important counterarguments)

## Sources
- [[sources/...]]

## Related Concepts
- [[concepts/...]]
```

### Entity Page (`wiki/entities/<kebab-case-name>.md`)

```markdown
---
title: "<Entity name>"
type: entity
entity_type: publisher | organization | tool
tags: []
last_updated: YYYY-MM-DD
---

# <Entity Name>

## What It Is

## Relevance to This Project

## Key Facts / Data Points

## Links / References
```

### Question Page (`wiki/questions/<kebab-case-question>.md`)

```markdown
---
title: "<Question>"
type: question
status: open | answered | deferred
priority: high | medium | low
tags: []
opened: YYYY-MM-DD
answered: YYYY-MM-DD
---

# <Question>

## Why This Matters

## Current Best Answer
(Leave blank if unanswered)

## Evidence
- [[sources/...]]

## Related Questions
```

---

## Ingest Workflow

When Prisha adds a new source:

1. Read the source fully
2. Create `wiki/sources/<title>.md` using the source template
3. For each new concept mentioned: check if a concept page exists; create or update it
4. Update `wiki/index.md` — add the source to the Sources table
5. Update `wiki/overview.md` if the source significantly changes the overall picture
6. Append to `wiki/log.md`
7. Check for contradictions with existing pages — if any, note them in the source page and the affected concept page
8. Update `infranodus/sources-ontology.md` — append new relations only, never rewrite

---

## Query Workflow

When Prisha asks a question:

1. Read `wiki/index.md` to find relevant pages
2. Read the relevant pages
3. Synthesize an answer with citations to wiki pages (`[[page]]`)
4. If the answer is valuable and not already captured, file it as a new question page or update the relevant concept page
5. Append to `wiki/log.md`

---

## Lint Workflow (run on request or after every 5 ingests)

Check for:
- Orphan pages (no inbound links from index or other pages)
- Concepts mentioned in sources but lacking a concept page
- Missing cross-references between related pages
- Contradictions between pages
- Stale claims (older sources superseded by newer ones)
- Suggest new questions to investigate

---

## Conventions

- **File naming:** kebab-case (`entity-resolution.md`, not `entityResolution.md`)
- **Wikilinks:** `[[folder/page-name]]` — always include the folder prefix
- **Tone:** precise, technical but accessible — write for a reader with an MSc-level ML background
- **Uncertainty:** explicitly flag uncertain claims with *(unverified)* or *(to confirm)*
- **Dates:** ISO 8601 (`2026-10-18`)
- **Citations:** link to the source page, not the external URL, within the wiki
- **Ontology updates:** append-only to `infranodus/` files; never full rewrites

---

## Autonomy Level

- **Create source summaries:** autonomously after reading a source
- **Create/update concept pages:** autonomously if the concept is well-defined
- **Create entity pages:** ask Prisha first for publishers; autonomous for tools and organizations
- **Update index and log:** always autonomous
- **Delete or merge pages:** always ask Prisha first
