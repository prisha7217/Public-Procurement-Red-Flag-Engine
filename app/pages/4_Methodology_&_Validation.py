"""
Public Procurement Red-Flag Engine
Page 4: Methodology, Validation & Responsible Use Model Card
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
    from app.data_loader import (
        load_validation_report,
        load_threshold_bunching,
    )
    from app.components.risk_badge import (
        inject_custom_css,
        render_disclaimer_banner,
        render_top_navigation,
    )
except ModuleNotFoundError:
    from data_loader import (
        load_validation_report,
        load_threshold_bunching,
    )
    from components.risk_badge import (
        inject_custom_css,
        render_disclaimer_banner,
        render_top_navigation,
    )

st.set_page_config(
    page_title="Methodology & Model Card · Red-Flag Engine",
    layout="wide",
    initial_sidebar_state="expanded",
)

inject_custom_css()

st.markdown('<div class="section-eyebrow">ETHICAL FRAMEWORK & EMPIRICAL VALIDATION</div>', unsafe_allow_html=True)
st.title("Methodology, Validation & Responsible Use")
st.markdown("Formal documentation of statistical architecture, empirical validation tests, and ethical guardrails.")

render_top_navigation("Methodology")

render_disclaimer_banner()

tab_card, tab_valid, tab_peers, tab_innocent = st.tabs([
    "Model Card & Governance",
    "Empirical Validation Suite",
    "Peer Group Architecture",
    "Catalog of Innocent Explanations",
])

# Tab 1: Model Card
with tab_card:
    st.markdown("#### System Specification: Red-Flag Engine (v0.1.0)")
    
    spec_data = [
        {"Parameter": "System Architecture", "Description": "Peer-normalized composite index + Unsupervised ensemble (IF + LOF) + TreeExplainer SHAP"},
        {"Parameter": "Primary Output", "Description": "Contract-level risk percentile (0–100%) and 4-tier triage priority (Critical, High, Medium, Low)"},
        {"Parameter": "Input Standard", "Description": "Open Contracting Data Standard (OCDS) 1.1 JSON release packages"},
        {"Parameter": "Author & Governance", "Description": "Prisha Gupta · MSc Data Science Portfolio"},
    ]
    st.dataframe(pd.DataFrame(spec_data), use_container_width=True, hide_index=True)

    st.markdown("<br>", unsafe_allow_html=True)
    c_scope_left, c_scope_right = st.columns(2)
    
    with c_scope_left:
        st.markdown(
            """
            <div style="background: var(--secondary-background-color, rgba(255, 255, 255, 0.05)); border: 1px solid rgba(34, 197, 94, 0.3); border-radius: 8px; padding: 1.25rem;">
                <div style="font-size: 0.75rem; text-transform: uppercase; letter-spacing: 0.08em; font-weight: 700; color: #4ADE80; margin-bottom: 0.5rem;">PERMITTED INTENDED USE</div>
                <ul style="font-size: 0.88rem; color: var(--text-color, #E2E8F0); line-height: 1.6; padding-left: 1.2rem; margin-bottom: 0;">
                    <li><strong>Human Audit Triage:</strong> Guiding journalists, supreme audit institutions, and researchers to contracts warranting manual dossier examination.</li>
                    <li><strong>Market Health Diagnostics:</strong> Quantifying systemic buyer concentration or lack of competitive participation across economic sectors.</li>
                    <li><strong>Transparent Policy Evaluation:</strong> Open-source benchmarking of procurement efficiency and emergency regime impacts.</li>
                </ul>
            </div>
            """,
            unsafe_allow_html=True,
        )
    
    with c_scope_right:
        st.markdown(
            """
            <div style="background: var(--secondary-background-color, rgba(255, 255, 255, 0.05)); border: 1px solid rgba(239, 68, 68, 0.3); border-radius: 8px; padding: 1.25rem;">
                <div style="font-size: 0.75rem; text-transform: uppercase; letter-spacing: 0.08em; font-weight: 700; color: #F87171; margin-bottom: 0.5rem;">STRICTLY PROHIBITED USE</div>
                <ul style="font-size: 0.88rem; color: var(--text-color, #E2E8F0); line-height: 1.6; padding-left: 1.2rem; margin-bottom: 0;">
                    <li><strong>Automated Administrative Sanctions:</strong> Banning or penalizing vendors or procuring entities based on algorithmically generated percentiles.</li>
                    <li><strong>Definitive Accusations:</strong> Treating an anomaly score or red flag as legal proof of criminality or fraud.</li>
                    <li><strong>Unverified Public Allegations:</strong> Naming individual suppliers without comprehensive corroborating manual investigatory evidence.</li>
                </ul>
            </div>
            """,
            unsafe_allow_html=True,
        )

    st.markdown("<br>", unsafe_allow_html=True)
    st.markdown("#### Methodological Limitations")
    st.markdown(
        """
        1. **Absence of Supervised Ground-Truth Labels:** Corruption is unobservable at scale. The engine identifies statistical non-conformity, not certified guilt.
        2. **Coverage & Data Quality Constraints:** The pipeline audits data published by authorities. Incomplete reporting or clerical errors may produce false flags.
        3. **Entity Resolution Uncertainty:** Company record deduplication uses string similarity heuristics. Residual resolution errors can affect buyer HHI metrics.
        4. **Structural Sector Monopolies:** In highly specialized technical domains, single-source procurement reflects structural market realities, not misconduct.
        """
    )

# Tab 2: Validation Suite
with tab_valid:
    st.markdown("#### Empirical Validation Results")
    st.caption("Quantitative stress tests evaluating ranking stability, convergent validity, and weight sensitivity.")

    val_df = load_validation_report()
    if not val_df.empty:
        val_display = val_df.copy()
        val_display["statistic"] = val_display["statistic"].apply(lambda v: f"{v:.4f}" if pd.notnull(v) else "—")
        val_display["p_value"] = val_display["p_value"].apply(lambda v: f"{v:.2e}" if (pd.notnull(v) and v < 0.001) else (f"{v:.4f}" if pd.notnull(v) else "—"))
        
        st.dataframe(
            val_display.rename(
                columns={
                    "test_name": "Validation Test Name",
                    "statistic": "Test Statistic",
                    "p_value": "p-value",
                    "interpretation": "Statistical Finding",
                }
            ),
            use_container_width=True,
            hide_index=True,
        )
    else:
        st.info("Validation report table not available.")

    st.markdown("<br>", unsafe_allow_html=True)
    st.markdown("#### Validation Methodology Deep Dive")
    st.markdown(
        """
        - **Weight Perturbation Stability (Monte Carlo):** Fazekas composite indicator weights were perturbed randomly across 100 simulations (Dirichlet draws with +/-25% noise). Spearman rank correlation between baseline and perturbed scores achieved a mean of **rho = 0.9153** (minimum 0.5075), confirming ranking stability against subjective weighting choices.
        - **Composite vs. Anomaly Concordance:** Compares rule-based expert indicators against pure unsupervised geometric outliers (Isolation Forest + LOF ensemble). An overall divergence (rho = -0.1975) demonstrates that the unsupervised ensemble captures non-linear multidimensional anomalies invisible to linear indicator scoring.
        """
    )

# Tab 3: Peer Groups
with tab_peers:
    st.markdown("#### Peer Normalization Architecture")
    st.markdown(
        """
        Raw indicator values cannot be compared directly across heterogeneous procurement categories. 
        A 5-day window may be standard for commodity fuels but anomalous for civil infrastructure.
        Every indicator is converted into an empirical cumulative distribution function (CDF) percentile 
        **strictly within its assigned peer group**.
        """
    )

    data_dir = Path(__file__).resolve().parent.parent.parent / "data" / "gold"
    peer_file = data_dir / "peer_group_sizes.parquet"
    if peer_file.exists():
        pg_df = pd.read_parquet(peer_file)
        
        c_p1, c_p2 = st.columns([1, 1.4])
        with c_p1:
            st.markdown(
                f"""
                <div class="metric-card" style="margin-bottom: 1rem;">
                    <div class="metric-label">Total Peer Groups</div>
                    <div class="metric-value">{len(pg_df):,}</div>
                    <div class="metric-sub">Median group size: {pg_df['n'].median():.0f} contracts</div>
                </div>
                """,
                unsafe_allow_html=True,
            )
            
            st.markdown(
                """
                **Hierarchical Fallback Strategy:**
                - **Level 0 (Exact):** CPV 2-digit + Value Band + Procedure + Year
                - **Level 1 (Sector):** CPV 1-digit + Value Band + Procedure
                - **Level 2 (Macro):** Procedure + Value Band
                """
            )
            
        with c_p2:
            fig_hist = px.histogram(
                pg_df,
                x="n",
                nbins=25,
                labels={"n": "Peer Group Size (n)", "count": "Group Count"},
                title="Distribution of Peer Group Sample Sizes",
                color_discrete_sequence=["#2563EB"],
            )
            fig_hist.update_layout(
                font=dict(family="Plus Jakarta Sans, sans-serif"),
                height=320,
                margin=dict(l=20, r=20, t=30, b=20),
                paper_bgcolor="rgba(0,0,0,0)",
                plot_bgcolor="rgba(0,0,0,0)",
                xaxis=dict(gridcolor="#F1F5F9"),
                yaxis=dict(gridcolor="#F1F5F9"),
            )
            st.plotly_chart(fig_hist, use_container_width=True)

# Tab 4: Innocent Explanations
with tab_innocent:
    st.markdown("#### Catalog of Innocent Explanations")
    st.markdown(
        """
        Defensible data science requires evaluating alternative hypotheses. 
        Before initiating an investigation on an elevated score, auditors should cross-reference legitimate operational causes:
        """
    )

    innocent_records = [
        {
            "Indicator": "Single Bidder",
            "Corruption Hypothesis": "Tailored tender specifications designed to artificially exclude competitors.",
            "Plausible Innocent Explanation": "Highly specialized proprietary IP, remote geographic delivery, or small contract values where vendor travel costs exceed margin.",
        },
        {
            "Indicator": "Non-Open Procedure",
            "Corruption Hypothesis": "Direct award to favored political vendor without competitive scrutiny.",
            "Plausible Innocent Explanation": "State of emergency, wartime critical infrastructure repair, disaster recovery, or regulated municipal utility concessions.",
        },
        {
            "Indicator": "Short Tender Window",
            "Corruption Hypothesis": "Pre-alerted favored bidder with draft specifications while rivals lack time to prepare.",
            "Plausible Innocent Explanation": "Standardized commodity reorders where specifications require no customization, or legally expedited emergency procedures.",
        },
        {
            "Indicator": "Award Value Overrun",
            "Corruption Hypothesis": "Intentional low-balling during bidding followed by post-award contract amendments.",
            "Plausible Innocent Explanation": "Inflationary commodity price escalation (steel, fuel), foreign exchange devaluations, or unforeseen subterranean soil conditions.",
        },
        {
            "Indicator": "Supplier Concentration (HHI)",
            "Corruption Hypothesis": "Market cartelization or regulatory capture of the procuring authority by one vendor.",
            "Plausible Innocent Explanation": "Natural monopolies (district heating, railway infrastructure) or isolated rural municipalities with only one local operational supplier.",
        },
        {
            "Indicator": "Repeat Winner Advantage",
            "Corruption Hypothesis": "Entrenched institutional favoritism and systematic contract steering.",
            "Plausible Innocent Explanation": "Proven high vendor reliability, established local distribution networks, and economies of scale that lower unit costs.",
        },
    ]

    st.dataframe(pd.DataFrame(innocent_records), use_container_width=True, hide_index=True)
