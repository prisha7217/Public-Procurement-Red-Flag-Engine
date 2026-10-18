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
        render_top_navigation,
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
        render_top_navigation,
        FEATURE_FRIENDLY_NAMES,
        RISK_COLORS,
    )

st.set_page_config(
    page_title="Contract Explorer · Red-Flag Engine",
    layout="wide",
    initial_sidebar_state="expanded",
)

inject_custom_css()

st.markdown('<div class="section-eyebrow">CONTRACT AUDIT & ATTRIBUTION</div>', unsafe_allow_html=True)
st.title("Contract Explorer & Explainability")
st.markdown("Search, filter, and audit individual contracts with peer-normalized indicators and SHAP driver attributions.")

render_top_navigation("Contract Explorer")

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

with st.expander("Competition Filter", expanded=False):
    comp_col1, comp_col2 = st.columns(2)
    with comp_col1:
        comp_filter = st.selectbox(
            "Competition Signal",
            options=["All", "Unexpectedly Uncompetitive Only", "Expected Outcome Only"],
            index=0,
        )
    with comp_col2:
        min_residual = st.slider(
            "Minimum Competition Residual",
            min_value=-1.0, max_value=1.0, value=-1.0, step=0.05,
            help="Residual = actual_single_bidder - model_predicted_prob. "
                 "Higher = more 'surprising' absence of competition.",
        )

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

if "competition_residual" in filtered_df.columns:
    if comp_filter == "Unexpectedly Uncompetitive Only":
        filtered_df = filtered_df[filtered_df["unexpectedly_uncompetitive"].astype(bool) == True]
    elif comp_filter == "Expected Outcome Only":
        filtered_df = filtered_df[filtered_df["unexpectedly_uncompetitive"].astype(bool) == False]
    filtered_df = filtered_df[filtered_df["competition_residual"].fillna(-1.0) >= min_residual]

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
if "competition_residual" in filtered_df.columns:
    display_cols.append("competition_residual")
if "unexpectedly_uncompetitive" in filtered_df.columns:
    display_cols.append("unexpectedly_uncompetitive")
if "driver_1" in filtered_df.columns:
    display_cols.append("driver_1")

preview_df = filtered_df[display_cols].copy()
preview_df["value_amount_eur"] = preview_df["value_amount_eur"].apply(lambda v: f"EUR {v:,.0f}" if pd.notnull(v) else "—")
preview_df["composite_pctile"] = preview_df["composite_pctile"].apply(lambda v: f"{v*100:.1f}%")
if "anomaly_score" in preview_df.columns:
    preview_df["anomaly_score"] = preview_df["anomaly_score"].apply(lambda v: f"{v:.3f}" if pd.notnull(v) else "—")
if "anomaly_flag" in preview_df.columns:
    preview_df["anomaly_flag"] = preview_df["anomaly_flag"].apply(lambda f: "OUTLIER" if f else "NORMAL")
if "competition_residual" in preview_df.columns:
    preview_df["competition_residual"] = preview_df["competition_residual"].apply(
        lambda v: f"{v:+.3f}" if pd.notnull(v) else "—"
    )
if "unexpectedly_uncompetitive" in preview_df.columns:
    preview_df["unexpectedly_uncompetitive"] = preview_df["unexpectedly_uncompetitive"].apply(
        lambda v: "FLAGGED" if v else "—"
    )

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
            "competition_residual": "Competition Residual",
            "unexpectedly_uncompetitive": "Uncompetitive Flag",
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

# Metadata header cards — 5 columns: OCID | Value | Risk | Anomaly | Competition
c1, c2, c3, c4, c5 = st.columns(5)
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
with c5:
    comp_flag  = bool(contract.get('unexpectedly_uncompetitive', False))
    comp_resid = contract.get('competition_residual', None)
    comp_prob  = contract.get('pred_prob_single_bidder', None)
    comp_label = "FLAGGED" if comp_flag else "EXPECTED"
    comp_color = "#DC2626" if comp_flag else "#16A34A"
    resid_str  = f"{comp_resid:+.3f}" if comp_resid is not None and pd.notnull(comp_resid) else "N/A"
    prob_str   = f"{comp_prob:.0%}" if comp_prob is not None and pd.notnull(comp_prob) else "N/A"
    st.markdown(
        f"""
        <div class="metric-card">
            <div class="metric-label">Competition Signal</div>
            <div style="font-size: 1.45rem; font-weight: 700; color: {comp_color};">{comp_label}</div>
            <div class="metric-sub">Predicted prob: {prob_str} | Residual: {resid_str}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


st.markdown("<br>", unsafe_allow_html=True)

tab_indicators, tab_shap, tab_competition = st.tabs([
    "Peer-Normalized Indicators",
    "SHAP Feature Attribution",
    "Competition Signal",
])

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

# Tab 3: Competition Signal
with tab_competition:
    st.markdown("#### Competition-Expectation Model")
    st.caption(
        "Pre-outcome LightGBM model predicts single-bid probability from structural features. "
        "The residual measures how much more (or less) uncompetitive the outcome was than expected."
    )

    comp_prob  = contract.get('pred_prob_single_bidder', None)
    comp_resid = contract.get('competition_residual', None)
    comp_flag  = bool(contract.get('unexpectedly_uncompetitive', False))

    if comp_prob is None or pd.isnull(comp_prob):
        st.info("Competition model scores not yet available — run `pipeline/models/competition.py` first.")
    else:
        g1, g2, g3 = st.columns(3)

        with g1:
            # Gauge: predicted probability
            fig_gauge = go.Figure(go.Indicator(
                mode="gauge+number",
                value=float(comp_prob) * 100,
                number={"suffix": "%", "font": {"size": 28, "family": "Plus Jakarta Sans"}},
                title={"text": "Predicted Single-Bid Probability", "font": {"size": 13}},
                gauge={
                    "axis": {"range": [0, 100], "tickwidth": 1},
                    "bar": {"color": "#2563EB"},
                    "steps": [
                        {"range": [0, 40],  "color": "rgba(22,163,74,0.15)"},
                        {"range": [40, 70], "color": "rgba(202,138,4,0.15)"},
                        {"range": [70, 100], "color": "rgba(220,38,38,0.15)"},
                    ],
                    "threshold": {
                        "line": {"color": "#DC2626", "width": 2},
                        "thickness": 0.8,
                        "value": float(comp_prob) * 100,
                    },
                },
            ))
            fig_gauge.update_layout(
                height=220,
                margin=dict(l=20, r=20, t=40, b=10),
                paper_bgcolor="rgba(0,0,0,0)",
                font=dict(family="Plus Jakarta Sans, sans-serif"),
            )
            st.plotly_chart(fig_gauge, use_container_width=True)

        with g2:
            # Residual bar
            resid_val = float(comp_resid)
            resid_color = "#DC2626" if resid_val > 0 else "#2563EB"
            fig_resid = go.Figure(go.Bar(
                x=[resid_val],
                y=["Residual"],
                orientation="h",
                marker_color=resid_color,
                text=[f"{resid_val:+.3f}"],
                textposition="outside",
            ))
            fig_resid.update_layout(
                title={"text": "Competition Residual", "font": {"size": 13}},
                height=220,
                margin=dict(l=20, r=60, t=40, b=10),
                paper_bgcolor="rgba(0,0,0,0)",
                plot_bgcolor="rgba(0,0,0,0)",
                xaxis=dict(range=[-1.05, 1.05], gridcolor="rgba(148,163,184,0.2)", zeroline=True, zerolinecolor="#94A3B8"),
                font=dict(family="Plus Jakarta Sans, sans-serif"),
            )
            st.plotly_chart(fig_resid, use_container_width=True)

        with g3:
            # Interpretation card
            if comp_flag:
                interp_color  = "#DC2626"
                interp_title  = "Unexpectedly Uncompetitive"
                interp_body   = (
                    f"This tender attracted only one bidder despite the model predicting "
                    f"a {comp_prob:.0%} single-bid probability based on its structural "
                    f"characteristics. The positive residual ({comp_resid:+.3f}) indicates "
                    f"the outcome was more uncompetitive than the market baseline predicts. "
                    f"This is an independent signal that reinforces any composite risk flag."
                )
            elif comp_prob is not None and comp_prob < 0.5:
                interp_color  = "#16A34A"
                interp_title  = "Expected Competitive Outcome"
                interp_body   = (
                    f"The model predicted a {comp_prob:.0%} probability of single-bidding. "
                    f"The actual outcome aligns with structural expectations for tenders in "
                    f"this sector and value band. No unexpectedness signal."
                )
            else:
                interp_color  = "#CA8A04"
                interp_title  = "Structurally High Single-Bid Risk"
                interp_body   = (
                    f"The model predicted a {comp_prob:.0%} probability of single-bidding, "
                    f"reflecting the sector's structural tendency for limited competition. "
                    f"The actual single-bidder outcome is therefore less surprising and "
                    f"should be interpreted in that context."
                )

            st.markdown(
                f"""
                <div style="
                    background: var(--secondary-background-color, rgba(255,255,255,0.05));
                    border-left: 4px solid {interp_color};
                    border-radius: 0 8px 8px 0;
                    padding: 1rem 1.2rem;
                    height: 195px;
                    overflow-y: auto;
                ">
                    <div style="font-weight: 700; color: {interp_color}; font-size: 0.95rem; margin-bottom: 0.5rem;"
                    >{interp_title}</div>
                    <div style="font-size: 0.85rem; color: var(--text-color, #F8FAFC); line-height: 1.55;"
                    >{interp_body}</div>
                </div>
                """,
                unsafe_allow_html=True,
            )

        st.markdown("""
        <div style="margin-top: 1rem; padding: 0.75rem 1rem;
             background: rgba(37,99,235,0.08); border: 1px solid rgba(37,99,235,0.2);
             border-radius: 6px; font-size: 0.82rem; color: var(--text-color, #E2E8F0);">
            <strong>Methodological note:</strong> The competition model uses ONLY pre-outcome features
            (procedure type, CPV sector, value band, log contract value, submission window,
            buyer historical rate, peer group depth). <code>numberOfTenderers</code> is strictly excluded.
            On the current single-month dataset a stratified random split is used; temporal splitting
            activates automatically once multi-year data is available.
        </div>
        """, unsafe_allow_html=True)

