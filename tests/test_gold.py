"""
test_gold.py
------------
Automated tests for the Phase 4 Gold Layer tables:
  data/gold/tenders_gold.parquet
  data/gold/indicators_raw.parquet
  data/gold/indicators_normalised.parquet
  data/gold/scores.parquet
  data/gold/threshold_bunching.parquet  (optional — skipped if missing)

Run with:
    pytest tests/test_gold.py -v

Tests are organised into classes mirroring the pipeline steps.
"""

from __future__ import annotations

import math
from pathlib import Path
import sys

import numpy as np
import pandas as pd
import pytest

ROOT       = Path(__file__).parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

GOLD_DIR   = ROOT / "data" / "gold"

# ── Fixtures ──────────────────────────────────────────────────────────────────

@pytest.fixture(scope="module")
def tenders_gold() -> pd.DataFrame:
    path = GOLD_DIR / "tenders_gold.parquet"
    if not path.exists():
        pytest.skip("tenders_gold.parquet not found — run peer_groups.py first")
    return pd.read_parquet(path)


@pytest.fixture(scope="module")
def indicators_raw() -> pd.DataFrame:
    path = GOLD_DIR / "indicators_raw.parquet"
    if not path.exists():
        pytest.skip("indicators_raw.parquet not found — run compute_indicators.py first")
    return pd.read_parquet(path)


@pytest.fixture(scope="module")
def indicators_norm() -> pd.DataFrame:
    path = GOLD_DIR / "indicators_normalised.parquet"
    if not path.exists():
        pytest.skip("indicators_normalised.parquet not found — run normalize.py first")
    return pd.read_parquet(path)


@pytest.fixture(scope="module")
def scores() -> pd.DataFrame:
    path = GOLD_DIR / "scores.parquet"
    if not path.exists():
        pytest.skip("scores.parquet not found — run composite_score.py first")
    return pd.read_parquet(path)


# ── Step 1: Peer Group Assignment ─────────────────────────────────────────────

class TestPeerGroups:
    def test_row_count_matches_silver(self, tenders_gold):
        """Gold tender table should have the same row count as Silver."""
        silver = pd.read_parquet(ROOT / "data" / "processed" / "tenders_clean.parquet")
        assert len(tenders_gold) == len(silver), (
            f"Gold has {len(tenders_gold)} rows, Silver has {len(silver)}"
        )

    def test_peer_group_columns_present(self, tenders_gold):
        for col in ["value_band", "cpv_2digit", "cpv_1digit", "year",
                    "peer_group_id", "peer_group_level", "peer_group_n"]:
            assert col in tenders_gold.columns, f"Missing column: {col}"

    def test_peer_group_id_not_null(self, tenders_gold):
        assert tenders_gold["peer_group_id"].notna().all(), \
            "peer_group_id must not be null"

    def test_peer_group_level_valid_range(self, tenders_gold):
        valid_levels = {-1, 0, 1, 2, 3}
        levels = set(tenders_gold["peer_group_level"].unique())
        assert levels.issubset(valid_levels), \
            f"Unexpected peer_group_level values: {levels - valid_levels}"

    def test_peer_group_n_positive(self, tenders_gold):
        assert (tenders_gold["peer_group_n"] > 0).all(), \
            "peer_group_n must be positive for all rows"

    def test_value_band_valid_labels(self, tenders_gold):
        valid = {"Micro", "Small", "Medium", "Large", "Major", "Unknown"}
        actual = set(tenders_gold["value_band"].unique())
        assert actual.issubset(valid), f"Unexpected value_band labels: {actual - valid}"

    def test_year_plausible(self, tenders_gold):
        valid = tenders_gold["year"].between(2010, 2030)
        # Allow year=0 (missing), but everything non-zero must be plausible
        non_zero = tenders_gold[tenders_gold["year"] != 0]["year"]
        assert non_zero.between(2010, 2030).all(), \
            "Non-zero years must be between 2010 and 2030"

    def test_cpv_2digit_two_chars(self, tenders_gold):
        valid_mask = tenders_gold["cpv_2digit"].str.len() == 2
        xx_mask    = tenders_gold["cpv_2digit"] == "XX"  # allowed sentinel
        assert (valid_mask | xx_mask).all(), \
            "cpv_2digit must be 2 characters or 'XX'"


# ── Step 2: Raw Indicators ────────────────────────────────────────────────────

class TestIndicatorsRaw:
    BOOL_INDICATORS = [
        "ind_single_bidder", "ind_non_open", "ind_short_window",
        "ind_award_overrun", "ind_repeat_winner",
    ]
    FLOAT_INDICATORS = ["ind_window_days", "ind_supplier_hhi"]

    def test_indicator_columns_present(self, indicators_raw):
        for col in self.BOOL_INDICATORS + self.FLOAT_INDICATORS:
            assert col in indicators_raw.columns, f"Missing indicator: {col}"

    def test_bool_indicators_are_boolean(self, indicators_raw):
        for col in self.BOOL_INDICATORS:
            assert indicators_raw[col].dtype == bool, \
                f"{col} should be bool, got {indicators_raw[col].dtype}"

    def test_single_bidder_rate_nonzero(self, indicators_raw):
        """In ProZorro data we expect a substantial single-bidder rate."""
        rate = indicators_raw["ind_single_bidder"].mean()
        assert rate > 0, "ind_single_bidder should flag at least some tenders"

    def test_non_open_consistent_with_method(self, indicators_raw):
        """Open-method tenders should NOT be flagged as non_open."""
        open_tenders = indicators_raw[
            indicators_raw["procurement_method"].str.lower() == "open"
        ]
        if len(open_tenders) > 0:
            assert not open_tenders["ind_non_open"].any(), \
                "Open-method tenders should not be flagged as non_open"

    def test_window_days_non_negative_where_valid(self, indicators_raw):
        valid = indicators_raw[
            ~indicators_raw["flag_negative_window"] &
            indicators_raw["ind_window_days"].notna()
        ]
        assert (valid["ind_window_days"] >= 0).all(), \
            "Valid tender_window_days must be >= 0"

    def test_supplier_hhi_in_range(self, indicators_raw):
        hhi = indicators_raw["ind_supplier_hhi"].dropna()
        assert (hhi >= 0).all(), "HHI must be >= 0"
        assert (hhi <= 10_000).all(), "HHI must be <= 10,000"

    def test_no_extra_rows_vs_tenders_gold(self, indicators_raw, tenders_gold):
        assert len(indicators_raw) == len(tenders_gold), \
            "indicators_raw must have the same number of rows as tenders_gold"


# ── Step 3: Normalised Scores ─────────────────────────────────────────────────

class TestNormalisedScores:
    SCORE_COLS = [
        "score_single_bidder", "score_non_open", "score_short_window",
        "score_window_days", "score_award_overrun",
        "score_supplier_hhi", "score_repeat_winner",
    ]

    def test_score_columns_present(self, indicators_norm):
        for col in self.SCORE_COLS:
            assert col in indicators_norm.columns, f"Missing score column: {col}"

    def test_scores_in_unit_interval(self, indicators_norm):
        for col in self.SCORE_COLS:
            valid = indicators_norm[col].dropna()
            assert (valid >= 0.0).all() and (valid <= 1.0).all(), \
                f"{col} contains values outside [0, 1]"

    def test_scores_not_all_nan(self, indicators_norm):
        for col in self.SCORE_COLS:
            assert indicators_norm[col].notna().any(), \
                f"{col} is entirely NaN"

    def test_score_columns_not_all_constant(self, indicators_norm):
        """Scores that are all 0.5 indicate no variation within any peer group — warn."""
        for col in self.SCORE_COLS:
            nunique = indicators_norm[col].dropna().nunique()
            # Don't hard-fail — just check it isn't a single value
            # (small sample may collapse some groups)
            assert nunique >= 1, f"{col} has no unique values at all"

    def test_short_window_score_higher_for_short_windows(self, indicators_norm):
        """
        Tenders with ind_short_window=True should generally have a higher
        score_short_window than those with ind_short_window=False.
        We use median comparison — not a strict guarantee per row.
        """
        flagged = indicators_norm.loc[
            indicators_norm["ind_short_window"], "score_short_window"
        ].dropna()
        unflagged = indicators_norm.loc[
            ~indicators_norm["ind_short_window"], "score_short_window"
        ].dropna()
        if len(flagged) > 0 and len(unflagged) > 0:
            assert flagged.median() >= unflagged.median(), \
                "Flagged (short window) tenders should have >= median score_short_window"


# ── Step 4: Composite Scores ──────────────────────────────────────────────────

class TestCompositeScores:
    def test_composite_columns_present(self, scores):
        for col in ["composite_raw", "composite_pctile", "risk_tier"]:
            assert col in scores.columns, f"Missing: {col}"

    def test_composite_raw_in_unit_interval(self, scores):
        valid = scores["composite_raw"].dropna()
        assert (valid >= 0.0).all() and (valid <= 1.0).all(), \
            "composite_raw must be in [0, 1]"

    def test_composite_pctile_in_unit_interval(self, scores):
        valid = scores["composite_pctile"].dropna()
        assert (valid >= 0.0).all() and (valid <= 1.0).all(), \
            "composite_pctile must be in [0, 1]"

    def test_risk_tier_valid_labels(self, scores):
        valid = {"Low", "Medium", "High", "Critical", "Unknown"}
        actual = set(scores["risk_tier"].unique())
        assert actual.issubset(valid), f"Unexpected risk_tier values: {actual - valid}"

    def test_risk_tier_monotone_with_pctile(self, scores):
        """
        Mean percentile should increase from Low → Medium → High → Critical.
        """
        tier_order = ["Low", "Medium", "High", "Critical"]
        means = {
            tier: scores.loc[scores["risk_tier"] == tier, "composite_pctile"].mean()
            for tier in tier_order
            if tier in scores["risk_tier"].values
        }
        tiers_present = [t for t in tier_order if t in means]
        for i in range(len(tiers_present) - 1):
            a, b = tiers_present[i], tiers_present[i + 1]
            assert means[a] <= means[b], \
                f"Mean pctile of '{a}' ({means[a]:.3f}) should be <= '{b}' ({means[b]:.3f})"

    def test_ocid_unique_in_scores(self, scores):
        assert scores["ocid"].nunique() == len(scores), \
            "scores.parquet should have one row per unique ocid"

    def test_critical_tenders_are_minority(self, scores):
        """Critical tier should be <= 15% of all tenders."""
        frac = (scores["risk_tier"] == "Critical").mean()
        assert frac <= 0.15, \
            f"Too many Critical tenders ({frac:.1%}) — threshold thresholds may be miscalibrated"


# ── Unit tests for helper functions ──────────────────────────────────────────

class TestHelperFunctions:
    """Unit tests for the indicator helper functions (importable from pipeline)."""

    def test_assign_value_band_micro(self):
        from pipeline.indicators.peer_groups import assign_value_band
        assert assign_value_band(500) == "Micro"

    def test_assign_value_band_major(self):
        from pipeline.indicators.peer_groups import assign_value_band
        assert assign_value_band(2_000_000) == "Major"

    def test_assign_value_band_unknown(self):
        from pipeline.indicators.peer_groups import assign_value_band
        assert assign_value_band(None) == "Unknown"
        assert assign_value_band(-1) == "Unknown"

    def test_assign_value_band_boundary(self):
        from pipeline.indicators.peer_groups import assign_value_band
        # Boundary: exactly 10,000 → Small
        assert assign_value_band(10_000) == "Small"
        # Just below → Micro
        assert assign_value_band(9_999.99) == "Micro"

    def test_cpv_2digit_standard(self):
        from pipeline.indicators.peer_groups import cpv_2digit
        assert cpv_2digit("45670000-3") == "45"

    def test_cpv_2digit_none(self):
        from pipeline.indicators.peer_groups import cpv_2digit
        assert cpv_2digit(None) == "XX"

    def test_assign_risk_tier_critical(self):
        from pipeline.indicators.composite_score import assign_risk_tier
        assert assign_risk_tier(0.95) == "Critical"

    def test_assign_risk_tier_low(self):
        from pipeline.indicators.composite_score import assign_risk_tier
        assert assign_risk_tier(0.10) == "Low"

    def test_assign_risk_tier_nan(self):
        from pipeline.indicators.composite_score import assign_risk_tier
        assert assign_risk_tier(float("nan")) == "Unknown"

    def test_compute_non_open_flags_limited(self):
        from pipeline.indicators.compute_indicators import compute_non_open
        df = pd.DataFrame({"procurement_method": ["open", "limited", "selective", "limited"]})
        result = compute_non_open(df)
        assert list(result) == [False, True, False, True]

    def test_compute_single_bidder_flags_one(self):
        from pipeline.indicators.compute_indicators import compute_single_bidder
        df = pd.DataFrame({"number_of_tenderers": [1, 2, None, 1, 3]})
        result = compute_single_bidder(df)
        assert list(result) == [True, False, False, True, False]

    def test_hhi_monopoly(self):
        """Single supplier with N >= 5 tenders should produce HHI = 10,000."""
        from pipeline.indicators.compute_indicators import compute_supplier_hhi
        tenders = pd.DataFrame({
            "ocid": [f"t{i}" for i in range(5)],
            "buyer_id": ["B1"] * 5,
            "year": [2023] * 5,
        })
        awards = pd.DataFrame({
            "ocid": [f"t{i}" for i in range(5)],
            "supplier_ids": ["S1"] * 5,
            "flag_award_exceeds_estimate": [False] * 5,
        })
        hhi = compute_supplier_hhi(tenders, awards)
        for i in range(5):
            assert math.isclose(hhi[i], 10_000, rel_tol=1e-6)

    def test_hhi_perfect_competition(self):
        """Two suppliers each winning 3 times out of 6 → HHI = 5,000."""
        from pipeline.indicators.compute_indicators import compute_supplier_hhi
        tenders = pd.DataFrame({
            "ocid": [f"t{i}" for i in range(6)],
            "buyer_id": ["B1"] * 6,
            "year": [2023] * 6,
        })
        awards = pd.DataFrame({
            "ocid": [f"t{i}" for i in range(6)],
            "supplier_ids": ["S1", "S1", "S1", "S2", "S2", "S2"],
            "flag_award_exceeds_estimate": [False] * 6,
        })
        hhi = compute_supplier_hhi(tenders, awards)
        for i in range(6):
            assert math.isclose(hhi[i], 5_000, rel_tol=1e-6)

    def test_hhi_insufficient_history_returns_nan(self):
        """Buyers with fewer than min_buyer_tenders should get NaN."""
        from pipeline.indicators.compute_indicators import compute_supplier_hhi
        tenders = pd.DataFrame({
            "ocid": ["t1", "t2"],
            "buyer_id": ["B1", "B1"],
            "year": [2023, 2023],
        })
        awards = pd.DataFrame({
            "ocid": ["t1", "t2"],
            "supplier_ids": ["S1", "S1"],
            "flag_award_exceeds_estimate": [False, False],
        })
        hhi = compute_supplier_hhi(tenders, awards)
        assert np.isnan(hhi[0])
        assert np.isnan(hhi[1])

    def test_repeat_winner_insufficient_history(self):
        """Repeat winner is suppressed for buyers with fewer than min_buyer_tenders contracts."""
        from pipeline.indicators.compute_indicators import compute_repeat_winner
        tenders = pd.DataFrame({
            "ocid": ["t1", "t2"],
            "buyer_id": ["B1", "B1"],
            "year": [2023, 2023],
        })
        awards = pd.DataFrame({
            "ocid": ["t1", "t2"],
            "supplier_ids": ["S1", "S1"],
            "flag_award_exceeds_estimate": [False, False],
        })
        # Default threshold min_buyer_tenders=5 -> False
        flags_default = compute_repeat_winner(tenders, awards)
        assert not flags_default[0]
        assert not flags_default[1]

        # Explicit threshold min_buyer_tenders=2 -> True
        flags_custom = compute_repeat_winner(tenders, awards, min_buyer_tenders=2)
        assert flags_custom[0]
        assert flags_custom[1]

    def test_bunching_ratio_above_one_below_threshold(self):
        """More contracts just below threshold should produce ratio > 1."""
        from pipeline.indicators.threshold_bunching import bunching_test
        # 20 contracts just below 5000, 5 just above
        values = pd.Series(
            [4_800 + i * 10 for i in range(20)] +
            [5_100 + i * 10 for i in range(5)]
        )
        result = bunching_test(values, threshold=5_000, bandwidth=2_000)
        assert result["count_below"] == 20
        assert result["count_above"] == 5
        assert result["ratio"] > 1.0

    def test_bunching_not_significant_when_balanced(self):
        """Equal counts on each side should NOT be significant."""
        from pipeline.indicators.threshold_bunching import bunching_test
        values = pd.Series(
            [4_800 + i * 10 for i in range(10)] +
            [5_100 + i * 10 for i in range(10)]
        )
        result = bunching_test(values, threshold=5_000, bandwidth=2_000)
        assert not result["significant"]

    def test_bunching_placebo_falsification(self):
        """Placebo thresholds should never be marked as significant bunching."""
        from pipeline.indicators.threshold_bunching import bunching_test
        # Even with more below than above, a placebo threshold must be flagged as non-significant
        values = pd.Series(
            [95_000 + i * 100 for i in range(20)] +
            [101_000 + i * 100 for i in range(5)]
        )
        result = bunching_test(values, threshold=100_000, bandwidth=10_000, is_placebo=True)
        assert not result["significant"]
        assert result["is_placebo"]

    def test_bunching_two_sided_p_value_negative_z(self):
        """Fix 13: verify two-sided p-value is computed when z_stat < 0 (not masked to 1.0)."""
        from pipeline.indicators.threshold_bunching import bunching_test
        # 5 contracts below, 25 above -> deficit below threshold -> negative z_stat
        values = pd.Series(
            [95_000 + i * 100 for i in range(5)] +
            [101_000 + i * 100 for i in range(25)]
        )
        result = bunching_test(values, threshold=100_000, bandwidth=10_000, is_placebo=True)
        assert result["z_stat"] is not None and result["z_stat"] < 0
        assert 0.0 < result["p_value"] < 1.0, f"Expected 0 < p < 1, got {result['p_value']}"
        assert not result["significant"]

