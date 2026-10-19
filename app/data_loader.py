"""
Public Procurement Red-Flag Engine - Shared Data Loader
Cached loaders for all Gold-tier Parquet datasets.
"""

from __future__ import annotations
from pathlib import Path
import re
import pandas as pd
import streamlit as st

DATA_DIR = Path(__file__).resolve().parent.parent / "data" / "gold"


# ── Privacy: Ukrainian FOP/IPN masking ────────────────────────────────────────

_IPN_RE = re.compile(r'\b(\d{3})\d{4}(\d{3})\b')


def mask_ipn(value: str | None) -> str | None:
    """
    Mask 10-digit Ukrainian Individual Taxpayer Numbers (IPN / ІПН).

    Ukrainian sole proprietors (FOP / ФОП) are identified by 10-digit tax
    numbers (e.g. 3039013512) rather than the 8-digit EDRPOU codes used by
    legal entities.  The middle four digits of an IPN encode the holder's
    date of birth and biological sex, making them personal data under GDPR
    and Ukrainian privacy law.

    This function replaces the middle four digits with '****':
        3039013512  →  303****512

    Pipe-delimited multi-supplier strings (e.g. "3039013512|36406334") are
    handled element-by-element: EDRPOU (8-digit) and other identifiers are
    left unchanged.
    """
    if value is None or pd.isna(value):
        return value
    return _IPN_RE.sub(r'\1****\2', str(value))


def mask_ipn_series(s: pd.Series) -> pd.Series:
    """Vectorised version of mask_ipn for a pandas Series."""
    return s.apply(mask_ipn)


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
        if "unexpectedly_uncompetitive" in df.columns:
            df["unexpectedly_uncompetitive"] = df["unexpectedly_uncompetitive"].fillna(False).astype(bool)

    # ── Privacy: mask 10-digit IPN numbers before any UI exposure ───────────────
    # If awards-derived supplier_ids ever get merged into the master frame,
    # redact the middle 4 digits of any 10-digit IPN so that FOP sole-proprietor
    # personal data is not rendered in the dashboard.
    for col in ["supplier_ids", "supplier_id", "award_supplier_ids"]:
        if col in df.columns:
            df[col] = mask_ipn_series(df[col])

    return df
