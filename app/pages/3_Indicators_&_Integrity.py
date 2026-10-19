"""
Public Procurement Red-Flag Engine
Page 3: Red Flag Indicators & Integrity Tests (Threshold Bunching)
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import streamlit as st
import pandas as pd
import numpy as np
import plotly.express as px
import plotly.graph_objects as go

try:
    from app.data_loader import (
        get_master_data,
        load_threshold_bunching,
    )
    from app.components.risk_badge import (
        inject_custom_css,
        render_disclaimer_banner,
        render_top_navigation,
        INDICATOR_LABELS,
    )
except ModuleNotFoundError:
    from data_loader import (
        get_master_data,
        load_threshold_bunching,
    )
    from components.risk_badge import (
        inject_custom_css,
        render_disclaimer_banner,
        render_top_navigation,
        INDICATOR_LABELS,
    )

st.set_page_config(
    page_title="Indicators & Integrity Tests · Red-Flag Engine",
    layout="wide",
    initial_sidebar_state="expanded",
)

inject_custom_css()

st.markdown('<div class="section-eyebrow">STATISTICAL CORRELATION & THRESHOLD INTEGRITY</div>', unsafe_allow_html=True)
st.title("Red Flag Indicators & Integrity Tests")
st.markdown("Investigate statistical correlations between risk red flags and audit threshold bunching behavior.")

render_top_navigation("Indicators & Integrity")

render_disclaimer_banner()

df = get_master_data()
bunching_df = load_threshold_bunching()

if df.empty:
    st.error("No Gold-tier data available.")
    st.stop()

tab_corr, tab_bunching = st.tabs(["Indicator Correlation & Prevalence", "Statutory Threshold Bunching"])

# Tab 1: Correlation & Prevalence
with tab_corr:
    st.markdown("#### Indicator Prevalence in Monitored Sample")
    st.caption("Proportion of contracts triggering each red-flag indicator.")

    raw_ind_cols = [
        ("Single Bidder Submitted", "ind_single_bidder"),
        ("Non-Open Procedure Used", "ind_non_open"),
        ("Short Tender Window (< Peer 25th)", "ind_short_window"),
        ("Award Exceeded Estimate (Overrun)", "ind_award_overrun"),
        ("Repeat Winner Awardee", "ind_repeat_winner"),
    ]

    prev_data = []
    for label, col in raw_ind_cols:
        if col in df.columns:
            cnt = int(df[col].sum())
            pct = (cnt / len(df)) * 100
            prev_data.append({"Indicator": label, "Flagged Contracts": cnt, "Prevalence": f"{pct:.1f}%"})

    prev_df = pd.DataFrame(prev_data)
    st.dataframe(prev_df, use_container_width=True, hide_index=True)

    st.markdown("<br>", unsafe_allow_html=True)
    st.markdown("#### Inter-Indicator Correlation Matrix")
    st.caption("Spearman rank correlations across peer-normalized risk indicator scores (0 to 1).")

    score_cols = [
        "score_single_bidder",
        "score_non_open",
        "score_short_window",
        "score_window_days",
        "score_award_overrun",
        "score_supplier_hhi",
        "score_repeat_winner",
    ]
    avail_cols = [c for c in score_cols if c in df.columns]

    if len(avail_cols) > 1:
        corr_matrix = df[avail_cols].corr(method="spearman").round(3)
        clean_labels = [INDICATOR_LABELS.get(c, c).replace(" Risk", "").replace(" (Peer-Norm)", "") for c in avail_cols]
        corr_matrix.columns = clean_labels
        corr_matrix.index = clean_labels

        fig_heat = px.imshow(
            corr_matrix,
            text_auto=True,
            aspect="auto",
            color_continuous_scale="RdBu_r",
            zmin=-0.5,
            zmax=0.5,
        )
        fig_heat.update_layout(
            font=dict(family="Plus Jakarta Sans, sans-serif"),
            height=420,
            margin=dict(l=20, r=20, t=20, b=20),
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(0,0,0,0)",
        )
        st.plotly_chart(fig_heat, use_container_width=True)

        st.caption(
            "Note: Peer normalization isolates idiosyncratic deviations by controlling for market size and CPV sector conventions."
        )

        with st.expander("Why are certain cells blank in this matrix?", expanded=False):
            st.markdown(
                """
                **Blank cells occur where an indicator has zero variance ($\sigma = 0$), making correlation mathematically undefined ($\frac{0}{0} = \text{NaN}$):**

                - **Non-Open Procedure (Entire Row & Column):** Procedure type (`procurement_method`) is one of the four partitioning axes used to construct peer groups (`method × CPV sector × value band × year`). Because every contract in a peer group shares the exact same procedure type by definition, within-group variance is zero. Every contract receives the neutral median score of `0.5`, resulting in $\sigma = 0.000$ across all 3,000 records.
                - **Window Days Anomaly × Award Overrun:** In this sample, 314 contracts published tender submission window dates. Within that specific subset, exactly zero contracts experienced an award overrun (`score_award_overrun = 0.5` across all 314). On complete pairwise observations, zero variance similarly yields $\text{NaN}$.

                *Cross-market insight: When calculated on raw un-normalized indicator flags, Non-Open Procedure correlates strongly with Single Bidder (+0.745), aligning with procurement theory.*
                """
            )

# Tab 2: Threshold Bunching
with tab_bunching:
    st.markdown("#### Statutory Threshold Bunching Analysis (Chetty/Kleven Counterfactual Bunching Estimator)")
    st.markdown(
        """
        Public procurement frameworks establish legal value thresholds above which full open competitive tenders are mandatory. 
        Procurement agents seeking to bypass open competition may divide contracts or misprice values just below legal limits.
        """
    )

    if not bunching_df.empty:
        chart_rows = []
        for _, row in bunching_df.iterrows():
            if "threshold_uah" in row and pd.notnull(row["threshold_uah"]):
                t_label = f"{row['threshold_uah']:,.0f} UAH"
                if row.get("is_placebo", False):
                    t_label += " [Placebo]"
                else:
                    t_label += " [Statutory]"
            else:
                t_label = f"EUR {row['threshold_eur']:,}"
            chart_rows.append({"Threshold": t_label, "Side": "Below Threshold (Avoidance Window)", "Count": row["count_below"]})
            chart_rows.append({"Threshold": t_label, "Side": "Above Threshold (Open Tender Window)", "Count": row["count_above"]})

        chart_df = pd.DataFrame(chart_rows)

        fig_bunch = px.bar(
            chart_df,
            x="Threshold",
            y="Count",
            color="Side",
            barmode="group",
            color_discrete_map={
                "Below Threshold (Avoidance Window)": "#DC2626",
                "Above Threshold (Open Tender Window)": "#2563EB",
            },
            text="Count",
        )
        fig_bunch.update_traces(textposition="outside")
        fig_bunch.update_layout(
            font=dict(family="Plus Jakarta Sans, sans-serif"),
            height=380,
            margin=dict(l=20, r=20, t=20, b=20),
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(0,0,0,0)",
            xaxis=dict(gridcolor="#F1F5F9"),
            yaxis=dict(gridcolor="#F1F5F9"),
            legend=dict(orientation="h", yanchor="bottom", y=-0.22, xanchor="center", x=0.5),
        )
        st.plotly_chart(fig_bunch, use_container_width=True)

        st.markdown("#### Econometric Discontinuity & Excess Mass Test Statistics")
        summary_table = bunching_df.copy()

        if "threshold_uah" in summary_table.columns:
            summary_table["threshold_display"] = summary_table.apply(
                lambda r: f"{r['threshold_uah']:,.0f} UAH (≈ €{r['threshold_eur']:,.0f})", axis=1
            )
            summary_table["type_display"] = summary_table["is_placebo"].apply(
                lambda p: "Placebo Control" if p else "Statutory Cliff"
            )
            summary_table["bandwidth_display"] = summary_table["bandwidth_uah"].apply(lambda v: f"±{v:,.0f} UAH (10%)")
            summary_table["cf_display"] = summary_table["counterfactual"].apply(lambda v: f"{v:.1f}" if pd.notnull(v) else "—")
            summary_table["excess_display"] = summary_table["excess_mass"].apply(lambda v: f"{v:+.1f}" if pd.notnull(v) else "—")
            summary_table["b_display"] = summary_table["b"].apply(lambda v: f"{v:+.2f}" if pd.notnull(v) else "—")
            summary_table["p_val_display"] = summary_table["p_value"].apply(lambda v: f"{v:.4f}" if pd.notnull(v) else "—")
            summary_table["conclusion"] = summary_table.apply(
                lambda r: "⚠️ SIGNIFICANT BUNCHING" if r["significant"] else ("✓ PLACEBO PASSED (No Cliff)" if r.get("is_placebo", False) else "NOT SIGNIFICANT"),
                axis=1
            )

            st.dataframe(
                summary_table[[
                    "threshold_display",
                    "type_display",
                    "bandwidth_display",
                    "count_below",
                    "count_above",
                    "cf_display",
                    "excess_display",
                    "b_display",
                    "p_val_display",
                    "conclusion",
                ]].rename(
                    columns={
                        "threshold_display": "Threshold Boundary",
                        "type_display": "Threshold Type",
                        "bandwidth_display": "Bandwidth",
                        "count_below": "Observed Below",
                        "count_above": "Observed Above",
                        "cf_display": "Counterfactual",
                        "excess_display": "Excess Mass",
                        "b_display": "Normalized Excess (b)",
                        "p_val_display": "p-value",
                        "conclusion": "Econometric Conclusion",
                    }
                ),
                use_container_width=True,
                hide_index=True,
            )
        else:
            summary_table["threshold_eur"] = summary_table["threshold_eur"].apply(lambda v: f"EUR {v:,}")
            summary_table["bandwidth_eur"] = summary_table["bandwidth_eur"].apply(lambda v: f"±EUR {v:,}")
            summary_table["ratio"] = summary_table["ratio"].apply(lambda v: f"{v:.2f}x" if pd.notnull(v) else "—")
            summary_table["chi2_stat"] = summary_table["chi2_stat"].apply(lambda v: f"{v:.2f}" if pd.notnull(v) else "—")
            summary_table["p_value"] = summary_table["p_value"].apply(lambda v: f"{v:.4f}" if pd.notnull(v) else "—")
            summary_table["significant"] = summary_table["significant"].apply(lambda s: "STATISTICALLY SIGNIFICANT" if s else "NOT SIGNIFICANT")

            st.dataframe(
                summary_table.rename(
                    columns={
                        "threshold_eur": "Statutory Threshold",
                        "bandwidth_eur": "Bandwidth",
                        "count_below": "Count Below",
                        "count_above": "Count Above",
                        "ratio": "Avoidance Ratio",
                        "chi2_stat": "Chi-Squared",
                        "p_value": "p-value",
                        "significant": "Bunching Conclusion",
                    }
                ),
                use_container_width=True,
                hide_index=True,
            )

        st.markdown(
            """
            <div style="font-size: 0.84rem; color: #64748B; margin-top: 0.75rem;">
                <strong>Econometric Diagnostic Notes:</strong><br>
                • <strong>50k & 200k UAH Statutory Cliffs:</strong> Tested in native currency under Ukrainian Public Procurement Law No. 922-VIII.
                Significant excess mass ($b > 0$, $p < 0.0001$) indicates systemic threshold avoidance and contract splitting.<br>
                • <strong>Polynomial Counterfactual (Chetty / Kleven):</strong> Controls for the natural power-law downward slope of contract sizes.<br>
                • <strong>100k & 350k UAH Placebo Controls:</strong> Evaluated at non-statutory levels where no legal cliff exists. Non-significance confirms 
                that the observed bunching is a genuine behavioral response to regulation, not an empirical artifact.
            </div>
            """,
            unsafe_allow_html=True,
        )
    else:
        st.info("Threshold bunching table not available.")
