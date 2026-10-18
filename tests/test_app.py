"""
Test suite for Streamlit app data loaders and presentation logic.
"""

from __future__ import annotations
import sys
from pathlib import Path
import pytest
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.data_loader import (
    load_scores,
    load_anomaly_scores,
    load_shap_summary,
    load_shap_values,
    load_threshold_bunching,
    load_validation_report,
    get_master_data,
)
from app.components.risk_badge import (
    get_risk_badge_html,
    RISK_COLORS,
    INDICATOR_LABELS,
)


def test_load_scores():
    df = load_scores()
    assert not df.empty, "Scores dataframe should not be empty"
    assert "ocid" in df.columns
    assert "risk_tier" in df.columns
    assert "composite_pctile" in df.columns


def test_load_anomaly_scores():
    df = load_anomaly_scores()
    assert not df.empty, "Anomaly scores should not be empty"
    assert "anomaly_score" in df.columns
    assert "anomaly_flag" in df.columns


def test_load_shap_data():
    summary_df = load_shap_summary()
    assert not summary_df.empty, "SHAP summary should not be empty"
    assert "driver_1" in summary_df.columns
    assert "driver_1_shap" in summary_df.columns

    values_df = load_shap_values()
    assert not values_df.empty, "SHAP values should not be empty"
    assert "shap_feat_single_bidder" in values_df.columns


def test_load_integrity_and_validation():
    bunching = load_threshold_bunching()
    assert not bunching.empty, "Threshold bunching should not be empty"
    assert "chi2_stat" in bunching.columns

    val = load_validation_report()
    assert not val.empty, "Validation report should not be empty"
    assert "test_name" in val.columns


def test_get_master_data():
    master = get_master_data()
    assert not master.empty, "Master dataframe should not be empty"
    assert "ocid" in master.columns
    assert "risk_tier" in master.columns
    assert "anomaly_score" in master.columns
    scores = load_scores()
    assert len(master) == len(scores)
    assert len(master) >= 1000


def test_risk_badges():
    for tier in ["Critical", "High", "Medium", "Low"]:
        html = get_risk_badge_html(tier)
        assert tier in html
        assert "background-color" in html
