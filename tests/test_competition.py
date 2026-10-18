"""
test_competition.py
-------------------
Test suite for the Phase 6 Competition-Expectation Model.

Tests cover:
  - Output schema and non-nullness
  - Probability range [0, 1]
  - Residual arithmetic consistency
  - Flag logic (only single-bidder contracts can be unexpectedly_uncompetitive)
  - Leakage guard: competition_scores must not contain numberOfTenderers or
    any post-outcome column
  - Stratified split coverage (every contract assigned to exactly one split)
  - Sanity: unexpectedly_uncompetitive rate < 100% (model has discriminative power)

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


# ── Split Coverage ─────────────────────────────────────────────────────────────

class TestSplitCoverage:
    VALID_SPLITS = {"train", "val", "test"}

    def test_split_set_values_valid(self, competition):
        invalid = set(competition["split_set"].unique()) - self.VALID_SPLITS
        assert not invalid, f"Invalid split_set values: {invalid}"

    def test_every_contract_assigned_a_split(self, competition):
        null_count = competition["split_set"].isnull().sum()
        assert null_count == 0, f"{null_count} contracts have null split_set"

    def test_all_three_splits_present(self, competition):
        splits_found = set(competition["split_set"].unique())
        missing = self.VALID_SPLITS - splits_found
        assert not missing, f"Missing splits: {missing}"

    def test_split_method_is_valid(self, competition):
        valid_methods = {"temporal_year", "stratified_random"}
        methods = set(competition["split_method"].unique())
        invalid = methods - valid_methods
        assert not invalid, f"Unknown split_method values: {invalid}"

    def test_train_is_largest_split(self, competition):
        split_counts = competition["split_set"].value_counts()
        assert split_counts.get("train", 0) >= split_counts.get("val", 0), (
            "Val set is larger than train set — unexpected."
        )
        assert split_counts.get("train", 0) >= split_counts.get("test", 0), (
            "Test set is larger than train set — unexpected."
        )


# ── Coverage vs Tenders Gold ──────────────────────────────────────────────────

class TestCoverage:
    def test_competition_covers_most_tenders(self, competition, tenders):
        """
        competition_scores should cover the vast majority of tenders_gold
        (small difference expected due to contracts with missing target).
        """
        n_tenders = len(tenders)
        n_competition = len(competition)
        coverage = n_competition / n_tenders
        assert coverage >= 0.90, (
            f"Competition scores only cover {coverage:.1%} of tenders. "
            f"Expected ≥90% ({n_competition}/{n_tenders})."
        )

    def test_all_competition_ocids_in_tenders(self, competition, tenders):
        """Every ocid in competition_scores must exist in tenders_gold."""
        unknown = set(competition["ocid"]) - set(tenders["ocid"])
        assert not unknown, (
            f"{len(unknown)} OCIDs in competition_scores not found in tenders_gold."
        )
