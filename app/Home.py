"""
Public Procurement Red-Flag Engine
Main Executive Overview Dashboard (Home.py)
"""

import sys
from pathlib import Path

# Ensure repository root is on sys.path regardless of execution directory
ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

try:
    from app.data_loader import (
        load_scores,
        load_anomaly_scores,
        get_master_data,
    )
    from app.components.risk_badge import (
        inject_custom_css,
        render_disclaimer_banner,
        render_top_navigation,
        RISK_COLORS,
    )
except ModuleNotFoundError:
    from data_loader import (
        load_scores,
        load_anomaly_scores,
        get_master_data,
    )
    from components.risk_badge import (
        inject_custom_css,
        render_disclaimer_banner,
        render_top_navigation,
        RISK_COLORS,
    )

# Page configuration
st.set_page_config(
    page_title="Public Procurement Red-Flag Engine",
    layout="wide",
    initial_sidebar_state="expanded",
)

inject_custom_css()

# Sidebar
with st.sidebar:
    st.markdown('<div class="section-eyebrow">INTELLIGENCE PLATFORM</div>', unsafe_allow_html=True)
    st.markdown("### Red-Flag Engine")
    st.caption("Release 0.1.0-alpha · ProZorro OCDS 2021")
    st.divider()
    
    st.markdown("**Core Modules**")
    st.markdown("""
    - **Overview**: System triage & summary metrics
    - **Contract Explorer**: Audit & SHAP drivers
    - **Buyer Risk**: Concentration & repeat winners
    - **Indicators & Integrity**: Bunching & correlations
    - **Methodology**: Model card & validation suite
    """)
    st.divider()
    
    st.markdown("**Data Lineage**")
    st.caption("Gold tables active · 3,000 contracts · 70 peer groups")
    st.caption("MSc Data Science Portfolio · Prisha Gupta")

# Header
st.markdown('<div class="section-eyebrow">EXECUTIVE INTELLIGENCE DASHBOARD</div>', unsafe_allow_html=True)
st.title("Public Procurement Red-Flag Engine")
st.markdown("Peer-normalized risk scoring, unsupervised anomaly detection, and explainable audit triage for public procurement.")

render_top_navigation("Overview")

render_disclaimer_banner()

# Load Data
df = get_master_data()
if df.empty:
    st.error("Gold data layer is not accessible. Please ensure Phase 4 and Phase 5 pipelines have been run.")
    st.stop()

# Compute Top-Level KPIs
total_contracts = len(df)
total_value_eur = df["value_amount_eur"].dropna().sum()
high_critical_count = len(df[df["risk_tier"].isin(["High", "Critical"])])
high_critical_pct = (high_critical_count / total_contracts) * 100 if total_contracts > 0 else 0

anomaly_count = 0
if "anomaly_flag" in df.columns:
    anomaly_count = int(df["anomaly_flag"].sum())
anomaly_pct = (anomaly_count / total_contracts) * 100 if total_contracts > 0 else 0

unique_buyers = df["buyer_id"].nunique()

# Display Top KPI Cards
c1, c2, c3, c4 = st.columns(4)

with c1:
    st.markdown(
        f"""
        <div class="metric-card">
            <div class="metric-label">Contracts Monitored</div>
            <div class="metric-value">{total_contracts:,}</div>
            <div class="metric-sub">{unique_buyers:,} distinct contracting authorities</div>
        </div>
        """,
        unsafe_allow_html=True,
    )

with c2:
    st.markdown(
        f"""
        <div class="metric-card">
            <div class="metric-label">High / Critical Risk</div>
            <div class="metric-value">{high_critical_count:,}</div>
            <div class="metric-sub">{high_critical_pct:.1f}% prioritized for human review</div>
        </div>
        """,
        unsafe_allow_html=True,
    )

with c3:
    st.markdown(
        f"""
        <div class="metric-card">
            <div class="metric-label">Analyzed Spend</div>
            <div class="metric-value">EUR {total_value_eur/1e6:.2f}M</div>
            <div class="metric-sub">Indexed across all CPV industry sectors</div>
        </div>
        """,
        unsafe_allow_html=True,
    )

with c4:
    st.markdown(
        f"""
        <div class="metric-card">
            <div class="metric-label">Ensemble Anomalies</div>
            <div class="metric-value">{anomaly_count:,}</div>
            <div class="metric-sub">{anomaly_pct:.1f}% multivariate outliers (IF + LOF)</div>
        </div>
        """,
        unsafe_allow_html=True,
    )

st.markdown("<br>", unsafe_allow_html=True)

# Visualizations Row: Risk Tier Distribution & Bivariate Quadrant
col_chart_left, col_chart_right = st.columns([1, 1.35])

color_map = {
    "Critical": RISK_COLORS["Critical"]["pill"],
    "High": RISK_COLORS["High"]["pill"],
    "Medium": RISK_COLORS["Medium"]["pill"],
    "Low": RISK_COLORS["Low"]["pill"],
}

with col_chart_left:
    st.markdown("### Risk Tier Allocation")
    st.caption("Distribution of contracts across calibrated risk thresholds.")
    
    tier_counts = df["risk_tier"].value_counts().reindex(["Critical", "High", "Medium", "Low"]).fillna(0)
    
    fig_pie = go.Figure(
        data=[
            go.Pie(
                labels=tier_counts.index,
                values=tier_counts.values,
                hole=0.62,
                marker=dict(colors=[color_map[k] for k in tier_counts.index], line=dict(color="#FFFFFF", width=2)),
                textinfo="label+percent",
                hoverinfo="label+value+percent",
            )
        ]
    )
    fig_pie.update_layout(
        font=dict(family="Plus Jakarta Sans, sans-serif"),
        showlegend=True,
        legend=dict(orientation="h", yanchor="bottom", y=-0.18, xanchor="center", x=0.5),
        margin=dict(l=10, r=10, t=10, b=20),
        height=320,
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
    )
    st.plotly_chart(fig_pie, use_container_width=True)

with col_chart_right:
    st.markdown("### Bivariate Risk Concordance")
    st.caption("Rule-based composite risk percentile vs. unsupervised anomaly score.")
    
    if "anomaly_score" in df.columns:
        fig_scatter = px.scatter(
            df,
            x="composite_pctile",
            y="anomaly_score",
            color="risk_tier",
            color_discrete_map=color_map,
            hover_data={
                "ocid": True,
                "buyer_name": True,
                "value_amount_eur": ":,.0f",
                "composite_pctile": ":.3f",
                "anomaly_score": ":.3f",
            },
            labels={
                "composite_pctile": "Rule-Based Composite Percentile",
                "anomaly_score": "Ensemble Anomaly Score",
                "risk_tier": "Risk Tier",
            },
            opacity=0.6,
        )
        
        # Quadrant threshold lines
        fig_scatter.add_vline(x=0.85, line_width=1, line_dash="dot", line_color="#94A3B8")
        fig_scatter.add_hline(y=0.55, line_width=1, line_dash="dot", line_color="#94A3B8")
        
        fig_scatter.update_layout(
            font=dict(family="Plus Jakarta Sans, sans-serif"),
            margin=dict(l=20, r=20, t=10, b=20),
            height=320,
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(0,0,0,0)",
            xaxis=dict(gridcolor="#F1F5F9", zeroline=False),
            yaxis=dict(gridcolor="#F1F5F9", zeroline=False),
            legend=dict(orientation="h", yanchor="bottom", y=-0.28, xanchor="center", x=0.5),
        )
        st.plotly_chart(fig_scatter, use_container_width=True)
    else:
        st.info("Anomaly scores not available.")

st.divider()

# High-Priority Triage Queue Table
st.markdown("### High-Priority Triage Queue")
st.caption("Top contracts ranked by composite risk percentile with unsupervised outlier verification and primary SHAP driver.")

triage_cols = [
    "ocid",
    "buyer_name",
    "risk_tier",
    "composite_pctile",
    "value_amount_eur",
    "procurement_method",
]
if "anomaly_flag" in df.columns:
    triage_cols.append("anomaly_flag")
if "driver_1" in df.columns:
    triage_cols.append("driver_1")

top_triage = df.sort_values(by="composite_pctile", ascending=False).head(10)[triage_cols].copy()

top_triage["value_amount_eur"] = top_triage["value_amount_eur"].apply(lambda v: f"EUR {v:,.0f}" if pd.notnull(v) else "—")
top_triage["composite_pctile"] = top_triage["composite_pctile"].apply(lambda v: f"{v*100:.1f}%")

if "anomaly_flag" in top_triage.columns:
    top_triage["anomaly_flag"] = top_triage["anomaly_flag"].apply(lambda f: "OUTLIER" if f else "NORMAL")

col_renames = {
    "ocid": "OCID",
    "buyer_name": "Contracting Authority",
    "risk_tier": "Risk Tier",
    "composite_pctile": "Risk Percentile",
    "value_amount_eur": "Value (EUR)",
    "procurement_method": "Procedure",
    "anomaly_flag": "Anomaly Status",
    "driver_1": "Primary SHAP Driver",
}

st.dataframe(
    top_triage.rename(columns=col_renames),
    use_container_width=True,
    hide_index=True,
)

st.markdown(
    """
    <div style="font-size: 0.82rem; color: #64748B; margin-top: 0.5rem;">
        Navigate via the sidebar to <strong>Contract Explorer</strong> for SHAP feature waterfalls, 
        or <strong>Buyer Risk</strong> for institutional concentration profiles.
    </div>
    """,
    unsafe_allow_html=True,
)
