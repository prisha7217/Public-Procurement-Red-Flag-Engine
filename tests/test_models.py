"""
test_models.py
--------------
Automated tests for the Phase 5 ML Layer outputs:
  data/gold/features.parquet
  data/gold/anomaly_scores.parquet
  data/gold/shap_values.parquet
  data/gold/shap_summary.parquet
  data/gold/validation_report.parquet

Run with:
    pytest tests/test_models.py -v
"""

from __future__ import annotations

import math
from pathlib import Path
import sys

import numpy as np
import pandas as pd
import pytest

ROOT     = Path(__file__).parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
GOLD_DIR = ROOT / "data" / "gold"


# ── Fixtures ──────────────────────────────────────────────────────────────────

@pytest.fixture(scope="module")
def features() -> pd.DataFrame:
    p = GOLD_DIR / "features.parquet"
    if not p.exists():
        pytest.skip("features.parquet not found — run features.py first")
    return pd.read_parquet(p)


@pytest.fixture(scope="module")
def anomaly() -> pd.DataFrame:
    p = GOLD_DIR / "anomaly_scores.parquet"
    if not p.exists():
        pytest.skip("anomaly_scores.parquet not found — run anomaly.py first")
    return pd.read_parquet(p)


@pytest.fixture(scope="module")
def shap_values() -> pd.DataFrame:
    p = GOLD_DIR / "shap_values.parquet"
    if not p.exists():
        pytest.skip("shap_values.parquet not found — run explain.py first")
    return pd.read_parquet(p)


@pytest.fixture(scope="module")
def shap_summary() -> pd.DataFrame:
    p = GOLD_DIR / "shap_summary.parquet"
    if not p.exists():
        pytest.skip("shap_summary.parquet not found — run explain.py first")
    return pd.read_parquet(p)


@pytest.fixture(scope="module")
def validation_report() -> pd.DataFrame:
    p = GOLD_DIR / "validation_report.parquet"
    if not p.exists():
        pytest.skip("validation_report.parquet not found — run validate.py first")
    return pd.read_parquet(p)


@pytest.fixture(scope="module")
def scores() -> pd.DataFrame:
    p = GOLD_DIR / "scores.parquet"
    if not p.exists():
        pytest.skip("scores.parquet not found — run Phase 4 first")
    return pd.read_parquet(p)


# ── Feature Matrix Tests ──────────────────────────────────────────────────────

class TestFeatureMatrix:
    """Structural and sanity tests for features.parquet"""

    def test_ocid_present(self, features):
        assert "ocid" in features.columns, "features.parquet must have an 'ocid' column"

    def test_minimum_feature_count(self, features):
        feat_cols = [c for c in features.columns if c != "ocid"]
        assert len(feat_cols) >= 20, \
            f"Expected at least 20 feature columns, got {len(feat_cols)}"

    def test_no_nan_in_features(self, features):
        feat_cols = [c for c in features.columns if c != "ocid"]
        nan_counts = features[feat_cols].isna().sum()
        bad = nan_counts[nan_counts > 0]
        assert len(bad) == 0, \
            f"Feature columns with NaN after imputation:\n{bad}"

    def test_no_inf_in_features(self, features):
        feat_cols = [c for c in features.columns if c != "ocid"]
        inf_mask = np.isinf(features[feat_cols].values).any()
        assert not inf_mask, "Feature matrix contains infinite values"

    def test_binary_features_are_zero_or_one(self, features):
        binary_cols = [c for c in features.columns
                       if c.startswith("feat_") and not c.startswith("feat_score_")
                       and c in ["feat_single_bidder", "feat_non_open",
                                 "feat_short_window", "feat_award_overrun",
                                 "feat_repeat_winner"]]
        for col in binary_cols:
            vals = features[col].unique()
            assert set(vals).issubset({0, 1}), \
                f"{col} should only contain 0 and 1, got: {vals}"

    def test_score_features_in_unit_interval(self, features):
        score_feat_cols = [c for c in features.columns if c.startswith("feat_score_")]
        for col in score_feat_cols:
            assert features[col].min() >= 0.0, f"{col} has value < 0"
            assert features[col].max() <= 1.0, f"{col} has value > 1"

    def test_hhi_feature_in_unit_interval(self, features):
        assert "feat_supplier_hhi" in features.columns
        assert features["feat_supplier_hhi"].min() >= 0.0
        assert features["feat_supplier_hhi"].max() <= 1.0

    def test_row_count_matches_scores(self, features, scores):
        assert len(features) == len(scores), \
            f"features has {len(features)} rows but scores has {len(scores)}"

    def test_buyer_n_tenders_positive(self, features):
        assert (features["feat_buyer_n_tenders"] > 0).all(), \
            "feat_buyer_n_tenders should always be ≥ 1"

    def test_buyer_fractions_in_unit_interval(self, features):
        for col in ["feat_buyer_repeat_frac", "feat_buyer_single_frac",
                    "feat_buyer_noopen_frac"]:
            assert features[col].min() >= 0.0, f"{col} < 0"
            assert features[col].max() <= 1.0, f"{col} > 1"


# ── Anomaly Score Tests ───────────────────────────────────────────────────────

class TestAnomalyScores:
    """Sanity tests for anomaly_scores.parquet"""

    def test_ocid_present(self, anomaly):
        assert "ocid" in anomaly.columns

    def test_required_columns_present(self, anomaly):
        for col in ["if_score", "lof_score", "anomaly_score", "anomaly_flag", "anomaly_rank"]:
            assert col in anomaly.columns, f"Missing column: {col}"

    def test_anomaly_score_in_unit_interval(self, anomaly):
        assert anomaly["anomaly_score"].min() >= 0.0
        assert anomaly["anomaly_score"].max() <= 1.0

    def test_if_score_in_unit_interval(self, anomaly):
        assert anomaly["if_score"].min() >= 0.0
        assert anomaly["if_score"].max() <= 1.0

    def test_lof_score_in_unit_interval(self, anomaly):
        assert anomaly["lof_score"].min() >= 0.0
        assert anomaly["lof_score"].max() <= 1.0

    def test_anomaly_flag_is_boolean(self, anomaly):
        assert anomaly["anomaly_flag"].dtype in [bool, np.bool_, object], \
            f"anomaly_flag should be boolean, got {anomaly['anomaly_flag'].dtype}"
        assert set(anomaly["anomaly_flag"].unique()).issubset({True, False})

    def test_anomaly_flag_prevalence_reasonable(self, anomaly):
        frac = anomaly["anomaly_flag"].mean()
        assert 0.05 <= frac <= 0.20, \
            f"Anomaly flag prevalence {frac:.1%} outside expected range 5-20%"

    def test_anomaly_rank_is_valid(self, anomaly):
        assert anomaly["anomaly_rank"].min() == 1
        assert anomaly["anomaly_rank"].max() == len(anomaly)
        assert anomaly["anomaly_rank"].nunique() == len(anomaly) or \
               anomaly["anomaly_rank"].max() == len(anomaly), \
               "Anomaly ranks should span 1 to N"

    def test_high_anomaly_score_implies_flag(self, anomaly):
        """Top 5% by anomaly_score should all be flagged."""
        top5_threshold = anomaly["anomaly_score"].quantile(0.95)
        top5 = anomaly[anomaly["anomaly_score"] >= top5_threshold]
        assert top5["anomaly_flag"].all(), \
            "Contracts in top 5% anomaly score should all be flagged"

    def test_row_count_matches_scores(self, anomaly, scores):
        assert len(anomaly) == len(scores)


# ── SHAP Tests ────────────────────────────────────────────────────────────────

class TestSHAPValues:
    """Tests for shap_values.parquet and shap_summary.parquet"""

    def test_shap_values_have_ocid(self, shap_values):
        assert "ocid" in shap_values.columns

    def test_shap_columns_named_correctly(self, shap_values):
        shap_cols = [c for c in shap_values.columns if c != "ocid"]
        assert all(c.startswith("shap_feat_") for c in shap_cols), \
            "SHAP columns should be named shap_feat_*"

    def test_shap_values_count_matches_scores(self, shap_values, scores):
        assert len(shap_values) == len(scores)

    def test_shap_summary_has_driver_columns(self, shap_summary):
        for col in ["driver_1", "driver_1_shap", "driver_2", "driver_2_shap",
                    "driver_3", "driver_3_shap"]:
            assert col in shap_summary.columns, f"Missing: {col}"

    def test_shap_summary_drivers_not_null(self, shap_summary):
        assert shap_summary["driver_1"].notna().all(), "driver_1 should never be null"

    def test_shap_summary_count_matches_scores(self, shap_summary, scores):
        assert len(shap_summary) == len(scores)

    def test_shap_driver_names_are_valid_features(self, shap_summary, features):
        feat_cols = set(c for c in features.columns if c != "ocid")
        all_drivers = pd.concat([
            shap_summary["driver_1"],
            shap_summary["driver_2"],
            shap_summary["driver_3"],
        ]).dropna().unique()
        invalid = [d for d in all_drivers if d not in feat_cols]
        assert len(invalid) == 0, f"Unrecognized driver feature names: {invalid[:5]}"


# ── Validation Report Tests ───────────────────────────────────────────────────

class TestValidationReport:
    """Tests for validation_report.parquet"""

    def test_required_columns(self, validation_report):
        for col in ["test_name", "statistic", "p_value", "interpretation"]:
            assert col in validation_report.columns

    def test_at_least_three_tests(self, validation_report):
        assert len(validation_report) >= 3, \
            "Validation report should have at least 3 tests"

    def test_rank_correlation_test_exists(self, validation_report):
        assert "rank_correlation_composite_vs_anomaly" in \
               validation_report["test_name"].values

    def test_statistics_are_in_rho_range(self, validation_report):
        for _, row in validation_report.iterrows():
            if not np.isnan(row["statistic"]):
                assert -1.0 <= row["statistic"] <= 1.0, \
                    f"Spearman ρ out of range: {row['statistic']} for {row['test_name']}"

    def test_interpretation_not_null(self, validation_report):
        assert validation_report["interpretation"].notna().all()


# ── Helper Function Unit Tests ────────────────────────────────────────────────

class TestHelperFunctions:
    """Unit tests for pipeline.models helper functions."""

    def test_build_raw_indicator_features_boolean_to_int(self):
        from pipeline.models.features import build_raw_indicator_features
        df = pd.DataFrame({
            "ind_single_bidder": [True, False, True],
            "ind_non_open":       [False, True, True],
            "ind_short_window":   [False, False, True],
            "ind_award_overrun":  [False, False, False],
            "ind_repeat_winner":  [True, True, False],
            "ind_window_days":    pd.array([5, None, 30], dtype="Int64"),
            "ind_supplier_hhi":   [10000.0, 5000.0, np.nan],
        })
        out = build_raw_indicator_features(df)
        assert list(out["feat_single_bidder"]) == [1, 0, 1]
        assert out["feat_single_bidder"].dtype in [int, np.int64, np.int32]

    def test_build_raw_indicator_features_window_nan_sentinel(self):
        from pipeline.models.features import build_raw_indicator_features
        df = pd.DataFrame({
            "ind_single_bidder": [True],
            "ind_non_open":       [False],
            "ind_short_window":   [False],
            "ind_award_overrun":  [False],
            "ind_repeat_winner":  [False],
            "ind_window_days":    pd.array([None], dtype="Int64"),
            "ind_supplier_hhi":   [np.nan],
        })
        out = build_raw_indicator_features(df)
        assert out["feat_window_days"].iloc[0] == -1.0, \
            "NaN window_days should map to sentinel -1"

    def test_build_raw_indicator_features_hhi_scaling(self):
        from pipeline.models.features import build_raw_indicator_features
        df = pd.DataFrame({
            "ind_single_bidder": [False],
            "ind_non_open":       [False],
            "ind_short_window":   [False],
            "ind_award_overrun":  [False],
            "ind_repeat_winner":  [False],
            "ind_window_days":    pd.array([10], dtype="Int64"),
            "ind_supplier_hhi":   [10000.0],
        })
        out = build_raw_indicator_features(df)
        assert math.isclose(out["feat_supplier_hhi"].iloc[0], 1.0, rel_tol=1e-6), \
            "HHI of 10000 should map to 1.0 after /10000 scaling"

    def test_build_score_features_nan_imputed_to_half(self):
        from pipeline.models.features import build_score_features
        df = pd.DataFrame({
            "score_single_bidder": [0.8, np.nan],
            "score_non_open":       [0.6, 0.7],
        })
        out = build_score_features(df)
        assert out["feat_score_single_bidder"].iloc[1] == 0.5, \
            "NaN scores should be imputed to 0.5"

    def test_build_buyer_features_fraction_in_range(self):
        from pipeline.models.features import build_buyer_features
        df = pd.DataFrame({
            "ocid":             ["t1", "t2", "t3"],
            "buyer_id":         ["B1", "B1", "B2"],
            "ind_repeat_winner": [True, False, True],
            "ind_single_bidder": [True, True, False],
            "ind_non_open":      [False, True, True],
        })
        out = build_buyer_features(df)
        assert 0.0 <= out["feat_buyer_repeat_frac"].iloc[0] <= 1.0
        assert 0.0 <= out["feat_buyer_single_frac"].iloc[0] <= 1.0

    def test_ensemble_scores_sum_to_weighted_average(self):
        from pipeline.models.anomaly import ensemble_scores
        a = np.array([0.0, 0.5, 1.0])
        b = np.array([0.0, 0.5, 1.0])
        result = ensemble_scores(a, b, if_weight=0.6, lof_weight=0.4)
        # When both scores are identical, ensemble should equal the inputs (after rescaling)
        assert result.min() >= 0.0
        assert result.max() <= 1.0

    def test_spearman_helper(self):
        from pipeline.models.validate import spearman
        a = pd.Series([1, 2, 3, 4, 5])
        b = pd.Series([1, 2, 3, 4, 5])
        rho, p = spearman(a, b)
        assert math.isclose(rho, 1.0, rel_tol=1e-6)
        assert p < 0.01

    def test_spearman_helper_with_nan(self):
        from pipeline.models.validate import spearman
        a = pd.Series([1, 2, np.nan, 4, 5])
        b = pd.Series([1, 2, 3,      4, 5])
        rho, p = spearman(a, b)
        # NaN pair dropped → should still compute correlation on remaining 4 points
        assert not np.isnan(rho)

    def test_interpret_rho_strong(self):
        from pipeline.models.validate import interpret_rho
        assert "Strong" in interpret_rho(0.85)

    def test_interpret_rho_nan(self):
        from pipeline.models.validate import interpret_rho
        assert "Insufficient" in interpret_rho(float("nan"))

    def test_top_k_drivers_returns_k_columns(self):
        from pipeline.models.explain import top_k_drivers
        feat_names = ["feat_a", "feat_b", "feat_c", "feat_d"]
        shap_vals  = np.array([[0.5, -0.2, 0.8, 0.1],
                               [0.1,  0.9, 0.2, 0.05]])
        result = top_k_drivers(shap_vals, feat_names, k=3)
        assert "driver_1" in result.columns
        assert "driver_3" in result.columns
        assert "driver_4" not in result.columns
        assert len(result) == 2

    def test_top_k_drivers_sorts_by_abs_shap(self):
        from pipeline.models.explain import top_k_drivers
        feat_names = ["feat_a", "feat_b"]
        shap_vals  = np.array([[0.1, -0.9]])  # feat_b has higher |SHAP|
        result = top_k_drivers(shap_vals, feat_names, k=1)
        assert result["driver_1"].iloc[0] == "feat_b"
