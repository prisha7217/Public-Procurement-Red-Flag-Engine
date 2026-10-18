"""
test_bronze.py
--------------
Automated tests for the Phase 2 Bronze Parquet tables produced by
pipeline/parse/flatten.py.

Run with:
    pytest tests/test_bronze.py -v

Tests are deliberately strict: they fail fast with clear messages so
that data quality problems are caught before they propagate to Silver.
"""

import json
import tempfile
from pathlib import Path

import pandas as pd
import pytest

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

ROOT = Path(__file__).parents[1]
INTERIM = ROOT / "data" / "interim"


def _load(name: str) -> pd.DataFrame:
    """Load a Bronze Parquet table by short name."""
    path = INTERIM / f"{name}.parquet"
    if not path.exists():
        pytest.skip(
            f"{name}.parquet not found in data/interim/ — run `make parse` first."
        )
    return pd.read_parquet(path)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture(scope="session")
def tenders():
    return _load("tenders")


@pytest.fixture(scope="session")
def awards():
    return _load("awards")


@pytest.fixture(scope="session")
def tenderers():
    return _load("tenderers")


@pytest.fixture(scope="session")
def parties():
    return _load("parties")


@pytest.fixture(scope="session")
def contracts():
    return _load("contracts")


@pytest.fixture(scope="session")
def releases():
    return _load("releases")


# ---------------------------------------------------------------------------
# tenders.parquet
# ---------------------------------------------------------------------------

class TestTenders:
    REQUIRED_COLUMNS = [
        "ocid", "release_date", "title", "status",
        "procurement_method", "value_amount", "value_currency",
        "tender_period_start", "tender_period_end",
        "number_of_tenderers", "buyer_id", "buyer_name",
        "cpv_id", "main_procurement_category",
    ]

    def test_row_count_positive(self, tenders):
        assert len(tenders) > 0, "tenders.parquet is empty"

    def test_required_columns_present(self, tenders):
        missing = [c for c in self.REQUIRED_COLUMNS if c not in tenders.columns]
        assert not missing, f"Missing columns in tenders: {missing}"

    def test_ocid_not_null(self, tenders):
        null_count = tenders["ocid"].isna().sum()
        assert null_count == 0, f"{null_count} rows have null ocid in tenders"

    def test_no_duplicate_ocids(self, tenders):
        dupes = tenders["ocid"].duplicated().sum()
        assert dupes == 0, (
            f"{dupes} duplicate ocids in tenders — dedup failed"
        )

    def test_release_date_parseable(self, tenders):
        if "release_date" not in tenders.columns:
            pytest.skip("release_date column absent")
        parsed = pd.to_datetime(tenders["release_date"], errors="coerce", utc=True)
        fail_rate = parsed.isna().mean()
        assert fail_rate < 0.5, (
            f"{fail_rate:.1%} of release_date values could not be parsed as dates"
        )

    def test_tender_period_dates_parseable(self, tenders):
        for col in ["tender_period_start", "tender_period_end"]:
            if col not in tenders.columns:
                continue
            non_null = tenders[col].dropna()
            if len(non_null) == 0:
                continue
            parsed = pd.to_datetime(non_null, errors="coerce", utc=True)
            bad = parsed.isna().sum()
            assert bad == 0, f"{bad} unparseable values in {col}"

    def test_value_amount_non_negative(self, tenders):
        non_null = tenders["value_amount"].dropna()
        if len(non_null) == 0:
            pytest.skip("No non-null value_amount rows to test")
        neg = (non_null < 0).sum()
        assert neg == 0, f"{neg} rows have negative value_amount in tenders"

    def test_number_of_tenderers_non_negative(self, tenders):
        non_null = tenders["number_of_tenderers"].dropna()
        if len(non_null) == 0:
            pytest.skip("No non-null number_of_tenderers rows to test")
        neg = (non_null < 0).sum()
        assert neg == 0, f"{neg} rows have negative number_of_tenderers"

    def test_procurement_method_coverage(self, tenders):
        """At least 80% of rows should have a procurement method."""
        if "procurement_method" not in tenders.columns:
            pytest.skip("procurement_method column absent")
        filled = tenders["procurement_method"].notna().mean()
        assert filled >= 0.80, (
            f"procurement_method fill rate is {filled:.1%}, expected ≥ 80%"
        )

    def test_buyer_id_coverage(self, tenders):
        """At least 90% of rows should have a buyer_id (per audit threshold)."""
        if "buyer_id" not in tenders.columns:
            pytest.skip("buyer_id column absent")
        filled = tenders["buyer_id"].notna().mean()
        assert filled >= 0.90, (
            f"buyer_id fill rate is {filled:.1%}, expected ≥ 90%"
        )


# ---------------------------------------------------------------------------
# awards.parquet
# ---------------------------------------------------------------------------

class TestAwards:
    REQUIRED_COLUMNS = [
        "ocid", "award_id", "status", "date",
        "value_amount", "value_currency",
        "supplier_ids", "supplier_names", "supplier_count",
    ]

    def test_required_columns_present(self, awards):
        missing = [c for c in self.REQUIRED_COLUMNS if c not in awards.columns]
        assert not missing, f"Missing columns in awards: {missing}"

    def test_ocid_not_null(self, awards):
        if len(awards) == 0:
            pytest.skip("awards table is empty (no awards in sample)")
        null_count = awards["ocid"].isna().sum()
        assert null_count == 0, f"{null_count} rows have null ocid in awards"

    def test_supplier_count_non_negative(self, awards):
        if len(awards) == 0:
            pytest.skip("awards table is empty")
        neg = (awards["supplier_count"] < 0).sum()
        assert neg == 0, f"{neg} rows have negative supplier_count"

    def test_award_date_parseable(self, awards):
        if len(awards) == 0 or "date" not in awards.columns:
            pytest.skip("awards table is empty or has no date column")
        non_null = awards["date"].dropna()
        if len(non_null) == 0:
            pytest.skip("No non-null award dates to test")
        parsed = pd.to_datetime(non_null, errors="coerce", utc=True)
        bad = parsed.isna().sum()
        assert bad == 0, f"{bad} unparseable award dates"

    def test_value_amount_coverage(self, awards):
        """At least 60% of award rows should have a value (per audit threshold)."""
        if len(awards) == 0:
            pytest.skip("awards table is empty")
        filled = awards["value_amount"].notna().mean()
        assert filled >= 0.60, (
            f"awards value_amount fill rate is {filled:.1%}, expected ≥ 60%"
        )


# ---------------------------------------------------------------------------
# tenderers.parquet
# ---------------------------------------------------------------------------

class TestTenderers:
    REQUIRED_COLUMNS = ["ocid", "party_id", "party_name", "party_scheme"]

    def test_required_columns_present(self, tenderers):
        missing = [c for c in self.REQUIRED_COLUMNS if c not in tenderers.columns]
        assert not missing, f"Missing columns in tenderers: {missing}"

    def test_ocid_not_null(self, tenderers):
        if len(tenderers) == 0:
            pytest.skip("tenderers table is empty")
        null_count = tenderers["ocid"].isna().sum()
        assert null_count == 0, f"{null_count} null ocids in tenderers"


# ---------------------------------------------------------------------------
# parties.parquet
# ---------------------------------------------------------------------------

class TestParties:
    REQUIRED_COLUMNS = [
        "ocid", "party_id", "party_name", "party_scheme", "roles"
    ]

    def test_required_columns_present(self, parties):
        missing = [c for c in self.REQUIRED_COLUMNS if c not in parties.columns]
        assert not missing, f"Missing columns in parties: {missing}"


# ---------------------------------------------------------------------------
# contracts.parquet
# ---------------------------------------------------------------------------

class TestContracts:
    REQUIRED_COLUMNS = [
        "ocid", "contract_id", "award_id", "status",
        "date_signed", "value_amount", "value_currency",
    ]

    def test_required_columns_present(self, contracts):
        missing = [c for c in self.REQUIRED_COLUMNS if c not in contracts.columns]
        assert not missing, f"Missing columns in contracts: {missing}"

    def test_ocid_not_null(self, contracts):
        if len(contracts) == 0:
            pytest.skip("contracts table is empty")
        null_count = contracts["ocid"].isna().sum()
        assert null_count == 0, f"{null_count} null ocids in contracts"


# ---------------------------------------------------------------------------
# releases.parquet
# ---------------------------------------------------------------------------

class TestReleases:
    REQUIRED_COLUMNS = [
        "ocid", "release_id", "date", "tag", "source_line"
    ]

    def test_row_count_positive(self, releases):
        assert len(releases) > 0, "releases.parquet is empty"

    def test_required_columns_present(self, releases):
        missing = [c for c in self.REQUIRED_COLUMNS if c not in releases.columns]
        assert not missing, f"Missing columns in releases: {missing}"

    def test_ocid_not_null(self, releases):
        null_count = releases["ocid"].isna().sum()
        assert null_count == 0, f"{null_count} null ocids in releases"

    def test_no_duplicate_release_ids(self, releases):
        """release_id should be unique where present."""
        non_null = releases["release_id"].dropna()
        dupes = non_null.duplicated().sum()
        assert dupes == 0, (
            f"{dupes} duplicate release_ids in releases"
        )


# ---------------------------------------------------------------------------
# Cross-table consistency
# ---------------------------------------------------------------------------

class TestCrossTable:
    def test_awards_ocids_subset_of_tenders(self, tenders, awards):
        """Every award ocid must exist in tenders."""
        if len(awards) == 0:
            pytest.skip("awards table is empty")
        tender_ocids = set(tenders["ocid"].dropna())
        award_ocids = set(awards["ocid"].dropna())
        orphan = award_ocids - tender_ocids
        assert not orphan, (
            f"{len(orphan)} award ocids have no matching tender. "
            f"Sample: {list(orphan)[:5]}"
        )

    def test_contracts_ocids_subset_of_tenders(self, tenders, contracts):
        """Every contract ocid must exist in tenders."""
        if len(contracts) == 0:
            pytest.skip("contracts table is empty")
        tender_ocids = set(tenders["ocid"].dropna())
        contract_ocids = set(contracts["ocid"].dropna())
        orphan = contract_ocids - tender_ocids
        assert not orphan, (
            f"{len(orphan)} contract ocids have no matching tender. "
            f"Sample: {list(orphan)[:5]}"
        )

    def test_releases_cover_all_tenders(self, tenders, releases):
        """Every tender ocid should appear at least once in releases."""
        tender_ocids = set(tenders["ocid"].dropna())
        release_ocids = set(releases["ocid"].dropna())
        missing = tender_ocids - release_ocids
        assert not missing, (
            f"{len(missing)} tender ocids absent from releases table. "
            f"Sample: {list(missing)[:5]}"
        )


# ---------------------------------------------------------------------------
# Unit tests for the extraction functions (no Parquet needed)
# ---------------------------------------------------------------------------

class TestExtractionFunctions:
    """
    White-box unit tests that call the flatten module's helper functions
    directly against synthetic OCDS records.
    """

    @pytest.fixture(autouse=True)
    def import_flatten(self):
        """Import the flatten module from the pipeline."""
        import importlib.util, sys
        spec = importlib.util.spec_from_file_location(
            "flatten",
            ROOT / "pipeline" / "parse" / "flatten.py",
        )
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        self.flatten = mod

    def _make_record(self, **kwargs) -> dict:
        base = {
            "ocid": "ocds-test-001",
            "id": "rel-001",
            "date": "2021-06-15T10:00:00Z",
            "tag": ["tender"],
            "procurementMethod": "open",
            "buyer": {"id": "UA-EDR-12345", "name": "Test Buyer"},
            "tender": {
                "status": "complete",
                "numberOfTenderers": 3,
                "value": {"amount": 100000, "currency": "UAH"},
                "tenderPeriod": {
                    "startDate": "2021-06-01T00:00:00Z",
                    "endDate": "2021-06-20T00:00:00Z",
                },
                "items": [
                    {
                        "classification": {
                            "id": "45200000",
                            "description": "Construction works",
                        }
                    }
                ],
            },
            "awards": [
                {
                    "id": "award-001",
                    "status": "active",
                    "date": "2021-07-01T00:00:00Z",
                    "value": {"amount": 98000, "currency": "UAH"},
                    "suppliers": [
                        {"id": "UA-EDR-99999", "name": "Winner Corp"}
                    ],
                }
            ],
        }
        base.update(kwargs)
        return base

    def test_extract_tender_row_basic(self):
        rec = self._make_record()
        row = self.flatten._extract_tender_row(rec)
        assert row["ocid"] == "ocds-test-001"
        assert row["procurement_method"] == "open"
        assert row["number_of_tenderers"] == 3
        assert row["value_amount"] == 100000.0
        assert row["buyer_id"] == "UA-EDR-12345"
        assert row["cpv_id"] == "45200000"

    def test_extract_tender_row_missing_fields(self):
        """Missing optional fields should produce None, not raise."""
        rec = {"ocid": "ocds-minimal-001"}
        row = self.flatten._extract_tender_row(rec)
        assert row["ocid"] == "ocds-minimal-001"
        assert row["value_amount"] is None
        assert row["number_of_tenderers"] is None

    def test_extract_awards_basic(self):
        rec = self._make_record()
        rows = self.flatten._extract_awards(rec)
        assert len(rows) == 1
        assert rows[0]["award_id"] == "award-001"
        assert rows[0]["value_amount"] == 98000.0
        assert rows[0]["supplier_ids"] == "UA-EDR-99999"
        assert rows[0]["supplier_count"] == 1

    def test_extract_awards_empty(self):
        rec = {"ocid": "ocds-no-awards", "awards": []}
        rows = self.flatten._extract_awards(rec)
        assert rows == []

    def test_extract_tenderers_basic(self):
        rec = {
            "ocid": "ocds-test-002",
            "tender": {
                "tenderers": [
                    {"id": "UA-EDR-11111", "name": "Bidder A"},
                    {"id": "UA-EDR-22222", "name": "Bidder B"},
                ]
            },
        }
        rows = self.flatten._extract_tenderers(rec)
        assert len(rows) == 2
        assert rows[0]["party_id"] == "UA-EDR-11111"

    def test_extract_release_row(self):
        rec = self._make_record()
        row = self.flatten._extract_release_row(rec, line_no=42)
        assert row["ocid"] == "ocds-test-001"
        assert row["release_id"] == "rel-001"
        assert row["source_line"] == 42
        assert "tender" in row["tag"]

    def test_run_on_minimal_jsonl(self):
        """End-to-end: run() on a tiny synthetic JSONL and check outputs."""
        records = [
            {
                "ocid": f"ocds-test-{i:03d}",
                "id": f"rel-{i:03d}",
                "date": "2021-07-01T00:00:00Z",
                "tag": ["tender"],
                "procurementMethod": "open",
                "buyer": {"id": f"UA-{i}", "name": f"Buyer {i}"},
                "tender": {
                    "status": "complete",
                    "numberOfTenderers": i + 1,
                    "value": {"amount": 1000 * (i + 1), "currency": "UAH"},
                },
                "awards": [],
            }
            for i in range(10)
        ]

        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            input_file = tmp / "test.jsonl"
            output_dir = tmp / "interim"

            with input_file.open("w", encoding="utf-8") as f:
                for r in records:
                    f.write(json.dumps(r) + "\n")

            counts = self.flatten.run(input_file, output_dir)

            assert counts["tenders"] == 10
            assert counts["releases"] == 10
            assert counts["awards"] == 0

            tenders_df = pd.read_parquet(output_dir / "tenders.parquet")
            assert list(tenders_df["ocid"].sort_values()) == sorted(
                f"ocds-test-{i:03d}" for i in range(10)
            )
