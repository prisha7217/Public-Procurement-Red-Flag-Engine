# Public Procurement Red-Flag Engine — Makefile
# Usage: make <target>
# All targets are idempotent. Run `make all` to rebuild from raw data.

PYTHON     := python
PYTEST     := pytest
STREAMLIT  := streamlit

.PHONY: all ingest parse clean resolve indicators models validate dashboard lint help

## all: Full rebuild from raw data to dashboard-ready outputs
all: ingest parse clean indicators models validate

## ingest: Download raw OCDS bulk files (idempotent)
ingest:
	$(PYTHON) pipeline/ingest/download.py

## parse: Bronze tables — parse OCDS JSON into relational Parquet
parse:
	$(PYTHON) pipeline/parse/flatten.py

## clean: Silver tables — deduplicate, type, normalize, resolve entities
clean:
	$(PYTHON) pipeline/clean/deduplicate.py
	$(PYTHON) pipeline/clean/normalize.py
	$(PYTHON) pipeline/resolve/entity_resolution.py

## indicators: Gold tables — compute all red-flag indicators and peer scores
indicators:
	$(PYTHON) pipeline/indicators/compute.py

## models: Anomaly detection + competition-expectation model
models:
	$(PYTHON) pipeline/models/anomaly.py
	$(PYTHON) pipeline/models/competition.py

## validate: Run automated data quality tests (pandera + pytest)
validate:
	$(PYTEST) tests/ -v

## dashboard: Launch the Streamlit dashboard locally
dashboard:
	$(STREAMLIT) run app/Home.py

## lint: Check Python code style (ruff)
lint:
	ruff check pipeline/ app/ tests/

## help: Show this help message
help:
	@grep -E '^## ' Makefile | sed 's/## //'
