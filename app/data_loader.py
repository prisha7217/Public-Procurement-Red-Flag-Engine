"""
Public Procurement Red-Flag Engine - Shared Data Loader
Cached loaders for all Gold-tier Parquet datasets.
"""

from __future__ import annotations
from pathlib import Path
import pandas as pd
import streamlit as st

DATA_DIR = Path(__file__).resolve().parent.parent / "data" / "gold"


@st.cache_data(show_spinner=False)
def load_scores() -> pd.DataFrame:
    """Load contract risk scores with composite percentiles and risk tiers."""
    p = DATA_DIR / "scores.parquet"
    if not p.exists():
        st.error(f"Scores data not found at {p}. Please run Phase 4 & 5 pipelines.")
        return pd.DataFrame()
    return pd.read_parquet(p)


@st.cache_data(show_spinner=False)
def load_anomaly_scores() -> pd.DataFrame:
    """Load Isolation Forest and LOF anomaly scores."""
    p = DATA_DIR / "anomaly_scores.parquet"
    if not p.exists():
        return pd.DataFrame()
    return pd.read_parquet(p)


@st.cache_data(show_spinner=False)
def load_shap_summary() -> pd.DataFrame:
    """Load top 3 SHAP explanation drivers per contract."""
    p = DATA_DIR / "shap_summary.parquet"
    if not p.exists():
        return pd.DataFrame()
    return pd.read_parquet(p)


@st.cache_data(show_spinner=False)
def load_shap_values() -> pd.DataFrame:
    """Load all feature SHAP values per contract."""
    p = DATA_DIR / "shap_values.parquet"
    if not p.exists():
        return pd.DataFrame()
    return pd.read_parquet(p)


@st.cache_data(show_spinner=False)
def load_tenders_gold() -> pd.DataFrame:
    """Load enriched gold tenders metadata."""
    p = DATA_DIR / "tenders_gold.parquet"
    if not p.exists():
        return pd.DataFrame()
    return pd.read_parquet(p)


@st.cache_data(show_spinner=False)
def load_threshold_bunching() -> pd.DataFrame:
    """Load threshold bunching analysis and chi-squared test results."""
    p = DATA_DIR / "threshold_bunching.parquet"
    if not p.exists():
        return pd.DataFrame()
    return pd.read_parquet(p)


@st.cache_data(show_spinner=False)
def load_validation_report() -> pd.DataFrame:
    """Load pipeline empirical validation report."""
    p = DATA_DIR / "validation_report.parquet"
    if not p.exists():
        return pd.DataFrame()
    return pd.read_parquet(p)


@st.cache_data(show_spinner=False)
def load_indicators_normalised() -> pd.DataFrame:
    """Load normalized indicator values."""
    p = DATA_DIR / "indicators_normalised.parquet"
    if not p.exists():
        return pd.DataFrame()
    return pd.read_parquet(p)


@st.cache_data(show_spinner=False)
def load_competition_scores() -> pd.DataFrame:
    """
    Load competition-expectation model outputs.
    Columns: ocid, pred_prob_single_bidder, competition_residual,
             unexpectedly_uncompetitive, split_set, split_method.
    """
    p = DATA_DIR / "competition_scores.parquet"
    if not p.exists():
        return pd.DataFrame()
    return pd.read_parquet(p)


@st.cache_data(show_spinner=False)
def get_master_data() -> pd.DataFrame:
    """
    Merge scores, anomaly flags, SHAP drivers, and competition-expectation
    model signals into a unified contract-level dataframe.
    """
    scores = load_scores()
    if scores.empty:
        return pd.DataFrame()

    anomaly = load_anomaly_scores()
    shap_sum = load_shap_summary()
    tenders = load_tenders_gold()
    competition = load_competition_scores()

    df = scores.copy()

    # Merge anomaly columns
    if not anomaly.empty and "anomaly_score" in anomaly.columns:
        anomaly_cols = [c for c in ["ocid", "if_score", "lof_score", "anomaly_score", "anomaly_flag", "anomaly_rank"] if c in anomaly.columns]
        df = df.merge(anomaly[anomaly_cols], on="ocid", how="left")

    # Merge SHAP top drivers
    if not shap_sum.empty:
        df = df.merge(shap_sum, on="ocid", how="left")

    # Merge tender title & description if present
    if not tenders.empty:
        extra_cols = [c for c in ["ocid", "title", "description", "release_date", "status", "cpv_description"] if c in tenders.columns]
        df = df.merge(tenders[extra_cols], on="ocid", how="left")

    # Merge competition-expectation model signals
    if not competition.empty:
        comp_cols = [c for c in [
            "ocid", "pred_prob_single_bidder", "competition_residual",
            "unexpectedly_uncompetitive",
        ] if c in competition.columns]
        df = df.merge(competition[comp_cols], on="ocid", how="left")

    return df
