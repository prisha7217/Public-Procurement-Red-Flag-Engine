"""
Public Procurement Red-Flag Engine
Enterprise Design System, Styling Tokens, and Badge Components
Theme-adaptive (supports dark and light modes with high contrast)
"""

from __future__ import annotations
import streamlit as st

# Color Palette Tokens (Optimized for both dark & light backgrounds)
RISK_COLORS = {
    "Critical": {
        "bg": "rgba(239, 68, 68, 0.18)",
        "text": "#F87171",
        "border": "#EF4444",
        "pill": "#EF4444",
    },
    "High": {
        "bg": "rgba(245, 158, 11, 0.18)",
        "text": "#FBBF24",
        "border": "#F59E0B",
        "pill": "#F59E0B",
    },
    "Medium": {
        "bg": "rgba(234, 179, 8, 0.18)",
        "text": "#FACC15",
        "border": "#EAB308",
        "pill": "#EAB308",
    },
    "Low": {
        "bg": "rgba(34, 197, 94, 0.18)",
        "text": "#4ADE80",
        "border": "#22C55E",
        "pill": "#22C55E",
    },
}

INDICATOR_LABELS = {
    "score_single_bidder": "Single Bidder Risk",
    "score_non_open": "Non-Open Procedure",
    "score_short_window": "Short Submission Window",
    "score_window_days": "Window Days Anomaly",
    "score_award_overrun": "Award Overrun",
    "score_supplier_hhi": "Supplier Concentration (HHI)",
    "score_repeat_winner": "Repeat Winner Advantage",
    "ind_single_bidder": "Single Bidder Flag",
    "ind_non_open": "Non-Open Flag",
    "ind_short_window": "Short Window Flag",
    "ind_award_overrun": "Award Overrun Flag",
    "ind_supplier_hhi": "Supplier HHI Value",
    "ind_repeat_winner": "Repeat Winner Flag",
}

FEATURE_FRIENDLY_NAMES = {
    "feat_single_bidder": "Single Bidder",
    "feat_non_open": "Non-Open Tender",
    "feat_short_window": "Short Tender Window",
    "feat_award_overrun": "Award Value Overrun",
    "feat_repeat_winner": "Repeat Winner",
    "feat_window_days": "Tender Window Days",
    "feat_supplier_hhi": "Supplier HHI (Market Share)",
    "feat_score_single_bidder": "Single Bidder (Peer-Norm)",
    "feat_score_non_open": "Non-Open (Peer-Norm)",
    "feat_score_short_window": "Short Window (Peer-Norm)",
    "feat_score_window_days": "Window Days (Peer-Norm)",
    "feat_score_award_overrun": "Award Overrun (Peer-Norm)",
    "feat_score_supplier_hhi": "Supplier HHI (Peer-Norm)",
    "feat_score_repeat_winner": "Repeat Winner (Peer-Norm)",
    "feat_buyer_n_tenders": "Buyer Total Tenders",
    "feat_buyer_repeat_frac": "Buyer Repeat Winner Rate",
    "feat_buyer_single_frac": "Buyer Single-Bidder Rate",
    "feat_buyer_noopen_frac": "Buyer Non-Open Rate",
    "feat_log_value": "Log Tender Value (EUR)",
    "feat_peer_group_n": "Peer Group Size",
    "feat_peer_group_level": "Peer Group Granularity",
}


def inject_custom_css():
    """Inject bespoke enterprise CSS with high contrast for both dark and light modes."""
    st.markdown(
        """
        <style>
        @import url('https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600;700&family=JetBrains+Mono:wght@400;500;600&display=swap');

        /* Global typography & canvas */
        html, body, [class*="css"], .stMarkdown, .stText {
            font-family: 'Plus Jakarta Sans', -apple-system, BlinkMacSystemFont, sans-serif;
            -webkit-font-smoothing: antialiased;
        }

        code, pre {
            font-family: 'JetBrains Mono', monospace !important;
            font-size: 0.85rem !important;
        }

        /* Hide default Streamlit chrome header buttons & footer */
        #MainMenu {visibility: hidden;}
        footer {visibility: hidden;}
        header[data-testid="stHeader"] {
            background-color: transparent !important;
        }
        div[data-testid="stToolbar"] {
            visibility: hidden;
        }

        /* Ensure the sidebar toggle button is ALWAYS prominently visible, illuminated and pinned */
        [data-testid="stSidebarCollapsedControl"],
        [data-testid="collapsedControl"] {
            display: flex !important;
            visibility: visible !important;
            opacity: 1 !important;
            position: fixed !important;
            top: 0.65rem !important;
            left: 0.75rem !important;
            z-index: 9999999 !important;
            background: #1E293B !important;
            border: 1.5px solid #3B82F6 !important;
            border-radius: 8px !important;
            padding: 4px 8px !important;
            box-shadow: 0 4px 14px rgba(0, 0, 0, 0.45) !important;
            cursor: pointer !important;
        }

        [data-testid="stSidebarCollapsedControl"] button,
        [data-testid="collapsedControl"] button {
            background: transparent !important;
            color: #60A5FA !important;
            border: none !important;
        }

        [data-testid="stSidebarCollapsedControl"] svg,
        [data-testid="collapsedControl"] svg {
            fill: #60A5FA !important;
            stroke: #60A5FA !important;
            width: 20px !important;
            height: 20px !important;
        }

        [data-testid="stSidebarCollapsedControl"]:hover,
        [data-testid="collapsedControl"]:hover {
            background: #2563EB !important;
            border-color: #60A5FA !important;
        }

        [data-testid="stSidebarCollapsedControl"]:hover svg,
        [data-testid="collapsedControl"]:hover svg {
            fill: #FFFFFF !important;
            stroke: #FFFFFF !important;
        }

        /* Top navigation link bar styling */
        div[data-testid="stPageLink-NavLink"] {
            background: var(--secondary-background-color, rgba(255, 255, 255, 0.05)) !important;
            border: 1px solid rgba(148, 163, 184, 0.25) !important;
            border-radius: 8px !important;
            padding: 0.45rem 0.85rem !important;
            transition: all 0.15s ease-in-out !important;
            font-size: 0.82rem !important;
            font-weight: 600 !important;
            text-align: center !important;
            justify-content: center !important;
        }
        div[data-testid="stPageLink-NavLink"]:hover {
            border-color: #3B82F6 !important;
            background: rgba(59, 130, 246, 0.12) !important;
            color: #60A5FA !important;
        }
        div[data-testid="stPageLink-NavLink"][aria-current="page"] {
            border-color: #3B82F6 !important;
            background: #2563EB !important;
            color: #FFFFFF !important;
        }

        /* Main layout styling */
        .block-container {
            padding-top: 1.8rem !important;
            padding-bottom: 3.5rem !important;
            max-width: 1380px !important;
        }

        /* Header typography - Theme adaptive high-contrast */
        h1 {
            font-weight: 700 !important;
            letter-spacing: -0.03em !important;
            color: var(--text-color, #F8FAFC) !important;
            font-size: 2.15rem !important;
            margin-bottom: 0.35rem !important;
        }

        h2, h3, h4, h5, h6 {
            font-weight: 600 !important;
            letter-spacing: -0.02em !important;
            color: var(--text-color, #F1F5F9) !important;
        }

        /* Enterprise Metric Cards - Theme adaptive */
        .metric-card {
            background: var(--secondary-background-color, rgba(255, 255, 255, 0.04));
            border: 1px solid rgba(148, 163, 184, 0.22);
            border-radius: 10px;
            padding: 1.15rem 1.3rem;
            box-shadow: 0 1px 3px 0 rgba(0, 0, 0, 0.2);
            transition: all 0.15s ease-in-out;
            height: 100%;
        }

        .metric-card:hover {
            border-color: rgba(148, 163, 184, 0.45);
        }

        .metric-label {
            font-size: 0.72rem;
            text-transform: uppercase;
            letter-spacing: 0.08em;
            color: #94A3B8;
            font-weight: 600;
            margin-bottom: 0.4rem;
        }

        .metric-value {
            font-size: 1.95rem;
            font-weight: 700;
            color: var(--text-color, #FFFFFF);
            letter-spacing: -0.02em;
            line-height: 1.15;
        }

        .metric-sub {
            font-size: 0.78rem;
            color: #94A3B8;
            margin-top: 0.4rem;
            font-weight: 500;
        }

        /* Section Eyebrow Overlines - Bright clear blue */
        .section-eyebrow {
            font-size: 0.75rem;
            text-transform: uppercase;
            letter-spacing: 0.1em;
            font-weight: 700;
            color: #60A5FA;
            margin-bottom: 0.25rem;
        }

        /* Responsible Use Banner */
        .disclaimer-banner {
            background-color: rgba(59, 130, 246, 0.12);
            border-left: 3px solid #3B82F6;
            border-radius: 0 6px 6px 0;
            padding: 0.9rem 1.2rem;
            margin-top: 0.75rem;
            margin-bottom: 1.5rem;
            color: var(--text-color, #E2E8F0);
            font-size: 0.88rem;
            line-height: 1.55;
        }

        .disclaimer-banner strong {
            color: var(--text-color, #FFFFFF);
            font-weight: 600;
        }

        /* Micro status pills */
        .status-pill {
            display: inline-block;
            padding: 2px 8px;
            border-radius: 4px;
            font-size: 0.72rem;
            font-weight: 600;
            letter-spacing: 0.04em;
            text-transform: uppercase;
        }

        /* Dataframe styling */
        div[data-testid="stDataFrame"] {
            border: 1px solid rgba(148, 163, 184, 0.25);
            border-radius: 8px;
            overflow: hidden;
        }

        /* Sidebar Styling */
        section[data-testid="stSidebar"] {
            background-color: #0F172A !important;
            border-right: 1px solid #1E293B !important;
        }

        section[data-testid="stSidebar"] .stMarkdown,
        section[data-testid="stSidebar"] p,
        section[data-testid="stSidebar"] span,
        section[data-testid="stSidebar"] label {
            color: #94A3B8 !important;
        }

        section[data-testid="stSidebar"] h1,
        section[data-testid="stSidebar"] h2,
        section[data-testid="stSidebar"] h3,
        section[data-testid="stSidebar"] h4,
        section[data-testid="stSidebar"] strong {
            color: #F8FAFC !important;
        }

        section[data-testid="stSidebar"] hr {
            border-color: #1E293B !important;
        }

        /* Tabs styling */
        button[data-baseweb="tab"] {
            font-size: 0.88rem !important;
            font-weight: 500 !important;
            color: #94A3B8 !important;
            padding: 0.6rem 1rem !important;
        }

        button[data-baseweb="tab"][aria-selected="true"] {
            color: var(--text-color, #FFFFFF) !important;
            font-weight: 600 !important;
            border-bottom-color: #3B82F6 !important;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def render_disclaimer_banner():
    """Render mandatory responsible use notice without emojis."""
    st.markdown(
        """
        <div class="disclaimer-banner">
            <strong>NOTICE: Responsible Use Protocol</strong> &mdash;
            Risk percentiles and anomaly scores are probabilistic triage indicators for human auditor review.
            <strong>A high score is not an accusation of fraud, corruption, or illegality.</strong>
            Emergency procurement, highly specialized technical requirements, and data collection nuances regularly generate elevated scores.
        </div>
        """,
        unsafe_allow_html=True,
    )


def get_risk_badge_html(tier: str) -> str:
    """Generate HTML snippet for a risk tier pill."""
    cfg = RISK_COLORS.get(tier, {"bg": "rgba(148, 163, 184, 0.2)", "text": "#E2E8F0", "border": "#94A3B8"})
    return (
        f'<span style="background-color: {cfg["bg"]}; color: {cfg["text"]}; '
        f'border: 1px solid {cfg["border"]}; padding: 2px 7px; border-radius: 4px; '
        f'font-weight: 600; font-size: 0.72rem; letter-spacing: 0.04em; text-transform: uppercase;">'
        f'{tier}</span>'
    )


def render_metric_card(label: str, value: str, subtext: str = ""):
    """Render a styled metric box."""
    st.markdown(
        f"""
        <div class="metric-card">
            <div class="metric-label">{label}</div>
            <div class="metric-value">{value}</div>
            {f'<div class="metric-sub">{subtext}</div>' if subtext else ''}
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_top_navigation(active_page: str = "Overview"):
    """
    Renders an enterprise horizontal navigation bar at the top of each page.
    This guarantees tabs can be switched seamlessly even when the sidebar is collapsed.
    """
    pages = [
        ("Executive Overview", "Home.py"),
        ("Contract Explorer", "pages/1_Contract_Explorer.py"),
        ("Buyer Risk", "pages/2_Buyer_Risk.py"),
        ("Indicators & Integrity", "pages/3_Indicators_&_Integrity.py"),
        ("Methodology & Validation", "pages/4_Methodology_&_Validation.py"),
    ]
    cols = st.columns(len(pages))
    for col, (label, path) in zip(cols, pages):
        with col:
            st.page_link(path, label=label, use_container_width=True)
    st.markdown("<div style='margin-bottom: 1.25rem;'></div>", unsafe_allow_html=True)
