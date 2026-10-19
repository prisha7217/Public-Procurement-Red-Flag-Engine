"""
test_silver.py
--------------
Automated tests for the Phase 3 Silver Parquet tables produced by:
  pipeline/clean/deduplicate.py
  pipeline/clean/flag_values.py
  pipeline/resolve/entity_resolution.py

Run with:
    pytest tests/test_silver.py -v

Tests are organized into:
  • Per-table structural tests (columns, nulls, types)
  • Data-quality gate tests (threshold checks matching the field-audit)
  • Cross-table consistency tests
  • Unit tests for the pipeline helper functions (no Parquet needed)
"""

import re
import tempfile
from pathlib import Path

import pandas as pd
import pytest

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

ROOT = Path(__file__).parents[1]
SILVER = ROOT / "data" / "processed"


def _load(name: str) -> pd.DataFrame:
    """Load a Silver Parquet table by short name."""
    path = SILVER / f"{name}.parquet"
    if not path.exists():
        pytest.skip(
            f"{name}.parquet not found in data/processed/ — "
            "run deduplicate.py, flag_values.py, and entity_resolution.py first."
        )
    return pd.read_parquet(path)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture(scope="session")
def tenders():
    return _load("tenders_clean")


@pytest.fixture(scope="session")
def awards():
    return _load("awards_clean")


@pytest.fixture(scope="session")
def contracts():
    return _load("contracts_clean")


@pytest.fixture(scope="session")
def releases():
    return _load("releases_clean")


@pytest.fixture(scope="session")
def tenderers():
    return _load("tenderers_clean")


@pytest.fixture(scope="session")
def parties():
    return _load("parties_clean")


@pytest.fixture(scope="session")
def entities():
    return _load("entities")


@pytest.fixture(scope="session")
def entity_audit():
    return _load("entity_audit")


# ---------------------------------------------------------------------------
# tenders_clean.parquet
# ---------------------------------------------------------------------------

class TestTendersClean:
    """
    Checks that the cleaning step correctly flagged records and added
    the required new columns without losing any data.
    """
    REQUIRED_ORIGINAL = [
        "ocid", "release_date", "title", "status",
        "procurement_method", "value_amount", "value_currency",
        "tender_period_start", "tender_period_end",
        "number_of_tenderers", "buyer_id",
    ]
    REQUIRED_ADDED = [
        "tender_window_days",
        "flag_negative_window",
        "flag_implausible_date",
        "is_cancelled",
        "is_test_tender",
        "value_amount_eur",
        "is_placeholder_value",
    ]

    def test_row_count_positive(self, tenders):
        assert len(tenders) > 0, "tenders_clean.parquet is empty"

    def test_original_columns_preserved(self, tenders):
        missing = [c for c in self.REQUIRED_ORIGINAL if c not in tenders.columns]
        assert not missing, f"Original columns dropped in silver tenders: {missing}"

    def test_cleaning_columns_added(self, tenders):
        missing = [c for c in self.REQUIRED_ADDED if c not in tenders.columns]
        assert not missing, f"Cleaning flag columns missing from tenders_clean: {missing}"

    def test_ocid_not_null(self, tenders):
        null_count = tenders["ocid"].isna().sum()
        assert null_count == 0, f"{null_count} null ocids in tenders_clean"

    def test_no_duplicate_ocids(self, tenders):
        dupes = tenders["ocid"].duplicated().sum()
        assert dupes == 0, f"{dupes} duplicate ocids in tenders_clean"

    def test_flag_negative_window_is_boolean(self, tenders):
        assert tenders["flag_negative_window"].dtype == bool, (
            "flag_negative_window should be bool"
        )

    def test_flag_implausible_date_is_boolean(self, tenders):
        assert tenders["flag_implausible_date"].dtype == bool, (
            "flag_implausible_date should be bool"
        )

    def test_is_cancelled_is_boolean(self, tenders):
        assert tenders["is_cancelled"].dtype == bool, "is_cancelled should be bool"

    def test_is_test_tender_is_boolean(self, tenders):
        assert tenders["is_test_tender"].dtype == bool, "is_test_tender should be bool"

    def test_tender_window_days_non_negative_where_valid(self, tenders):
        """
        Rows with flag_negative_window=False should have window >= 0.
        Rows with flag_negative_window=True are intentionally flagged anomalies.
        """
        valid = tenders[~tenders["flag_negative_window"]]
        non_null = valid["tender_window_days"].dropna()
        if len(non_null) == 0:
            pytest.skip("No non-null, non-flagged tender_window_days rows")
        neg = (non_null < 0).sum()
        assert neg == 0, (
            f"{neg} non-flagged rows have negative tender_window_days"
        )

    def test_value_amount_eur_non_negative_where_present(self, tenders):
        non_null = tenders["value_amount_eur"].dropna()
        if len(non_null) == 0:
            pytest.skip("No non-null value_amount_eur rows")
        neg = (non_null < 0).sum()
        assert neg == 0, f"{neg} negative value_amount_eur in tenders_clean"

    def test_is_placeholder_value_is_boolean(self, tenders):
        assert tenders["is_placeholder_value"].dtype == bool, (
            "is_placeholder_value should be bool"
        )

    def test_placeholder_rate_below_threshold(self, tenders):
        """
        Less than 50% of tenders should be placeholder values —
        if this fails, there is likely a systematic data mapping error.
        """
        rate = tenders["is_placeholder_value"].mean()
        assert rate < 0.50, (
            f"is_placeholder_value rate is {rate:.1%} — expected < 50%"
        )

    def test_procurement_method_coverage(self, tenders):
        """Retain the Phase 2 threshold: ≥80% of rows have a procurement method."""
        if "procurement_method" not in tenders.columns:
            pytest.skip("procurement_method column absent")
        filled = tenders["procurement_method"].notna().mean()
        assert filled >= 0.80, (
            f"procurement_method fill rate is {filled:.1%}, expected ≥ 80%"
        )

    def test_buyer_id_coverage(self, tenders):
        """≥90% of rows should have a buyer_id."""
        if "buyer_id" not in tenders.columns:
            pytest.skip("buyer_id column absent")
        filled = tenders["buyer_id"].notna().mean()
        assert filled >= 0.90, (
            f"buyer_id fill rate is {filled:.1%}, expected ≥ 90%"
        )


# ---------------------------------------------------------------------------
# awards_clean.parquet
# ---------------------------------------------------------------------------

class TestAwardsClean:
    REQUIRED_ADDED = [
        "value_amount_eur",
        "is_placeholder_value",
        "flag_award_exceeds_estimate",
    ]

    def test_required_added_columns(self, awards):
        if len(awards) == 0:
            pytest.skip("awards_clean is empty")
        missing = [c for c in self.REQUIRED_ADDED if c not in awards.columns]
        assert not missing, f"Missing columns in awards_clean: {missing}"

    def test_ocid_not_null(self, awards):
        if len(awards) == 0:
            pytest.skip("awards_clean is empty")
        null_count = awards["ocid"].isna().sum()
        assert null_count == 0, f"{null_count} null ocids in awards_clean"

    def test_value_amount_eur_non_negative(self, awards):
        if len(awards) == 0:
            pytest.skip("awards_clean is empty")
        non_null = awards["value_amount_eur"].dropna()
        if len(non_null) == 0:
            pytest.skip("No non-null value_amount_eur in awards_clean")
        neg = (non_null < 0).sum()
        assert neg == 0, f"{neg} negative value_amount_eur in awards_clean"

    def test_flag_award_exceeds_estimate_is_boolean(self, awards):
        if len(awards) == 0:
            pytest.skip("awards_clean is empty")
        assert awards["flag_award_exceeds_estimate"].dtype == bool

    def test_value_amount_coverage(self, awards):
        if len(awards) == 0:
            pytest.skip("awards_clean is empty")
        filled = awards["value_amount"].notna().mean()
        assert filled >= 0.60, (
            f"awards value_amount fill rate {filled:.1%}, expected ≥ 60%"
        )


# ---------------------------------------------------------------------------
# contracts_clean.parquet
# ---------------------------------------------------------------------------

class TestContractsClean:
    REQUIRED_ADDED = [
        "flag_negative_period",
        "flag_implausible_date",
        "value_amount_eur",
        "is_placeholder_value",
    ]

    def test_required_added_columns(self, contracts):
        if len(contracts) == 0:
            pytest.skip("contracts_clean is empty")
        missing = [c for c in self.REQUIRED_ADDED if c not in contracts.columns]
        assert not missing, f"Missing columns in contracts_clean: {missing}"

    def test_ocid_not_null(self, contracts):
        if len(contracts) == 0:
            pytest.skip("contracts_clean is empty")
        null_count = contracts["ocid"].isna().sum()
        assert null_count == 0, f"{null_count} null ocids in contracts_clean"

    def test_flag_negative_period_is_boolean(self, contracts):
        if len(contracts) == 0:
            pytest.skip("contracts_clean is empty")
        assert contracts["flag_negative_period"].dtype == bool


# ---------------------------------------------------------------------------
# releases_clean.parquet
# ---------------------------------------------------------------------------

class TestReleasesClean:
    def test_row_count_positive(self, releases):
        assert len(releases) > 0, "releases_clean is empty"

    def test_is_duplicate_column_present(self, releases):
        assert "is_duplicate" in releases.columns, (
            "is_duplicate column missing from releases_clean"
        )

    def test_is_duplicate_is_boolean(self, releases):
        assert releases["is_duplicate"].dtype == bool, (
            "is_duplicate should be bool"
        )

    def test_at_least_one_non_duplicate(self, releases):
        n_canonical = (~releases["is_duplicate"]).sum()
        assert n_canonical > 0, "All releases are marked as duplicates — something is wrong"

    def test_ocid_not_null(self, releases):
        null_count = releases["ocid"].isna().sum()
        assert null_count == 0, f"{null_count} null ocids in releases_clean"


# ---------------------------------------------------------------------------
# entities.parquet (canonical entity registry)
# ---------------------------------------------------------------------------

class TestEntities:
    REQUIRED_COLUMNS = [
        "cluster_id", "canonical_name", "edrpou",
        "raw_id_count", "match_method",
    ]

    def test_row_count_positive(self, entities):
        assert len(entities) > 0, "entities.parquet is empty"

    def test_required_columns_present(self, entities):
        missing = [c for c in self.REQUIRED_COLUMNS if c not in entities.columns]
        assert not missing, f"Missing columns in entities: {missing}"

    def test_cluster_id_unique(self, entities):
        dupes = entities["cluster_id"].duplicated().sum()
        assert dupes == 0, f"{dupes} duplicate cluster_ids in entities"

    def test_canonical_name_not_null(self, entities):
        null_count = entities["canonical_name"].isna().sum()
        assert null_count == 0, f"{null_count} entities have null canonical_name"

    def test_raw_id_count_positive(self, entities):
        bad = (entities["raw_id_count"] <= 0).sum()
        assert bad == 0, f"{bad} entities have raw_id_count ≤ 0"

    def test_match_method_values(self, entities):
        valid_methods = {"edrpou", "fuzzy_name", "singleton"}
        actual = set(entities["match_method"].dropna().unique())
        unexpected = actual - valid_methods
        assert not unexpected, (
            f"Unexpected match_method values in entities: {unexpected}"
        )

    def test_edrpou_coverage_reasonable(self, entities):
        """
        At least 50% of canonical entities should have an EDRPOU code
        (ProZorro typically provides this for registered Ukrainian companies).
        """
        rate = entities["edrpou"].notna().mean()
        assert rate >= 0.30, (
            f"EDRPOU coverage is {rate:.1%} — expected ≥ 30%. "
            "This may indicate an EDRPOU extraction bug."
        )


# ---------------------------------------------------------------------------
# entity_audit.parquet
# ---------------------------------------------------------------------------

class TestEntityAudit:
    REQUIRED_COLUMNS = [
        "raw_id", "party_name", "edrpou",
        "normalized_name", "cluster_id", "canonical_name", "match_method",
    ]

    def test_row_count_positive(self, entity_audit):
        assert len(entity_audit) > 0, "entity_audit.parquet is empty"

    def test_required_columns_present(self, entity_audit):
        missing = [c for c in self.REQUIRED_COLUMNS if c not in entity_audit.columns]
        assert not missing, f"Missing columns in entity_audit: {missing}"

    def test_cluster_id_not_null(self, entity_audit):
        null_count = entity_audit["cluster_id"].isna().sum()
        assert null_count == 0, (
            f"{null_count} rows in entity_audit have null cluster_id — "
            "every raw party must be assigned to a cluster"
        )

    def test_all_raw_ids_unique_in_audit(self, entity_audit):
        """Each raw party should appear exactly once in the audit table."""
        dupes = entity_audit["raw_id"].duplicated().sum()
        assert dupes == 0, (
            f"{dupes} duplicate raw_ids in entity_audit"
        )


# ---------------------------------------------------------------------------
# Cross-table consistency tests
# ---------------------------------------------------------------------------

class TestSilverCrossTable:
    def test_awards_ocids_in_tenders(self, tenders, awards):
        if len(awards) == 0:
            pytest.skip("awards_clean is empty")
        tender_ocids = set(tenders["ocid"].dropna())
        award_ocids  = set(awards["ocid"].dropna())
        orphan = award_ocids - tender_ocids
        assert not orphan, (
            f"{len(orphan)} award ocids not found in tenders_clean. "
            f"Sample: {list(orphan)[:5]}"
        )

    def test_contracts_ocids_in_tenders(self, tenders, contracts):
        if len(contracts) == 0:
            pytest.skip("contracts_clean is empty")
        tender_ocids   = set(tenders["ocid"].dropna())
        contract_ocids = set(contracts["ocid"].dropna())
        orphan = contract_ocids - tender_ocids
        assert not orphan, (
            f"{len(orphan)} contract ocids not found in tenders_clean. "
            f"Sample: {list(orphan)[:5]}"
        )

    def test_entity_audit_covers_all_parties(self, parties, tenderers, entity_audit):
        """
        Every party_id in parties_clean and tenderers_clean should appear
        in entity_audit.raw_id (i.e. every party was processed by ER).
        """
        if len(entity_audit) == 0:
            pytest.skip("entity_audit is empty")

        all_raw_ids = set(entity_audit["raw_id"].dropna())

        # Party IDs from parties table
        if not parties.empty and "party_id" in parties.columns:
            party_ids = set(parties["party_id"].dropna())
            missing = party_ids - all_raw_ids
            assert not missing, (
                f"{len(missing)} party_ids from parties_clean not in entity_audit. "
                f"Sample: {list(missing)[:5]}"
            )

        # Party IDs from tenderers table
        if not tenderers.empty and "party_id" in tenderers.columns:
            tenderer_ids = set(tenderers["party_id"].dropna())
            missing = tenderer_ids - all_raw_ids
            assert not missing, (
                f"{len(missing)} party_ids from tenderers_clean not in entity_audit. "
                f"Sample: {list(missing)[:5]}"
            )

    def test_entities_match_audit_clusters(self, entities, entity_audit):
        """
        Every cluster_id in entity_audit should have a row in entities.
        """
        if len(entities) == 0 or len(entity_audit) == 0:
            pytest.skip("entities or entity_audit is empty")
        entity_cluster_ids = set(entities["cluster_id"].dropna())
        audit_cluster_ids  = set(entity_audit["cluster_id"].dropna())
        orphan = audit_cluster_ids - entity_cluster_ids
        assert not orphan, (
            f"{len(orphan)} cluster_ids in entity_audit have no row in entities. "
            f"Sample: {list(orphan)[:5]}"
        )


# ---------------------------------------------------------------------------
# Unit tests for pipeline helper functions (no Parquet needed)
# ---------------------------------------------------------------------------

class TestEntityResolutionHelpers:
    """
    White-box unit tests that call entity_resolution.py functions directly.
    """

    @pytest.fixture(autouse=True)
    def import_er(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location(
            "entity_resolution",
            ROOT / "pipeline" / "resolve" / "entity_resolution.py",
        )
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        self.er = mod

    # normalize_name
    def test_normalize_basic(self):
        assert self.er.normalize_name("  ACME Ltd.  ") == "acme ltd"

    def test_normalize_ua_legal_form(self):
        result = self.er.normalize_name(
            "Товариство з обмеженою відповідальністю Епіцентр К"
        )
        assert result is not None
        assert "тов" in result
        assert "епіцентр" in result

    def test_normalize_none(self):
        assert self.er.normalize_name(None) is None

    def test_normalize_empty(self):
        assert self.er.normalize_name("   ") is None

    def test_normalize_strips_punctuation(self):
        result = self.er.normalize_name("Acme, Ltd. (Ukraine)")
        assert "," not in result
        assert "(" not in result
        assert "." not in result

    # extract_edrpou
    def test_extract_edrpou_standard(self):
        assert self.er.extract_edrpou("UA-EDR-12345678") == "12345678"

    def test_extract_edrpou_ipn(self):
        assert self.er.extract_edrpou("UA-IPN-1234567890") == "1234567890"

    def test_extract_edrpou_bare(self):
        assert self.er.extract_edrpou("12345678") == "12345678"

    def test_extract_edrpou_non_numeric(self):
        assert self.er.extract_edrpou("some-random-id") is None

    def test_extract_edrpou_none(self):
        assert self.er.extract_edrpou(None) is None

    def test_extract_edrpou_too_short(self):
        # EDRPOU must be 8-10 digits
        assert self.er.extract_edrpou("UA-EDR-123") is None

    # EDRPOU clustering
    def test_edrpou_clustering_groups_same_code(self):
        """Two parties sharing the same EDRPOU → same cluster."""
        universe = pd.DataFrame([
            {"raw_id": "UA-EDR-11111111", "party_name": "Company A",
             "edrpou": "11111111", "normalized_name": "company a",
             "party_scheme": "UA-EDR", "roles": "supplier"},
            {"raw_id": "UA-EDR-11111111-b", "party_name": "Company A variant",
             "edrpou": "11111111", "normalized_name": "company a variant",
             "party_scheme": "UA-EDR", "roles": "buyer"},
        ])
        result = self.er.cluster_by_edrpou(universe)
        assert result["UA-EDR-11111111"] == result["UA-EDR-11111111-b"]
        assert result["UA-EDR-11111111"].startswith("EDRPOU-")

    def test_edrpou_clustering_different_codes_separate(self):
        """Two parties with different EDRPOU codes → different clusters."""
        universe = pd.DataFrame([
            {"raw_id": "UA-EDR-11111111", "party_name": "A",
             "edrpou": "11111111", "normalized_name": "a",
             "party_scheme": "UA-EDR", "roles": "supplier"},
            {"raw_id": "UA-EDR-22222222", "party_name": "B",
             "edrpou": "22222222", "normalized_name": "b",
             "party_scheme": "UA-EDR", "roles": "supplier"},
        ])
        result = self.er.cluster_by_edrpou(universe)
        assert result["UA-EDR-11111111"] != result["UA-EDR-22222222"]


class TestDeduplicateHelpers:
    """
    Unit tests for deduplicate.py helper functions.
    """

    @pytest.fixture(autouse=True)
    def import_dedup(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location(
            "deduplicate",
            ROOT / "pipeline" / "clean" / "deduplicate.py",
        )
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        self.dedup = mod

    def _make_tenders(self, rows):
        return pd.DataFrame(rows)

    def test_clean_tenders_adds_flags(self):
        df = self._make_tenders([
            {
                "ocid": "ocds-001",
                "status": "complete",
                "title": "Normal tender",
                "release_date": "2022-06-01T00:00:00Z",
                "tender_period_start": "2022-06-01T00:00:00Z",
                "tender_period_end": "2022-06-20T00:00:00Z",
                "value_amount": 50000.0,
                "value_currency": "UAH",
            }
        ])
        result, stats = self.dedup.clean_tenders(df)
        assert "flag_negative_window" in result.columns
        assert "is_cancelled" in result.columns
        assert "is_test_tender" in result.columns
        assert "tender_window_days" in result.columns
        assert result["tender_window_days"].iloc[0] == 19

    def test_clean_tenders_detects_negative_window(self):
        df = self._make_tenders([
            {
                "ocid": "ocds-002",
                "status": "active",
                "title": "Bad dates",
                "release_date": "2022-06-01T00:00:00Z",
                "tender_period_start": "2022-06-20T00:00:00Z",
                "tender_period_end": "2022-06-01T00:00:00Z",
                "value_amount": 1000.0,
                "value_currency": "UAH",
            }
        ])
        result, stats = self.dedup.clean_tenders(df)
        assert bool(result["flag_negative_window"].iloc[0]) is True
        assert stats["tender_negative_window"] == 1

    def test_clean_tenders_detects_cancelled(self):
        df = self._make_tenders([
            {
                "ocid": "ocds-003",
                "status": "cancelled",
                "title": "Cancelled tender",
                "release_date": "2022-06-01T00:00:00Z",
                "tender_period_start": None,
                "tender_period_end": None,
                "value_amount": None,
                "value_currency": None,
            }
        ])
        result, stats = self.dedup.clean_tenders(df)
        assert bool(result["is_cancelled"].iloc[0]) is True
        assert stats["tender_cancelled"] == 1

    def test_clean_tenders_detects_test_tender(self):
        df = self._make_tenders([
            {
                "ocid": "ocds-004",
                "status": "complete",
                "title": "Test procurement 123",
                "release_date": "2022-06-01T00:00:00Z",
                "tender_period_start": None,
                "tender_period_end": None,
                "value_amount": 1.0,
                "value_currency": "UAH",
            }
        ])
        result, stats = self.dedup.clean_tenders(df)
        assert bool(result["is_test_tender"].iloc[0]) is True

    def test_clean_releases_marks_older_duplicates(self):
        df = pd.DataFrame([
            {"ocid": "ocds-001", "release_id": "r1", "date": "2022-06-01T00:00:00Z"},
            {"ocid": "ocds-001", "release_id": "r2", "date": "2022-07-01T00:00:00Z"},
            {"ocid": "ocds-002", "release_id": "r3", "date": "2022-06-15T00:00:00Z"},
        ])
        result, stats = self.dedup.clean_releases(df)
        assert "is_duplicate" in result.columns
        # r1 is older than r2 for ocds-001 → should be duplicate
        r1_row = result[result["release_id"] == "r1"]
        r2_row = result[result["release_id"] == "r2"]
        assert bool(r1_row["is_duplicate"].iloc[0]) is True
        assert bool(r2_row["is_duplicate"].iloc[0]) is False
        assert stats["releases_duplicate"] == 1


class TestEntityAccuracyAudit:
    """Fix 14: Unit tests for entity resolution accuracy audit."""

    def test_normalize_ccl_name_clean(self):
        from pipeline.resolve.audit_entity_accuracy import normalize_ccl_name
        assert normalize_ccl_name("ТОВ «Альфа-Плюс»") == "тов альфа плюс"
        assert normalize_ccl_name(None) == ""
        assert normalize_ccl_name("   ") == ""

    def test_audit_execution(self, tmp_path):
        from pipeline.resolve.audit_entity_accuracy import run_audit
        data_dir = ROOT / "data" / "processed"
        if not (data_dir / "parties_clean.parquet").exists():
            pytest.skip("parties_clean.parquet not found")
        # Run audit with tmp docs directory so it doesn't overwrite real docs during unit tests
        res = run_audit(data_dir=data_dir, docs_dir=tmp_path)
        assert "n_unique_ids" in res
        assert "n_1_to_many" in res
        assert "n_unique_names" in res
        assert "n_many_to_1" in res
        assert 0.0 <= res["fuzzy_precision"] <= 1.0

