"""
Public Procurement Red-Flag Engine
Page 1: Contract Explorer & Explainability (SHAP & Indicators)
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

try:
    from app.data_loader import (
        get_master_data,
        load_shap_values,
        load_indicators_normalised,
    )
    from app.components.risk_badge import (
        inject_custom_css,
        render_disclaimer_banner,
        FEATURE_FRIENDLY_NAMES,
        RISK_COLORS,
    )
except ModuleNotFoundError:
    from data_loader import (
        get_master_data,
        load_shap_values,
        load_indicators_normalised,
    )
    from components.risk_badge import (
        inject_custom_css,
        render_disclaimer_banner,
        FEATURE_FRIENDLY_NAMES,
        RISK_COLORS,
    )

st.set_page_config(
    page_title="Contract Explorer · Red-Flag Engine",
    layout="wide",
)

inject_custom_css()

st.markdown('<div class="section-eyebrow">CONTRACT AUDIT & ATTRIBUTION</div>', unsafe_allow_html=True)
st.title("Contract Explorer & Explainability")
st.markdown("Search, filter, and audit individual contracts with peer-normalized indicators and SHAP driver attributions.")

render_disclaimer_banner()

# Load Data
df = get_master_data()
shap_df = load_shap_values()

if df.empty:
    st.error("No Gold-tier data found.")
    st.stop()

# Filters
st.markdown("### Filter Contracts")
f_col1, f_col2, f_col3, f_col4 = st.columns([1.5, 1.2, 1.2, 1.2])

with f_col1:
    search_query = st.text_input("Search by OCID or Contracting Authority", value="")

with f_col2:
    tier_options = ["Critical", "High", "Medium", "Low"]
    selected_tiers = st.multiselect("Risk Tier", options=tier_options, default=["Critical", "High"])

with f_col3:
    methods = ["All"] + sorted(df["procurement_method"].dropna().unique().tolist())
    selected_method = st.selectbox("Procurement Procedure", options=methods, index=0)

with f_col4:
    anomaly_filter = st.selectbox("Anomaly Classification", options=["All", "Ensemble Outliers Only", "Normal Only"], index=0)

# Apply filters
filtered_df = df.copy()

if search_query.strip():
    q = search_query.strip().lower()
    filtered_df = filtered_df[
        filtered_df["ocid"].str.lower().str.contains(q)
        | filtered_df["buyer_name"].str.lower().str.contains(q)
    ]

if selected_tiers:
    filtered_df = filtered_df[filtered_df["risk_tier"].isin(selected_tiers)]

if selected_method != "All":
    filtered_df = filtered_df[filtered_df["procurement_method"] == selected_method]

if anomaly_filter == "Ensemble Outliers Only" and "anomaly_flag" in filtered_df.columns:
    filtered_df = filtered_df[filtered_df["anomaly_flag"] == True]
elif anomaly_filter == "Normal Only" and "anomaly_flag" in filtered_df.columns:
    filtered_df = filtered_df[filtered_df["anomaly_flag"] == False]

st.caption(f"Showing {len(filtered_df):,} matching contracts of {len(df):,} total records")

# Display filtered table
display_cols = [
    "ocid",
    "buyer_name",
    "risk_tier",
    "composite_pctile",
    "value_amount_eur",
    "procurement_method",
]
if "anomaly_score" in filtered_df.columns:
    display_cols.append("anomaly_score")
if "anomaly_flag" in filtered_df.columns:
    display_cols.append("anomaly_flag")
if "driver_1" in filtered_df.columns:
    display_cols.append("driver_1")

preview_df = filtered_df[display_cols].copy()
preview_df["value_amount_eur"] = preview_df["value_amount_eur"].apply(lambda v: f"EUR {v:,.0f}" if pd.notnull(v) else "—")
preview_df["composite_pctile"] = preview_df["composite_pctile"].apply(lambda v: f"{v*100:.1f}%")
if "anomaly_score" in preview_df.columns:
    preview_df["anomaly_score"] = preview_df["anomaly_score"].apply(lambda v: f"{v:.3f}" if pd.notnull(v) else "—")
if "anomaly_flag" in preview_df.columns:
    preview_df["anomaly_flag"] = preview_df["anomaly_flag"].apply(lambda f: "OUTLIER" if f else "NORMAL")

st.dataframe(
    preview_df.rename(
        columns={
            "ocid": "OCID",
            "buyer_name": "Contracting Authority",
            "risk_tier": "Risk Tier",
            "composite_pctile": "Risk Percentile",
            "value_amount_eur": "Value (EUR)",
            "procurement_method": "Procedure",
            "anomaly_score": "Anomaly Score",
            "anomaly_flag": "Anomaly Status",
            "driver_1": "Primary SHAP Driver",
        }
    ),
    use_container_width=True,
    height=260,
    hide_index=True,
)

st.divider()

# Contract Deep Dive
st.markdown("### Contract Audit & Root-Cause Analysis")

candidate_ocids = filtered_df["ocid"].tolist()
if not candidate_ocids:
    candidate_ocids = df["ocid"].tolist()

selected_ocid = st.selectbox(
    "Select Contract (OCID) for detailed breakdown:",
    options=candidate_ocids,
    index=0,
)

contract = df[df["ocid"] == selected_ocid].iloc[0]

# Metadata header cards
c1, c2, c3, c4 = st.columns(4)
with c1:
    st.markdown(
        f"""
        <div class="metric-card">
            <div class="metric-label">Contract Identifier</div>
            <div style="font-family: 'JetBrains Mono', monospace; font-size: 0.95rem; font-weight: 600; color: var(--text-color, #F8FAFC); word-break: break-all;">{contract['ocid']}</div>
            <div class="metric-sub">{contract.get('buyer_name', 'Unknown Authority')}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )
with c2:
    val = contract.get('value_amount_eur', 0)
    val_str = f"EUR {val:,.2f}" if pd.notnull(val) else "Unknown"
    st.markdown(
        f"""
        <div class="metric-card">
            <div class="metric-label">Contract Value</div>
            <div style="font-size: 1.45rem; font-weight: 700; color: var(--text-color, #F8FAFC);">{val_str}</div>
            <div class="metric-sub">Procedure: {contract.get('procurement_method', 'N/A')}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )
with c3:
    tier = contract.get('risk_tier', 'N/A')
    tier_cfg = RISK_COLORS.get(tier, {"pill": "#475569", "bg": "#F1F5F9", "border": "#CBD5E1", "text": "#334155"})
    st.markdown(
        f"""
        <div class="metric-card">
            <div class="metric-label">Risk Classification</div>
            <div style="margin-top: 4px;">
                <span style="background-color: {tier_cfg['bg']}; color: {tier_cfg['text']}; border: 1px solid {tier_cfg['border']}; padding: 3px 8px; border-radius: 4px; font-weight: 700; font-size: 0.85rem; letter-spacing: 0.05em; text-transform: uppercase;">{tier}</span>
            </div>
            <div class="metric-sub">{contract.get('composite_pctile', 0)*100:.1f}th peer percentile</div>
        </div>
        """,
        unsafe_allow_html=True,
    )
with c4:
    anom_flag = contract.get('anomaly_flag', False)
    anom_score = contract.get('anomaly_score', 0)
    anom_str = "OUTLIER" if anom_flag else "NORMAL"
    anom_color = "#DC2626" if anom_flag else "#16A34A"
    st.markdown(
        f"""
        <div class="metric-card">
            <div class="metric-label">Anomaly Status</div>
            <div style="font-size: 1.45rem; font-weight: 700; color: {anom_color};">{anom_str}</div>
            <div class="metric-sub">Score: {anom_score:.3f} (IF + LOF ensemble)</div>
        </div>
        """,
        unsafe_allow_html=True,
    )

st.markdown("<br>", unsafe_allow_html=True)

tab_indicators, tab_shap = st.tabs(["Peer-Normalized Indicators", "SHAP Feature Attribution"])

# Tab 1: Indicators
with tab_indicators:
    st.markdown("#### Peer-Normalized Indicator Percentiles")
    st.caption("Quantifies where this contract sits relative to other tenders in the identical CPV sector and value band.")

    indicator_items = [
        ("Single Bidder Risk", "score_single_bidder", "ind_single_bidder", 0.25, "Absence of tender competitors; single submission"),
        ("Non-Open Procedure", "score_non_open", "ind_non_open", 0.20, "Direct award, negotiated, or restricted procedure"),
        ("Short Submission Window", "score_short_window", "ind_short_window", 0.15, "Submission timeline below peer 25th percentile"),
        ("Window Days Anomaly", "score_window_days", "ind_window_days", 0.05, "Exact calendar day window relative to peer median"),
        ("Award Overrun", "score_award_overrun", "ind_award_overrun", 0.10, "Final award value exceeds original tender estimate"),
        ("Supplier Concentration (HHI)", "score_supplier_hhi", "ind_supplier_hhi", 0.15, "Market concentration among dominant vendors"),
        ("Repeat Winner Advantage", "score_repeat_winner", "ind_repeat_winner", 0.10, "Awardee previously won multiple tenders with buyer"),
    ]

    ind_data = []
    for label, score_col, raw_col, weight, desc in indicator_items:
        score_val = float(contract.get(score_col, 0.5)) if pd.notnull(contract.get(score_col)) else 0.5
        raw_val = contract.get(raw_col, "N/A")
        if isinstance(raw_val, float):
            raw_str = f"{raw_val:.3f}"
        elif isinstance(raw_val, (bool, int)):
            raw_str = str(raw_val)
        else:
            raw_str = str(raw_val)

        ind_data.append({
            "Indicator": label,
            "Peer-Norm Score (0-1)": score_val,
            "Weight": f"{weight*100:.0f}%",
            "Raw Value": raw_str,
            "Description": desc,
        })

    ind_df = pd.DataFrame(ind_data)

    fig_ind = px.bar(
        ind_df,
        x="Peer-Norm Score (0-1)",
        y="Indicator",
        orientation="h",
        range_x=[0, 1.0],
        color="Peer-Norm Score (0-1)",
        color_continuous_scale=["#16A34A", "#CA8A04", "#DC2626"],
        text="Peer-Norm Score (0-1)",
    )
    fig_ind.update_traces(texttemplate="%{text:.2f}", textposition="outside")
    fig_ind.update_layout(
        font=dict(family="Plus Jakarta Sans, sans-serif"),
        height=320,
        margin=dict(l=20, r=40, t=10, b=10),
        coloraxis_showscale=False,
        yaxis=dict(autorange="reversed"),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        xaxis=dict(gridcolor="#F1F5F9"),
    )
    st.plotly_chart(fig_ind, use_container_width=True)

    st.dataframe(
        ind_df[["Indicator", "Raw Value", "Peer-Norm Score (0-1)", "Weight", "Description"]],
        use_container_width=True,
        hide_index=True,
    )

# Tab 2: SHAP
with tab_shap:
    st.markdown("#### Machine Learning Explainability: SHAP Values")
    st.caption("SHAP (SHapley Additive exPlanations) computes the exact directional contribution of each feature to the outlier model.")

    if not shap_df.empty and selected_ocid in shap_df["ocid"].values:
        shap_row = shap_df[shap_df["ocid"] == selected_ocid].iloc[0]
        
        shap_cols = [c for c in shap_df.columns if c.startswith("shap_feat_")]
        shap_entries = []
        for c in shap_cols:
            feat_name = c.replace("shap_", "")
            friendly = FEATURE_FRIENDLY_NAMES.get(feat_name, feat_name)
            val = float(shap_row[c])
            shap_entries.append({"Feature": friendly, "SHAP Contribution": val})

        shap_plot_df = pd.DataFrame(shap_entries)
        shap_plot_df["Abs"] = shap_plot_df["SHAP Contribution"].abs()
        shap_plot_df = shap_plot_df.sort_values(by="Abs", ascending=False).head(10).sort_values(by="SHAP Contribution", ascending=True)

        shap_plot_df["Direction"] = shap_plot_df["SHAP Contribution"].apply(
            lambda x: "Increases Outlier Probability" if x > 0 else "Decreases Outlier Probability"
        )

        fig_shap = px.bar(
            shap_plot_df,
            x="SHAP Contribution",
            y="Feature",
            orientation="h",
            color="Direction",
            color_discrete_map={
                "Increases Outlier Probability": "#DC2626",
                "Decreases Outlier Probability": "#2563EB",
            },
            text="SHAP Contribution",
        )
        fig_shap.update_traces(texttemplate="%{text:+.3f}", textposition="outside")
        fig_shap.update_layout(
            font=dict(family="Plus Jakarta Sans, sans-serif"),
            height=360,
            margin=dict(l=20, r=50, t=10, b=20),
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(0,0,0,0)",
            xaxis=dict(gridcolor="#F1F5F9"),
            legend=dict(orientation="h", yanchor="bottom", y=-0.25, xanchor="center", x=0.5),
        )
        st.plotly_chart(fig_shap, use_container_width=True)

        st.markdown(
            f"""
            <div style="background: var(--secondary-background-color, rgba(255, 255, 255, 0.05)); border: 1px solid rgba(148, 163, 184, 0.25); border-radius: 8px; padding: 1rem; margin-top: 1rem; font-size: 0.88rem; color: var(--text-color, #F8FAFC);">
                <strong>Primary Model Drivers for this Contract:</strong><br>
                1. <code>{contract.get('driver_1', 'N/A')}</code> &mdash; SHAP: <code>{contract.get('driver_1_shap', 0.0):+.3f}</code><br>
                2. <code>{contract.get('driver_2', 'N/A')}</code> &mdash; SHAP: <code>{contract.get('driver_2_shap', 0.0):+.3f}</code><br>
                3. <code>{contract.get('driver_3', 'N/A')}</code> &mdash; SHAP: <code>{contract.get('driver_3_shap', 0.0):+.3f}</code>
            </div>
            """,
            unsafe_allow_html=True,
        )
    else:
        st.info("SHAP values not available for this record.")
