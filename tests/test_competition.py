"""
test_competition.py
-------------------
Test suite for the Phase 6 Competition-Expectation Model.

Tests cover:
  - Output schema and non-nullness
  - Probability range [0, 1]
  - Residual arithmetic consistency
  - Flag logic (only single-bidder contracts can be unexpectedly_uncompetitive)
  - Leakage guard: competition_scores must not contain numberOfTenderers,
    any post-outcome column, OR the now-removed buyer_prior_rate feature
  - OOF coverage (every contract must have a prediction — GroupKFold)
  - Sanity: unexpectedly_uncompetitive rate < 100% (model has discriminative power)

As of the Issue 1 leakage fix:
  - buyer_prior_rate has been removed from the feature set
  - StratifiedShuffleSplit replaced by GroupKFold(n_splits=5) by buyer_id
  - split_set is now "oof" (out-of-fold) for all records
  - split_method is now "group_kfold_buyer" for single-month datasets

Run with:
    pytest tests/test_competition.py -v
"""

from __future__ import annotations

import math
from pathlib import Path
import sys

import numpy as np
import pandas as pd
import pytest

ROOT     = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

GOLD_DIR = ROOT / "data" / "gold"


# ── Fixtures ──────────────────────────────────────────────────────────────────

@pytest.fixture(scope="module")
def competition() -> pd.DataFrame:
    p = GOLD_DIR / "competition_scores.parquet"
    if not p.exists():
        pytest.skip("competition_scores.parquet not found — run competition.py first")
    return pd.read_parquet(p)


@pytest.fixture(scope="module")
def scores() -> pd.DataFrame:
    p = GOLD_DIR / "scores.parquet"
    if not p.exists():
        pytest.skip("scores.parquet not found — run Phase 4 first")
    return pd.read_parquet(p)


@pytest.fixture(scope="module")
def tenders() -> pd.DataFrame:
    p = GOLD_DIR / "tenders_gold.parquet"
    if not p.exists():
        pytest.skip("tenders_gold.parquet not found")
    return pd.read_parquet(p)


# ── Schema ────────────────────────────────────────────────────────────────────

REQUIRED_COLS = [
    "ocid",
    "pred_prob_single_bidder",
    "competition_residual",
    "unexpectedly_uncompetitive",
    "split_set",
    "split_method",
]

FORBIDDEN_COLS = [
    # Post-outcome / target leakage
    "number_of_tenderers",
    "numberOfTenderers",
    "ind_single_bidder",
    "award_date",
    "award_value",
    "awarded_supplier",
    # Raw indicator columns that embed numberOfTenderers
    "ind_low_competition",
    "score_composite",
    # Removed leaky feature (Issue 1 fix): computed across full dataset
    # including each row's own label; == target exactly for single-contract buyers.
    "buyer_prior_rate",
]


class TestSchema:
    def test_required_columns_present(self, competition):
        missing = [c for c in REQUIRED_COLS if c not in competition.columns]
        assert missing == [], f"Missing required columns: {missing}"

    def test_no_forbidden_leakage_columns(self, competition):
        present = [c for c in FORBIDDEN_COLS if c in competition.columns]
        assert present == [], (
            f"Leakage columns found in competition_scores: {present}. "
            "These are post-outcome and must never appear in this table."
        )

    def test_not_empty(self, competition):
        assert len(competition) > 0, "competition_scores.parquet is empty"

    def test_no_duplicate_ocids(self, competition):
        dupes = competition["ocid"].duplicated().sum()
        assert dupes == 0, f"{dupes} duplicate OCIDs found"

    def test_no_proxy_leakage_features(self, tenders, scores):
        """Fix 10: window_is_null and buyer_prior_rate must not be in model features."""
        from pipeline.models.competition import build_features
        _, _, feature_cols = build_features(tenders, scores)
        assert "window_is_null" not in feature_cols, (
            "window_is_null must be excluded (Fix 10) to eliminate missingness proxy leakage."
        )
        assert "buyer_prior_rate" not in feature_cols, (
            "buyer_prior_rate must be excluded to eliminate target leakage."
        )


# ── Probability Constraints ───────────────────────────────────────────────────

class TestProbabilities:
    def test_pred_prob_in_unit_interval(self, competition):
        col = competition["pred_prob_single_bidder"]
        assert col.notna().all(), "pred_prob_single_bidder contains nulls"
        assert (col >= 0).all(), f"Negative probabilities found: min={col.min()}"
        assert (col <= 1).all(), f"Probabilities > 1 found: max={col.max()}"

    def test_pred_prob_not_trivially_zero(self, competition):
        """Model should not predict 0 for everything."""
        mean_prob = competition["pred_prob_single_bidder"].mean()
        assert mean_prob > 0.1, (
            f"Mean predicted probability is suspiciously low ({mean_prob:.3f}). "
            "Model may have degenerate weights."
        )

    def test_pred_prob_not_trivially_one(self, competition):
        """Model should not predict 1 for everything."""
        mean_prob = competition["pred_prob_single_bidder"].mean()
        assert mean_prob < 0.99, (
            f"Mean predicted probability is suspiciously high ({mean_prob:.3f}). "
            "Model may be overfitting or all tenders are single-bid."
        )


# ── Residual Arithmetic ───────────────────────────────────────────────────────

class TestResiduals:
    def test_residual_in_valid_range(self, competition):
        """Residual = actual (0 or 1) - prob in [0,1], so must be in [-1, 1]."""
        r = competition["competition_residual"]
        assert r.notna().all(), "competition_residual contains nulls"
        assert (r >= -1.0 - 1e-6).all(), f"Residual < -1 found: min={r.min()}"
        assert (r <=  1.0 + 1e-6).all(), f"Residual > +1 found: max={r.max()}"

    def test_residual_arithmetic_consistent(self, competition, scores):
        """Verify: residual == actual_label - pred_prob (spot-check via merge)."""
        df = competition.merge(
            scores[["ocid", "ind_single_bidder"]], on="ocid", how="inner"
        )
        expected_residual = df["ind_single_bidder"].astype(float) - df["pred_prob_single_bidder"]
        delta = (df["competition_residual"] - expected_residual).abs()
        assert (delta < 1e-6).all(), (
            f"Residual arithmetic mismatch — max delta={delta.max():.2e}"
        )


# ── Flag Logic ────────────────────────────────────────────────────────────────

class TestFlagLogic:
    def test_unexpectedly_uncompetitive_is_boolean(self, competition):
        col = competition["unexpectedly_uncompetitive"]
        assert col.dtype in [bool, "bool", object, "boolean"], (
            f"Expected bool dtype, got {col.dtype}"
        )
        unique_vals = set(col.unique())
        assert unique_vals <= {True, False, 0, 1, pd.NA, None}, (
            f"Unexpected values in unexpectedly_uncompetitive: {unique_vals}"
        )

    def test_flag_only_set_for_single_bidders(self, competition, scores):
        """A multi-bidder contract CANNOT be unexpectedly_uncompetitive."""
        df = competition.merge(
            scores[["ocid", "ind_single_bidder"]], on="ocid", how="inner"
        )
        flagged_multibidder = (
            df["unexpectedly_uncompetitive"].astype(bool)
            & (df["ind_single_bidder"] == 0)
        )
        assert not flagged_multibidder.any(), (
            f"{flagged_multibidder.sum()} multi-bidder contracts incorrectly flagged "
            "as unexpectedly_uncompetitive."
        )

    def test_flag_rate_is_nonzero(self, competition):
        """Some contracts should be flagged (model is not vacuous)."""
        rate = competition["unexpectedly_uncompetitive"].astype(bool).mean()
        assert rate > 0.0, "No contracts flagged — model may be degenerate"

    def test_flag_rate_below_total_single_bidder_rate(self, competition, scores):
        """
        Flag rate must be < single-bidder rate.
        unexpectedly_uncompetitive is a subset of single_bidder contracts
        (those above the residual threshold), so its rate must be strictly lower.
        """
        flag_rate = competition["unexpectedly_uncompetitive"].astype(bool).mean()
        sb_rate = scores["ind_single_bidder"].mean()
        assert flag_rate <= sb_rate + 1e-6, (
            f"Flag rate ({flag_rate:.3f}) exceeds single-bidder rate ({sb_rate:.3f}). "
            "Impossible — check flag logic."
        )

    def test_residual_threshold_rationalization(self):
        """Fix 11: verify RESIDUAL_THRESHOLD is set to at least 0.60 to isolate genuine anomalies."""
        from pipeline.models.competition import RESIDUAL_THRESHOLD
        assert RESIDUAL_THRESHOLD >= 0.60, (
            f"RESIDUAL_THRESHOLD is {RESIDUAL_THRESHOLD}, expected >= 0.60 (Fix 11)."
        )



# ── Split Coverage ─────────────────────────────────────────────────────────────

class TestSplitCoverage:
    # GroupKFold OOF: all records labelled "oof".
    # Temporal split (multi-year data) uses "train" / "val" / "test".
    VALID_SPLITS = {"train", "val", "test", "oof"}

    def test_split_set_values_valid(self, competition):
        invalid = set(competition["split_set"].unique()) - self.VALID_SPLITS
        assert not invalid, f"Invalid split_set values: {invalid}"

    def test_every_contract_assigned_a_split(self, competition):
        null_count = competition["split_set"].isnull().sum()
        assert null_count == 0, f"{null_count} contracts have null split_set"

    def test_all_records_have_oof_or_temporal_split(self, competition):
        """
        With GroupKFold OOF all records are labelled 'oof'.
        With temporal split, all three sets must be present.
        Both are acceptable.
        """
        splits_found = set(competition["split_set"].unique())
        is_oof = splits_found == {"oof"}
        is_temporal = {"train", "val", "test"}.issubset(splits_found)
        assert is_oof or is_temporal, (
            f"Unexpected split set composition: {splits_found}. "
            "Expected either {'oof'} (GroupKFold) or {'train','val','test'} (temporal)."
        )

    def test_split_method_is_valid(self, competition):
        valid_methods = {"temporal_year", "group_kfold_buyer"}
        methods = set(competition["split_method"].unique())
        invalid = methods - valid_methods
        assert not invalid, f"Unknown split_method values: {invalid}"

    def test_all_predictions_present_for_oof(self, competition):
        """With OOF GroupKFold, every contract must have a pred_prob."""
        null_probs = competition["pred_prob_single_bidder"].isnull().sum()
        assert null_probs == 0, (
            f"{null_probs} contracts have null pred_prob_single_bidder. "
            "Every contract must receive an OOF prediction."
        )


# ── Coverage vs Tenders Gold ──────────────────────────────────────────────────

class TestCoverage:
    def test_competition_covers_competitive_tenders(self, competition, tenders):
        """
        competition_scores should cover competitive procedures in tenders_gold.
        As of Fix 8, non-competitive direct awards are excluded from competition modeling.
        """
        COMPETITIVE_METHODS = {
            "open", "selective", "belowthreshold", "abovethreshold",
            "abovethresholdua", "abovethresholdeu", "competitivedialogue",
            "simplifiedprocurement",
        }
        is_comp = tenders["procurement_method"].astype(str).str.lower().isin(COMPETITIVE_METHODS)
        n_comp_tenders = is_comp.sum()
        n_competition = len(competition)
        coverage = n_competition / max(n_comp_tenders, 1)
        assert coverage >= 0.85, (
            f"Competition scores only cover {coverage:.1%} of competitive tenders. "
            f"Expected ≥85% ({n_competition}/{n_comp_tenders})."
        )

    def test_all_competition_ocids_in_tenders(self, competition, tenders):
        """Every ocid in competition_scores must exist in tenders_gold."""
        unknown = set(competition["ocid"]) - set(tenders["ocid"])
        assert not unknown, (
            f"{len(unknown)} OCIDs in competition_scores not found in tenders_gold."
        )
