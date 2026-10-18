"""
Public Procurement Red-Flag Engine
Page 2: Buyer Concentration & Risk Profile
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import streamlit as st
import pandas as pd
import plotly.express as px

try:
    from app.data_loader import get_master_data
    from app.components.risk_badge import (
        inject_custom_css,
        render_disclaimer_banner,
        render_top_navigation,
        RISK_COLORS,
    )
except ModuleNotFoundError:
    from data_loader import get_master_data
    from components.risk_badge import (
        inject_custom_css,
        render_disclaimer_banner,
        render_top_navigation,
        RISK_COLORS,
    )

st.set_page_config(
    page_title="Buyer Risk & Concentration · Red-Flag Engine",
    layout="wide",
    initial_sidebar_state="expanded",
)

inject_custom_css()

st.markdown('<div class="section-eyebrow">INSTITUTIONAL ANALYSIS & CONCENTRATION</div>', unsafe_allow_html=True)
st.title("Buyer Risk & Concentration Profiles")
st.markdown("Analyze contracting authorities for institutional risk patterns, supplier market share, and repeat-winner tendencies.")

render_top_navigation("Buyer Risk")

render_disclaimer_banner()

df = get_master_data()
if df.empty:
    st.error("No Gold data available.")
    st.stop()

# Aggregate Buyer Metrics
buyer_group = df.groupby(["buyer_id", "buyer_name"]).agg(
    total_tenders=("ocid", "count"),
    total_spend_eur=("value_amount_eur", "sum"),
    mean_risk_pctile=("composite_pctile", "mean"),
    max_risk_pctile=("composite_pctile", "max"),
    single_bidder_rate=("ind_single_bidder", "mean"),
    non_open_rate=("ind_non_open", "mean"),
    repeat_winner_rate=("ind_repeat_winner", "mean"),
    mean_hhi=("ind_supplier_hhi", "mean"),
    critical_tenders=("risk_tier", lambda s: (s == "Critical").sum()),
    high_tenders=("risk_tier", lambda s: (s == "High").sum()),
).reset_index()

buyer_group["high_or_crit_count"] = buyer_group["critical_tenders"] + buyer_group["high_tenders"]
buyer_group["high_or_crit_pct"] = (buyer_group["high_or_crit_count"] / buyer_group["total_tenders"]) * 100

# Top Level Buyer Stats
b_c1, b_c2, b_c3, b_c4 = st.columns(4)
with b_c1:
    st.markdown(
        f"""
        <div class="metric-card">
            <div class="metric-label">Monitored Authorities</div>
            <div class="metric-value">{len(buyer_group):,}</div>
            <div class="metric-sub">Procuring entities in dataset</div>
        </div>
        """,
        unsafe_allow_html=True,
    )
with b_c2:
    repeat_buyers = len(buyer_group[buyer_group["total_tenders"] > 1])
    st.markdown(
        f"""
        <div class="metric-card">
            <div class="metric-label">Multi-Tender Authorities</div>
            <div class="metric-value">{repeat_buyers:,}</div>
            <div class="metric-sub">{(repeat_buyers/len(buyer_group))*100:.1f}% have >1 tender</div>
        </div>
        """,
        unsafe_allow_html=True,
    )
with b_c3:
    valid_hhi_buyers = buyer_group[buyer_group["total_tenders"] >= 5]
    avg_hhi = valid_hhi_buyers["mean_hhi"].mean() if not valid_hhi_buyers.empty else 0.0
    st.markdown(
        f"""
        <div class="metric-card">
            <div class="metric-label">Mean Supplier HHI</div>
            <div class="metric-value">{avg_hhi:,.0f}</div>
            <div class="metric-sub">Authorities with N ≥ 5 (10,000 = monopoly)</div>
        </div>
        """,
        unsafe_allow_html=True,
    )
with b_c4:
    max_buyer = buyer_group.sort_values(by="total_tenders", ascending=False).iloc[0]
    st.markdown(
        f"""
        <div class="metric-card">
            <div class="metric-label">Max Authority Volume</div>
            <div class="metric-value">{max_buyer['total_tenders']}</div>
            <div class="metric-sub">{str(max_buyer['buyer_name'])[:24]}...</div>
        </div>
        """,
        unsafe_allow_html=True,
    )

st.markdown("<br>", unsafe_allow_html=True)

# Bubble Chart: Spend vs Repeat Winner Rate
st.markdown("### Market Dynamics: Spend Volume vs. Repeat Winner Prevalence")
st.caption("Bubble size indicates tender count; color scale represents mean composite risk percentile.")

min_tenders = st.slider(
    "Minimum tenders awarded by authority to display:",
    min_value=1,
    max_value=20,
    value=5,
    help="Statistical threshold: concentration metrics (HHI, repeat winner) are only reliable for authorities with sufficient history (N >= 5)."
)
plot_buyers = buyer_group[buyer_group["total_tenders"] >= min_tenders].copy()

if not plot_buyers.empty:
    fig_bubble = px.scatter(
        plot_buyers,
        x="repeat_winner_rate",
        y="mean_risk_pctile",
        size="total_tenders",
        color="mean_risk_pctile",
        color_continuous_scale=["#16A34A", "#CA8A04", "#DC2626"],
        hover_name="buyer_name",
        hover_data={
            "total_tenders": True,
            "total_spend_eur": ":,.0f",
            "mean_risk_pctile": ":.2f",
            "single_bidder_rate": ":.1%",
            "repeat_winner_rate": ":.1%",
            "mean_hhi": ":.0f",
        },
        labels={
            "repeat_winner_rate": "Repeat Winner Rate",
            "mean_risk_pctile": "Average Composite Risk Percentile",
            "total_tenders": "Tender Count",
        },
        height=450,
    )
    fig_bubble.update_layout(
        font=dict(family="Plus Jakarta Sans, sans-serif"),
        margin=dict(l=20, r=20, t=20, b=20),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        xaxis=dict(gridcolor="#F1F5F9", tickformat=".0%"),
        yaxis=dict(gridcolor="#F1F5F9", tickformat=".0%"),
    )
    st.plotly_chart(fig_bubble, use_container_width=True)
else:
    st.info("No buyers meet the selected volume threshold.")

st.divider()

# Ranked Buyer Table
st.markdown("### Ranked Authority Risk Profiles")
st.caption("Sort contracting authorities by risk metrics and procurement concentration.")

b_filter_col1, b_filter_col2 = st.columns([2, 1])
with b_filter_col1:
    sort_by = st.selectbox(
        "Sort authorities by:",
        options=[
            ("Mean Risk Percentile", "mean_risk_pctile"),
            ("High/Critical Tender Count", "high_or_crit_count"),
            ("Total Tenders", "total_tenders"),
            ("Total Spend (EUR)", "total_spend_eur"),
            ("Supplier HHI", "mean_hhi"),
        ],
        format_func=lambda x: x[0],
    )[1]

with b_filter_col2:
    filter_min_5 = st.checkbox(
        "Show only authorities with N ≥ 5 tenders",
        value=True,
        help="Hides low-volume authorities where concentration metrics are mathematically degenerate.",
    )

if filter_min_5:
    ranked_source = buyer_group[buyer_group["total_tenders"] >= 5].copy()
else:
    ranked_source = buyer_group.copy()

ranked_source["history_badge"] = ranked_source["total_tenders"].apply(
    lambda n: "Robust (N ≥ 5)" if n >= 5 else "[Insufficient History (N < 5)]"
)

table_buyers = ranked_source.sort_values(by=sort_by, ascending=False).head(50).copy()
table_buyers["total_spend_eur"] = table_buyers["total_spend_eur"].apply(lambda v: f"EUR {v:,.0f}")
table_buyers["mean_risk_pctile"] = table_buyers["mean_risk_pctile"].apply(lambda v: f"{v*100:.1f}%")
table_buyers["single_bidder_rate"] = table_buyers["single_bidder_rate"].apply(lambda v: f"{v*100:.0f}%")
table_buyers["repeat_winner_rate"] = table_buyers["repeat_winner_rate"].apply(lambda v: f"{v*100:.0f}%" if pd.notnull(v) else "—")
table_buyers["mean_hhi"] = table_buyers["mean_hhi"].apply(lambda v: f"{v:,.0f}" if pd.notnull(v) else "—")

st.dataframe(
    table_buyers[[
        "buyer_name",
        "history_badge",
        "total_tenders",
        "total_spend_eur",
        "mean_risk_pctile",
        "high_or_crit_count",
        "single_bidder_rate",
        "repeat_winner_rate",
        "mean_hhi",
    ]].rename(
        columns={
            "buyer_name": "Contracting Authority",
            "history_badge": "Data Reliability",
            "total_tenders": "Tenders",
            "total_spend_eur": "Spend (EUR)",
            "mean_risk_pctile": "Mean Risk %ile",
            "high_or_crit_count": "High/Crit Count",
            "single_bidder_rate": "Single-Bidder %",
            "repeat_winner_rate": "Repeat-Winner %",
            "mean_hhi": "Mean HHI",
        }
    ),
    use_container_width=True,
    height=320,
    hide_index=True,
)

st.divider()

# Buyer Drilldown
st.markdown("### Contracting Authority Portfolio Audit")
buyer_names = sorted(buyer_group["buyer_name"].unique().tolist())
selected_b_name = st.selectbox("Select Authority to Inspect:", options=buyer_names, index=0)

b_contracts = df[df["buyer_name"] == selected_b_name]
n_contracts = len(b_contracts)

if n_contracts < 5:
    st.warning(
        f"⚠️ **[Insufficient History (N = {n_contracts} < 5)]**: "
        "This contracting authority has fewer than 5 tenders in the observation window. "
        "Supplier concentration (HHI) and repeat-winner indicators are suppressed to prevent false-positive monopoly flags from small-sample artifacts."
    )
else:
    st.success(f"✅ **[Sufficient History (N = {n_contracts})]**: Sample size meets statistical threshold for institutional concentration indices.")

b_sub_cols = [
    "ocid",
    "risk_tier",
    "composite_pctile",
    "value_amount_eur",
    "procurement_method",
    "ind_single_bidder",
    "ind_repeat_winner",
]
if "anomaly_flag" in b_contracts.columns:
    b_sub_cols.append("anomaly_flag")

b_display = b_contracts[b_sub_cols].copy()
b_display["value_amount_eur"] = b_display["value_amount_eur"].apply(lambda v: f"EUR {v:,.0f}" if pd.notnull(v) else "—")
b_display["composite_pctile"] = b_display["composite_pctile"].apply(lambda v: f"{v*100:.1f}%")
if "anomaly_flag" in b_display.columns:
    b_display["anomaly_flag"] = b_display["anomaly_flag"].apply(lambda f: "OUTLIER" if f else "NORMAL")

st.dataframe(
    b_display.rename(
        columns={
            "ocid": "OCID",
            "risk_tier": "Risk Tier",
            "composite_pctile": "Risk Percentile",
            "value_amount_eur": "Value (EUR)",
            "procurement_method": "Procedure",
            "ind_single_bidder": "Single Bidder",
            "ind_repeat_winner": "Repeat Winner",
            "anomaly_flag": "Anomaly Status",
        }
    ),
    use_container_width=True,
    hide_index=True,
)
