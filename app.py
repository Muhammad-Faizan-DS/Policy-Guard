"""Streamlit Web UI for the Enterprise Compliance Auditor.

Features:
- High-end, premium Enterprise AI Dashboard layout
- Clean dark-blue/slate theme with white main area and slate-900 text
- Sleek top header bar with live Ollama connection status
- Split vertical layout (Intake Portal on Left, Control Center & Reports on Right)
- Live terminal-like status updates with sequential execution tracking
- Risk score badges (Low/Medium/High) and confidence metrics
- Custom markdown report rendering container
"""

import logging
import streamlit as st
import uuid
from langchain_core.messages import HumanMessage, AIMessage

from config import (
    SUPPORTED_FRAMEWORKS,
    OLLAMA_MODEL,
    OLLAMA_BASE_URL,
    LLM_PROVIDER,
    HITL_DISPLAY_MSG,
    HITL_FLAG,
)
from llm_factory import active_model_name
from agent import (
    run_agent_with_events,
    detect_hitl_flags,
    clean_hitl_markers,
    LLMUnavailableError,
)
from tools import _kg_store, add_to_knowledge_graph

# New integrations for Advanced Dashboard features
from reports.pdf_generator import generate_audit_pdf
from rag.cache import get_cache
from rag.document_ingestor import get_ingestor
from observability.metrics import get_metrics


def parse_markdown_to_audit_data(markdown_text: str, framework: str = "General") -> dict:
    """Robust parser to transform compliance agent markdown response to structured PDF-compatible dict."""
    import re
    from datetime import datetime
    
    # Clean up markdown text from any HITL flags
    clean_text = markdown_text.replace("[HITL_FLAG]", "").strip()

    data = {
        "title": f"{framework} Compliance Audit Report",
        "framework": framework,
        "date": datetime.now().strftime("%Y-%m-%d"),
        "executive_summary": "No executive summary provided.",
        "findings": [],
        "overall_risk": "Medium",
        "confidence_score": 0.90,
    }
    
    # Try parsing title from Markdown h1
    h1_match = re.search(r"^#\s+(.+)$", clean_text, re.MULTILINE)
    if h1_match:
        data["title"] = h1_match.group(1).strip()
        
    # Extract Confidence Score if present
    conf_match = re.search(r"confidence\s*score:\s*(\d+(?:\.\d+)?)", clean_text, re.IGNORECASE)
    if conf_match:
        try:
            data["confidence_score"] = float(conf_match.group(1))
        except ValueError:
            pass
            
    # Normalize overall risk level from text
    if "🔴" in clean_text or "critical" in clean_text.lower():
        data["overall_risk"] = "Critical"
    elif "🟠" in clean_text or "high risk" in clean_text.lower():
        data["overall_risk"] = "High"
    elif "🟡" in clean_text or "medium risk" in clean_text.lower():
        data["overall_risk"] = "Medium"
    else:
        data["overall_risk"] = "Low"
        
    # Split text into sections using Markdown headings
    sections = re.split(r"^##\s+", clean_text, flags=re.MULTILINE)
    
    for section in sections:
        lines = section.strip().split("\n")
        if not lines:
            continue
        heading = lines[0].strip().lower()
        content = "\n".join(lines[1:]).strip()
        
        if "summary" in heading or "executive" in heading:
            data["executive_summary"] = content
        elif "finding" in heading or "gap" in heading:
            # Try to parse list items as findings
            findings = []
            # Look for bullet points or numbered lists
            items = re.split(r"^(?:-|\*|\d+\.)\s+", content, flags=re.MULTILINE)
            for item in items:
                item = item.strip()
                if not item:
                    continue
                # Split item into title (first line) and description
                item_lines = item.split("\n")
                item_title = item_lines[0].strip()
                # Remove emojis and markdown formatting from title
                item_title = re.sub(r"[^\w\s\-\(\)\/\.\,]", "", item_title).strip()
                item_desc = "\n".join(item_lines[1:]).strip()
                
                # Determine risk level for this finding
                item_risk = "Medium"
                if "critical" in item.lower() or "🔴" in item:
                    item_risk = "Critical"
                elif "high" in item.lower() or "orange" in item.lower() or "🟠" in item:
                    item_risk = "High"
                elif "low" in item.lower() or "green" in item.lower() or "🟢" in item:
                    item_risk = "Low"
                    
                findings.append({
                    "title": item_title if len(item_title) < 60 else item_title[:57] + "...",
                    "description": item_desc if item_desc else item_title,
                    "risk_level": item_risk,
                    "recommendation": "Implement appropriate regulatory controls and security updates.",
                })
            if findings:
                data["findings"] = findings
        
    # Fallback if no findings parsed
    if not data["findings"]:
        data["findings"] = [
            {
                "title": "General Assessment Findings",
                "description": "Please review the full report details provided in the markdown section.",
                "risk_level": data["overall_risk"],
                "recommendation": "Remediate any identified gaps or non-compliant controls.",
            }
        ]
        
    return data


# 1. Page Config
st.set_page_config(
    page_title="Enterprise Compliance Auditor Dashboard",
    page_icon="🛡️",
    layout="wide",
    initial_sidebar_state="expanded",
)


# 2. Custom CSS Theme (Slate & Clean Light theme with Dark Sidebar)
st.markdown("""
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700;800&family=Roboto+Mono:wght@400;500&display=swap" rel="stylesheet">
<style>
    /* Shared palette — every surface below pairs a background with a text
       colour from this list so no combination can end up same-on-same. */
    :root {
        --app-bg: #F8FAFC;
        --surface: #FFFFFF;
        --surface-alt: #F1F5F9;
        --text: #0F172A;
        --text-muted: #64748B;
        --border: #E2E8F0;

        /* Presentation-only tokens. Nothing below reads application state —
           these exist so every card, control and badge shares one elevation,
           radius and motion scale instead of ad-hoc values. */
        --brand: #2563EB;
        --brand-strong: #1D4ED8;
        --brand-soft: #EFF6FF;
        --border-strong: #CBD5E1;
        --ring: rgba(37, 99, 235, 0.35);

        --radius-sm: 8px;
        --radius-md: 10px;
        --radius-lg: 14px;

        /* Layered shadows: a hairline contact edge plus a soft ambient cast
           reads as depth, where a single flat 1px blur reads as flat. */
        --shadow-xs: 0 1px 2px rgba(15, 23, 42, 0.04);
        --shadow-sm: 0 1px 2px rgba(15, 23, 42, 0.04), 0 1px 3px rgba(15, 23, 42, 0.06);
        --shadow-md: 0 1px 2px rgba(15, 23, 42, 0.04), 0 4px 12px rgba(15, 23, 42, 0.07);
        --shadow-lg: 0 1px 2px rgba(15, 23, 42, 0.04), 0 12px 28px rgba(15, 23, 42, 0.10);

        --ease: cubic-bezier(0.16, 1, 0.3, 1);
    }

    /* Global Styles */
    html, body, [class*="css"], .stApp {
        font-family: 'Inter', sans-serif !important;
        background-color: var(--app-bg) !important;
        color: var(--text) !important;
        -webkit-font-smoothing: antialiased;
        -moz-osx-font-smoothing: grayscale;
        font-feature-settings: 'cv02', 'cv03', 'cv04', 'ss01';
    }

    /* Main Container border & styling */
    .stApp {
        background-color: var(--app-bg) !important;
    }

    /* A faint grid keeps a large empty dashboard from reading as a blank page,
       without competing with any content drawn on top of it. */
    section[data-testid="stMain"] {
        background-image:
            linear-gradient(to right, rgba(15, 23, 42, 0.025) 1px, transparent 1px),
            linear-gradient(to bottom, rgba(15, 23, 42, 0.025) 1px, transparent 1px);
        background-size: 32px 32px;
    }

    /* Typography rhythm: tighter tracking as headings get larger. */
    section[data-testid="stMain"] [data-testid="stMarkdownContainer"] h1 { letter-spacing: -0.025em; }
    section[data-testid="stMain"] [data-testid="stMarkdownContainer"] h2 { letter-spacing: -0.02em; }
    section[data-testid="stMain"] [data-testid="stMarkdownContainer"] h3 {
        letter-spacing: -0.015em;
        font-weight: 700;
    }
    section[data-testid="stMain"] [data-testid="stMarkdownContainer"] p,
    section[data-testid="stMain"] [data-testid="stMarkdownContainer"] li {
        line-height: 1.65;
    }

    /* Scrollbars, so long reports do not fall back to the OS default chrome. */
    section[data-testid="stMain"] *::-webkit-scrollbar { width: 10px; height: 10px; }
    section[data-testid="stMain"] *::-webkit-scrollbar-track { background: transparent; }
    section[data-testid="stMain"] *::-webkit-scrollbar-thumb {
        background: var(--border-strong);
        border-radius: 999px;
        border: 2px solid var(--app-bg);
    }
    section[data-testid="stMain"] *::-webkit-scrollbar-thumb:hover { background: var(--text-muted); }

    /* ── Text colour pinning ──────────────────────────────────────────────
       Streamlit paints its theme text colour DIRECTLY onto these inner
       elements. A colour on an ancestor (.stApp) cannot override that, even
       with !important, because !important only arbitrates between rules
       targeting the SAME element — inheritance always loses to a direct set.
       So if the viewer is in dark mode, the report body keeps near-white text
       and lands on our light background = invisible. Pin the colour on the
       elements Streamlit actually renders.

       Only text-bearing tags are listed (never div/span), so the custom
       badges below keep their own colours. */
    section[data-testid="stMain"] [data-testid="stMarkdownContainer"] :is(
        p, li, h1, h2, h3, h4, h5, h6, strong, em, td, th, blockquote, label
    ) {
        color: var(--text) !important;
    }

    /* Draft-response / editable report boxes. Both bg AND text are set, and
       -webkit-text-fill-color is pinned too: WebKit prefers it over `color`,
       and a stale dark-theme value there is a classic "text only appears when
       selected" cause. */
    .stTextArea textarea,
    .stTextInput input {
        background-color: var(--surface) !important;
        color: var(--text) !important;
        -webkit-text-fill-color: var(--text) !important;
        border: 1px solid var(--border) !important;
        border-radius: var(--radius-sm) !important;
        box-shadow: var(--shadow-xs);
        transition: border-color 0.15s var(--ease), box-shadow 0.15s var(--ease);
    }
    .stTextArea textarea:hover,
    .stTextInput input:hover {
        border-color: var(--border-strong) !important;
    }
    /* Focus ring — the control the user is typing into should be unambiguous. */
    .stTextArea textarea:focus,
    .stTextInput input:focus {
        border-color: var(--brand) !important;
        box-shadow: 0 0 0 3px var(--ring) !important;
        outline: none !important;
    }
    /* Streamlit wraps the textarea in its own bordered shell; without this the
       focus ring sits inside a second, competing border. */
    .stTextArea [data-baseweb="textarea"],
    .stTextInput [data-baseweb="input"] {
        border: none !important;
        box-shadow: none !important;
        background: transparent !important;
    }
    .stTextArea textarea::placeholder,
    .stTextInput input::placeholder {
        color: var(--text-muted) !important;
        -webkit-text-fill-color: var(--text-muted) !important;
    }

    /* Monospace/preformatted blocks (the ASCII "COMPLIANCE CHECK ASSESSMENT"
       box arrives as tool output). Explicit bg + text, and preserved
       whitespace so the box-drawing borders stay aligned. */
    section[data-testid="stMain"] pre,
    section[data-testid="stMain"] code,
    section[data-testid="stMain"] [data-testid="stText"],
    section[data-testid="stMain"] [data-testid="stCode"],
    section[data-testid="stMain"] [data-testid="stCode"] * {
        background-color: var(--surface-alt) !important;
        color: var(--text) !important;
        font-family: 'Roboto Mono', ui-monospace, monospace !important;
    }
    section[data-testid="stMain"] [data-testid="stText"],
    section[data-testid="stMain"] pre {
        white-space: pre-wrap !important;
        border: 1px solid var(--border) !important;
        border-radius: 6px;
        padding: 12px 14px;
    }

    /* Metrics (Confidence Score / Self-Correction Loops) — presented as KPI
       tiles so the summary row reads as instrumentation, not loose text. */
    section[data-testid="stMain"] [data-testid="stMetric"] {
        background: var(--surface);
        border: 1px solid var(--border);
        border-radius: var(--radius-md);
        padding: 14px 16px;
        box-shadow: var(--shadow-sm);
        transition: box-shadow 0.2s var(--ease), border-color 0.2s var(--ease);
    }
    section[data-testid="stMain"] [data-testid="stMetric"]:hover {
        box-shadow: var(--shadow-md);
        border-color: var(--border-strong);
    }
    section[data-testid="stMain"] [data-testid="stMetricValue"] {
        color: var(--text) !important;
        font-weight: 700;
        letter-spacing: -0.02em;
        font-variant-numeric: tabular-nums;
    }
    section[data-testid="stMain"] [data-testid="stMetricLabel"] {
        color: var(--text-muted) !important;
        text-transform: uppercase;
        letter-spacing: 0.06em;
        font-size: 0.7rem !important;
        font-weight: 600;
    }

    /* Sidebar Background (Dark Charcoal) */
    section[data-testid="stSidebar"] {
        background-color: #1E293B !important;
        /* A dark panel against a light canvas needs a dark seam, not a light
           one, or the edge reads as a gap. */
        border-right: 1px solid #0F172A !important;
        box-shadow: 1px 0 0 rgba(255, 255, 255, 0.04) inset;
    }
    section[data-testid="stSidebar"] [data-testid="stMarkdownContainer"] {
        color: #F8FAFC !important;
    }
    /* Section headings in the sidebar: small, tracked-out, muted — a label
       rail rather than a stack of competing titles. */
    section[data-testid="stSidebar"] [data-testid="stMarkdownContainer"] h2,
    section[data-testid="stSidebar"] [data-testid="stMarkdownContainer"] h3 {
        font-size: 0.78rem !important;
        text-transform: uppercase;
        letter-spacing: 0.08em;
        font-weight: 700;
        color: #94A3B8 !important;
    }
    section[data-testid="stSidebar"] hr {
        border-color: rgba(255, 255, 255, 0.08) !important;
    }
    section[data-testid="stSidebar"] button {
        background-color: #334155 !important;
        color: #F8FAFC !important;
        border: 1px solid #475569 !important;
        border-radius: var(--radius-sm) !important;
        transition: background-color 0.15s var(--ease), border-color 0.15s var(--ease);
    }
    section[data-testid="stSidebar"] button:hover {
        background-color: #475569 !important;
        border-color: #64748B !important;
    }
    /* The scenario dropdown keeps its light surface — its text colour is set
       by Streamlit, so darkening the background here would reproduce the
       dark-on-dark invisible-text bug. Radius only. */
    section[data-testid="stSidebar"] [data-baseweb="select"] > div {
        border-radius: var(--radius-sm) !important;
    }
    /* The sidebar collapse chevron. Streamlit paints this icon directly with
       the light-theme body colour at 60% alpha, which inheritance from the
       button above cannot override — it lands at 1.7:1 on the dark sidebar
       and is effectively invisible. Pin it to the sidebar's text colour. */
    section[data-testid="stSidebar"] [data-testid="stSidebarCollapseButton"],
    section[data-testid="stSidebar"] [data-testid="stSidebarCollapseButton"] span,
    section[data-testid="stSidebar"] button[data-testid="stBaseButton-headerNoPadding"] span {
        color: #F8FAFC !important;
    }

    /* Sleek Top Header Bar */
    .header-bar {
        display: flex;
        justify-content: space-between;
        align-items: center;
        background: var(--surface);
        color: var(--text);
        border: 1px solid var(--border);
        border-radius: var(--radius-lg);
        padding: 18px 24px;
        margin-bottom: 24px;
        box-shadow: var(--shadow-md);
        /* Brand rail down the leading edge — one accent, stated once. */
        border-left: 3px solid var(--brand);
        position: relative;
        overflow: hidden;
    }
    /* Barely-there wash so the bar separates from the canvas without a fill. */
    .header-bar::after {
        content: "";
        position: absolute;
        inset: 0;
        background: linear-gradient(115deg, rgba(37, 99, 235, 0.05), transparent 45%);
        pointer-events: none;
    }
    .header-title-section,
    .status-badge { position: relative; z-index: 1; }
    /* Specificity here must beat the text-pinning rule above, otherwise the
       muted subtitle would be forced to full-contrast --text. */
    section[data-testid="stMain"] .header-title-section h1 {
        font-size: 1.5rem !important;
        font-weight: 800;
        color: var(--text) !important;
        margin: 0 !important;
        letter-spacing: -0.02em;
    }
    section[data-testid="stMain"] .header-title-section p {
        font-size: 0.85rem;
        color: var(--text-muted) !important;
        margin: 0 !important;
    }
    .status-badge {
        display: inline-flex;
        align-items: center;
        gap: 8px;
        background: #F0FDF4;
        border: 1px solid #BBF7D0;
        color: #15803D;
        padding: 7px 14px;
        border-radius: 999px;
        font-size: 0.78rem;
        font-weight: 600;
        letter-spacing: 0.01em;
        box-shadow: var(--shadow-xs);
    }
    .status-dot {
        width: 8px;
        height: 8px;
        background: #22C55E;
        border-radius: 50%;
        box-shadow: 0 0 0 3px rgba(34, 197, 94, 0.18);
        /* A live-service light should read as live. Halted for users who ask
           the OS to reduce motion. */
        animation: statusPulse 2.4s var(--ease) infinite;
    }
    @keyframes statusPulse {
        0%, 100% { box-shadow: 0 0 0 3px rgba(34, 197, 94, 0.18); }
        50%      { box-shadow: 0 0 0 6px rgba(34, 197, 94, 0.04); }
    }
    @media (prefers-reduced-motion: reduce) {
        .status-dot { animation: none; }
    }

    /* Left Input Area styling */
    .input-card {
        background: var(--surface);
        color: var(--text);
        border: 1px solid var(--border);
        border-radius: var(--radius-lg);
        padding: 20px;
        box-shadow: var(--shadow-sm);
        margin-bottom: 16px;
    }
    .input-card h3 {
        font-size: 1.1rem;
        font-weight: 700;
        color: var(--text);
        margin-top: 0;
        margin-bottom: 12px;
        letter-spacing: -0.015em;
    }

    /* Right Main View styling (Control Center) */
    .control-center-card {
        background: var(--surface);
        color: var(--text);
        border: 1px solid var(--border);
        border-radius: var(--radius-lg);
        padding: 24px;
        box-shadow: var(--shadow-sm);
        min-height: 500px;
    }

    /* Risk Score Badges */
    .risk-badge {
        display: inline-flex;
        align-items: center;
        justify-content: center;
        padding: 10px 16px;
        border-radius: var(--radius-sm);
        font-weight: 700;
        font-size: 0.95rem;
        letter-spacing: 0.01em;
        text-align: center;
        width: 100%;
        box-shadow: var(--shadow-xs);
    }
    .risk-low {
        background: #F0FDF4 !important;
        border: 1px solid #BBF7D0 !important;
        color: #166534 !important;
    }
    .risk-medium {
        background: #FFF7ED !important;
        border: 1px solid #FFEDD5 !important;
        color: #9A3412 !important;
    }
    .risk-high {
        background: #FEF2F2 !important;
        border: 1px solid #FEE2E2 !important;
        color: #991B1B !important;
    }

    /* Final report container. Anchored to the invisible .report-card-marker
       span emitted inside the st.container(), because the old
       `st.markdown("<div>")` / `st.markdown("</div>")` pair never wrapped
       anything (Streamlit renders each markdown call into its own isolated
       element and auto-closes the stray tag) — that styling was silently
       applying to an empty div.
       Selector verified against the live DOM: matches exactly 1 element.
       Do not switch to stVerticalBlockBorderWrapper — this Streamlit version
       does not emit it. */
    [data-testid="stLayoutWrapper"]:has(
        > [data-testid="stVerticalBlock"] > [data-testid="stElementContainer"] .report-card-marker
    ) {
        background: var(--surface);
        color: var(--text);
        border: 1px solid var(--border);
        border-radius: var(--radius-lg);
        padding: 8px 24px 24px 24px;
        margin-top: 16px;
        /* The report is the deliverable — it sits highest in the stack. */
        box-shadow: var(--shadow-lg);
    }

    /* Audit-trail JSON viewer. Streamlit's built-in Solarized syntax palette
       misses AA on our light surface (strings 4.4:1, numbers 3.06:1), so pin
       darker values that keep the syntax distinction but clear 4.5:1. */
    section[data-testid="stMain"] [data-testid="stJson"] {
        background-color: var(--surface) !important;
        border: 1px solid var(--border) !important;
        border-radius: 6px;
        padding: 8px 10px;
    }

    /* The viewer sets these colours as INLINE styles, which only a stylesheet
       !important can override. Numbers render as a bare <div> inside
       .variable-value; strings nest a span.string-value inside that div, and
       the span rule below wins on the span itself. */
    section[data-testid="stMain"] [data-testid="stJson"] .variable-value > div {
        color: #3F6212 !important;   /* numbers — 6.3:1 on --surface */
    }
    section[data-testid="stMain"] [data-testid="stJson"] .string-value {
        color: #9A3412 !important;   /* strings — 5.6:1 on --surface */
    }

    /* Tool usage box */
    .tool-box {
        background: #F1F5F9 !important;
        border: 1px solid #E2E8F0 !important;
        border-radius: 8px !important;
        padding: 12px 16px !important;
        margin: 8px 0 !important;
        font-size: 13px !important;
        color: #475569 !important;
    }

    /* Framework badges styling */
    .framework-badge {
        display: inline-block;
        background: var(--brand-soft);
        border: 1px solid #BFDBFE;
        color: #1D4ED8;
        padding: 5px 12px;
        border-radius: 999px;
        margin: 3px;
        font-size: 11.5px;
        font-weight: 600;
        letter-spacing: 0.02em;
        transition: transform 0.15s var(--ease), box-shadow 0.15s var(--ease);
    }
    .framework-badge:hover {
        transform: translateY(-1px);
        box-shadow: var(--shadow-xs);
    }

    /* Warnings / HITL Banner */
    .hitl-banner {
        background: #FEF2F2 !important;
        border: 1px solid #FEE2E2 !important;
        border-left: 4px solid #EF4444 !important;
        border-radius: var(--radius-md);
        padding: 14px 18px;
        margin: 12px 0;
        color: #991B1B;
        font-weight: 700;
        font-size: 14px;
        letter-spacing: -0.005em;
        box-shadow: var(--shadow-sm);
    }

    .hitl-clause {
        background: rgba(255, 255, 255, 0.8);
        border-radius: 6px;
        padding: 10px 14px;
        margin-top: 8px;
        font-weight: 400;
        font-size: 13px;
        color: #7F1D1D;
        border-left: 3px solid #EF4444;
    }

    /* Verified badge */
    .verified-badge {
        background: #F0FDF4;
        border: 1px solid #BBF7D0;
        color: #166534;
        padding: 6px 14px;
        border-radius: 20px;
        font-weight: 600;
        font-size: 13px;
        display: inline-block;
        margin-top: 6px;
    }

    /* Standardized labels and titles */
    label {
        font-weight: 600 !important;
        color: #334155 !important;
    }

    /* Tab label readability adjustments (prevents white-on-white text).
       Scoped with section[data-testid="stMain"] so these out-rank the text
       pinning rule above — otherwise tab labels get forced to --text. */
    section[data-testid="stMain"] button[data-baseweb="tab"] p {
        color: var(--text-muted) !important;
        font-weight: 600 !important;
        font-size: 0.88rem !important;
        transition: color 0.2s var(--ease);
    }
    section[data-testid="stMain"] button[data-baseweb="tab"]:hover p,
    section[data-testid="stMain"] button[data-baseweb="tab"][aria-selected="true"] p {
        color: #2563EB !important;
    }
    /* Tab rail: a seated strip with a defined baseline instead of floating
       labels. Streamlit draws its own active underline; this only styles the
       surrounding chrome. */
    section[data-testid="stMain"] [data-baseweb="tab-list"] {
        gap: 2px;
        border-bottom: 1px solid var(--border);
        background: transparent;
    }
    section[data-testid="stMain"] button[data-baseweb="tab"] {
        border-radius: var(--radius-sm) var(--radius-sm) 0 0;
        padding: 10px 14px !important;
        transition: background-color 0.15s var(--ease);
    }
    section[data-testid="stMain"] button[data-baseweb="tab"]:hover {
        background-color: var(--brand-soft);
    }
    section[data-testid="stMain"] button[data-baseweb="tab"][aria-selected="true"] {
        background-color: var(--brand-soft);
    }

    /* Button labels: white on the blue fill. Specificity must also beat the
       text pinning rule, which would otherwise force dark-on-blue (~3.4:1). */
    section[data-testid="stMain"] .stButton > button p,
    section[data-testid="stMain"] .stButton > button span,
    section[data-testid="stMain"] .stDownloadButton > button p,
    section[data-testid="stMain"] .stDownloadButton > button span,
    section[data-testid="stMain"] button[kind="secondaryFormSubmit"] p,
    section[data-testid="stMain"] button[kind="secondaryFormSubmit"] span,
    .stButton > button p,
    .stButton > button span,
    .stDownloadButton > button p,
    .stDownloadButton > button span,
    button[kind="secondaryFormSubmit"] p,
    button[kind="secondaryFormSubmit"] span {
        color: #FFFFFF !important;
        font-weight: 600 !important;
    }
    .stButton > button,
    .stDownloadButton > button,
    button[kind="secondaryFormSubmit"] {
        background-color: var(--brand) !important;
        /* Gradient + inner top highlight: a lit surface rather than a flat
           swatch. Both stops stay dark enough to hold white label text. */
        background-image: linear-gradient(180deg, #3B82F6 0%, var(--brand) 100%) !important;
        color: #FFFFFF !important;
        border-radius: var(--radius-sm) !important;
        font-weight: 600 !important;
        letter-spacing: 0.01em;
        border: none !important;
        padding: 10px 20px !important;
        box-shadow: var(--shadow-sm), inset 0 1px 0 rgba(255, 255, 255, 0.18);
        transition: background-color 0.18s var(--ease), box-shadow 0.18s var(--ease),
                    transform 0.12s var(--ease);
    }
    .stButton > button:hover,
    .stDownloadButton > button:hover,
    button[kind="secondaryFormSubmit"]:hover {
        background-color: var(--brand-strong) !important;
        background-image: linear-gradient(180deg, var(--brand) 0%, var(--brand-strong) 100%) !important;
        box-shadow: var(--shadow-md), inset 0 1px 0 rgba(255, 255, 255, 0.18);
        transform: translateY(-1px);
    }
    /* Press state — the control should feel like it takes the click. */
    .stButton > button:active,
    .stDownloadButton > button:active,
    button[kind="secondaryFormSubmit"]:active {
        transform: translateY(0);
        box-shadow: var(--shadow-xs), inset 0 1px 2px rgba(15, 23, 42, 0.20);
    }
    .stButton > button:focus-visible,
    .stDownloadButton > button:focus-visible,
    button[kind="secondaryFormSubmit"]:focus-visible {
        outline: none !important;
        box-shadow: 0 0 0 3px var(--ring), var(--shadow-md);
    }
    @media (prefers-reduced-motion: reduce) {
        .stButton > button,
        .stDownloadButton > button,
        button[kind="secondaryFormSubmit"] { transition: none; }
        .stButton > button:hover,
        .stDownloadButton > button:hover,
        button[kind="secondaryFormSubmit"]:hover { transform: none; }
    }

    /* Expanders (tool trace, audit log) — seated panels, not bare rows. */
    section[data-testid="stMain"] [data-testid="stExpander"] details {
        background: var(--surface);
        border: 1px solid var(--border) !important;
        border-radius: var(--radius-md) !important;
        box-shadow: var(--shadow-xs);
        overflow: hidden;
    }
    section[data-testid="stMain"] [data-testid="stExpander"] summary:hover {
        background: var(--surface-alt);
    }

    /* Status panel during a run. */
    section[data-testid="stMain"] [data-testid="stStatus"] {
        border-radius: var(--radius-md) !important;
        box-shadow: var(--shadow-sm);
    }

    /* Alerts (errors, success) — match the card radius/elevation language. */
    section[data-testid="stMain"] [data-testid="stAlert"] {
        border-radius: var(--radius-md) !important;
        box-shadow: var(--shadow-xs);
    }
</style>
""", unsafe_allow_html=True)

# 3. Session State Init
if "messages" not in st.session_state:
    st.session_state.messages = []          # Chat display history
if "langchain_history" not in st.session_state:
    st.session_state.langchain_history = [] # LangChain message objects
if "hitl_enabled" not in st.session_state:
    st.session_state.hitl_enabled = True
if "pending_hitl" not in st.session_state:
    st.session_state.pending_hitl = []
if "verified_clauses" not in st.session_state:
    st.session_state.verified_clauses = set()

import uuid
if "thread_id" not in st.session_state:
    st.session_state.thread_id = str(uuid.uuid4())
if "requires_human_review" not in st.session_state:
    st.session_state.requires_human_review = False
if "last_raw_response" not in st.session_state:
    st.session_state.last_raw_response = ""
if "last_tool_calls" not in st.session_state:
    st.session_state.last_tool_calls = []

# 3b. Cold-start RAG warm-up.
# On Hugging Face Spaces only /tmp is writable and it is EMPTY on every cold
# start, so the ChromaDB collection at CHROMA_DIR starts with zero documents.
# get_vector_store() already self-heals — when the collection is empty it
# re-indexes the built-in REGULATIONS dict from regulations.py (upsert, so it
# is idempotent). Calling it here forces that ingestion to happen once at
# startup, before the first user query, instead of lazily mid-request.
# st.cache_resource = runs once per server process, not on every rerun.
@st.cache_resource(show_spinner="📚 Preparing the regulation knowledge base…")
def _warm_up_vector_store() -> int:
    from vector_store import get_vector_store

    return get_vector_store().count


try:
    _indexed_docs = _warm_up_vector_store()
except Exception as _warmup_err:
    # RAG falls back to keyword search inside regulations.py; the app still
    # serves, it just searches without embeddings. Never block the UI on this.
    _indexed_docs = 0
    logging.getLogger(__name__).warning("Vector store warm-up failed: %s", _warmup_err)

# 4. Sidebar Configuration
with st.sidebar:
    st.markdown("## ⚙️ Configuration & Options")
    st.markdown("---")

    # HITL Toggle
    st.markdown("### 🔄 Human-in-the-Loop")
    hitl_on = st.checkbox(
        "Enable HITL Verification",
        value=st.session_state.hitl_enabled,
        help="When enabled, the agent flags uncertain clauses for manual review.",
        key="hitl_checkbox",
    )
    st.session_state.hitl_enabled = hitl_on

    if hitl_on:
        st.markdown('<div style="background:#065f46; color:white; padding:6px 12px; border-radius:12px; font-size:13px; text-align:center; font-weight:600;">🟢 HITL Active</div>', unsafe_allow_html=True)
    else:
        st.markdown('<div style="background:#334155; color:#94a3b8; padding:6px 12px; border-radius:12px; font-size:13px; text-align:center; font-weight:600;">⚪ HITL Inactive</div>', unsafe_allow_html=True)

    st.markdown("---")

    # Example Queries Selection Box
    st.markdown("### 💡 Example Scenarios")
    examples = [
        "Select an example policy...",
        "What are the key GDPR breach notification requirements?",
        "Is 8-char passwords without MFA PCI-DSS compliant?",
        "Generate a SOC 2 audit report for access controls",
        "Search for latest HIPAA enforcement actions",
        "Check if unencrypted data storage is ISO 27001 compliant",
    ]
    selected_example = st.selectbox("Quick Load Scenario", examples)
    if selected_example != "Select an example policy...":
        st.session_state.pending_query = selected_example

    st.markdown("---")

    # Reset Buttons
    if st.button("🗑️ Clear Dashboard", use_container_width=True):
        st.session_state.messages = []
        st.session_state.langchain_history = []
        st.session_state.pending_hitl = []
        st.session_state.verified_clauses = set()
        st.session_state.requires_human_review = False
        st.session_state.last_raw_response = ""
        st.session_state.last_tool_calls = []
        st.rerun()

# 5. Top Header Bar
# Badge names the provider actually in use, so a Gemini run is never labelled
# as a local Ollama engine.
if LLM_PROVIDER == "gemini":
    _ENGINE_LABEL = f"Gemini API Engine ({active_model_name()})"
else:
    _ENGINE_LABEL = f"Local Ollama Engine Connected ({active_model_name()})"

st.markdown(f"""
<div class="header-bar">
    <div class="header-title-section">
        <h1>🛡️ Multi-Agent Compliance Auditor</h1>
        <p>Enterprise Risk Dashboard  •  LangGraph Checkpointer  •  Graph-RAG Engine</p>
    </div>
    <div class="status-badge">
        <div class="status-dot"></div>
        {_ENGINE_LABEL}
    </div>
</div>
""", unsafe_allow_html=True)

# 6. Columns Layout
col_left, col_right = st.columns([1, 2], gap="large")

with col_left:
    st.markdown('<div class="input-card">', unsafe_allow_html=True)
    st.markdown("### 📂 Policy & Intake Portal")
    st.markdown("Paste your corporate policy or compliance question here to run the audit pipeline.")

    # Load a Quick Load Scenario into the box by seeding the widget's own
    # session_state entry BEFORE the widget is created. Passing value= here
    # does nothing once the widget has a key: Streamlit takes the value from
    # session_state[key] on every rerun after the first, so the selected
    # example was silently discarded.
    if "pending_query" in st.session_state:
        st.session_state.intake_text_area = st.session_state.pop("pending_query")

    intake_text = st.text_area(
        "Corporate Policy Document / Audit Query",
        placeholder="Paste document content or ask a compliance question...",
        height=250,
        key="intake_text_area"
    )

    # Framework Info Badges
    st.markdown("**Supported Regulatory Frameworks:**")
    fw_html = " ".join(f'<span class="framework-badge">{fw}</span>' for fw in SUPPORTED_FRAMEWORKS)
    st.markdown(fw_html, unsafe_allow_html=True)
    st.markdown("<br>", unsafe_allow_html=True)

    # Launch button
    launch_audit = st.button("🚀 Launch Audit Pipeline", use_container_width=True)
    st.markdown('</div>', unsafe_allow_html=True)

with col_right:
    # Setup sub-tabs for Chat/Report view and Knowledge Graph
    tab_reports, tab_kg, tab_documents, tab_metrics = st.tabs([
        "📊 Audit Reports & Logs",
        "🕸️ Knowledge Graph Network",
        "📂 Document RAG Ingestion",
        "📈 Performance & Metrics"
    ])

    with tab_reports:
        # Check if the pipeline is active or if we have results
        active_pipeline = False
        
        # 1. Pipeline Execution Flow Logging
        if launch_audit and intake_text.strip():
            active_pipeline = True
            
            with st.status("🚀 Launching Audit Pipeline...", expanded=True) as status:
                status.write("🔄 Auditor Agent starting...")

                # Report what each graph node actually did, as it happens.
                # These lines used to be printed after the run had already
                # finished, so the UI sat on "Step 1" for the whole audit and
                # then claimed every step at once.
                def _report_progress(node_name, node_output):
                    if node_name == "agent":
                        calls = [
                            tc["name"]
                            for m in node_output.get("messages", [])
                            for tc in (getattr(m, "tool_calls", None) or [])
                        ]
                        if calls:
                            status.write(f"🔧 Auditor Agent requested: {', '.join(calls)}")
                        else:
                            status.write("📝 Auditor Agent drafted the report.")
                    elif node_name == "tools":
                        for m in node_output.get("messages", []):
                            name = getattr(m, "name", "tool")
                            size = len(str(getattr(m, "content", "")))
                            status.write(f"✅ Graph-RAG `{name}` returned {size} chars.")
                    elif node_name == "critic":
                        verdict = node_output.get("critic_status", "?")
                        icon = "✅" if verdict == "PASSED" else "⚠️"
                        status.write(f"{icon} Legal Critic verdict: {verdict}")
                        if verdict == "FAILED":
                            status.write("🔄 Sending report back to the Auditor to self-correct...")
                    elif node_name == "human_gatekeeper":
                        status.write("⏳ Routed to Human-in-the-Loop gatekeeper.")

                # Setup events run
                try:
                    result = run_agent_with_events(
                        intake_text,
                        history=st.session_state.langchain_history,
                        thread_id=st.session_state.thread_id,
                        on_event=_report_progress,
                    )
                except LLMUnavailableError as exc:
                    # Fail loudly — never render a fabricated report.
                    status.update(label="❌ LLM Unavailable", state="error")
                    st.error(
                        f"**Compliance audit aborted — the LLM is unavailable.**\n\n{exc}"
                    )
                    st.stop()

                # Summary of what actually happened (the per-node lines above
                # were written live, as each node finished).
                tool_calls = result.get("tool_calls", [])
                iterations = result.get("iterations", 1)
                critic_status = result.get("critic_status", "PASSED")
                requires_review = result.get("requires_human_review", False)

                status.write(
                    f"📊 Run summary: {len(tool_calls)} tool call(s), "
                    f"{iterations} auditor iteration(s), critic verdict {critic_status}."
                )
                if requires_review:
                    status.write("⏳ Flagged for human review — awaiting Legal Manager sign-off.")
                else:
                    status.write("✅ Compliance audit completed.")
                
                status.update(label="✅ Audit Pipeline Process Complete", state="complete")
            
            # Save results to session state
            response = result["response"]
            st.session_state.messages.append({
                "role": "assistant",
                "content": clean_hitl_markers(response),
                "tools": tool_calls,
                "hitl_flags": result.get("hitl_flags", []),
                "requires_review": requires_review,
                "confidence_score": result.get("confidence_score", 1.0),
                "critic_status": critic_status,
                "iterations": iterations
            })
            st.session_state.langchain_history.append(AIMessage(content=response))
            
            if requires_review:
                st.session_state.requires_human_review = True
                st.session_state.last_raw_response = response
                st.session_state.last_tool_calls = tool_calls
                st.rerun()

        # 2. Display Human-in-the-Loop review card if active
        if st.session_state.requires_human_review:
            st.markdown(
                '<div class="hitl-banner">⚠️ Human Review Required.</div>',
                unsafe_allow_html=True,
            )
            st.markdown(
                "This draft was flagged for review — the auditor raised an uncertainty "
                "marker, the critic still rejected the report after self-correction, or "
                "retrieval returned no strongly-matching regulation. Please edit or approve below."
            )
            
            # Display editable text area containing the draft response
            edited_text = st.text_area(
                "Draft Response / Audit Report (Review & Edit)",
                value=st.session_state.last_raw_response,
                height=300,
                key="hitl_edit_text"
            )
            
            col_btn1, col_btn2 = st.columns(2)
            
            with col_btn1:
                if st.button("✅ Approve AI Decision", use_container_width=True, key="btn_hitl_approve"):
                    # Update state in checkpointer
                    from agent import create_compliance_agent
                    agent = create_compliance_agent()
                    config = {"configurable": {"thread_id": st.session_state.thread_id}}
                    
                    state = agent.get_state(config)
                    messages = list(state.values["messages"])
                    if messages and isinstance(messages[-1], AIMessage):
                        messages[-1] = AIMessage(content=edited_text)
                    
                    agent.update_state(config, {"messages": messages, "human_approved": True, "requires_human_review": False}, as_node="human_gatekeeper")
                    
                    # Save final output
                    st.session_state.messages.append({
                        "role": "assistant",
                        "content": clean_hitl_markers(edited_text),
                        "tools": st.session_state.last_tool_calls,
                        "hitl_flags": []
                    })
                    st.session_state.langchain_history.append(AIMessage(content=edited_text))
                    
                    st.session_state.requires_human_review = False
                    st.session_state.last_raw_response = ""
                    st.session_state.last_tool_calls = []
                    st.success("Report approved successfully!")
                    st.rerun()
                    
            with col_btn2:
                if st.button("✍️ Override/Edit Report", use_container_width=True, key="btn_hitl_override"):
                    # Update state in checkpointer
                    from agent import create_compliance_agent
                    agent = create_compliance_agent()
                    config = {"configurable": {"thread_id": st.session_state.thread_id}}
                    
                    state = agent.get_state(config)
                    messages = list(state.values["messages"])
                    if messages and isinstance(messages[-1], AIMessage):
                        messages[-1] = AIMessage(content=edited_text)
                    
                    agent.update_state(config, {"messages": messages, "human_approved": True, "requires_human_review": False}, as_node="human_gatekeeper")
                    
                    # Save final output
                    st.session_state.messages.append({
                        "role": "assistant",
                        "content": clean_hitl_markers(edited_text),
                        "tools": st.session_state.last_tool_calls,
                        "hitl_flags": []
                    })
                    st.session_state.langchain_history.append(AIMessage(content=edited_text))
                    
                    st.session_state.requires_human_review = False
                    st.session_state.last_raw_response = ""
                    st.session_state.last_tool_calls = []
                    st.success("Report overridden and saved successfully!")
                    st.rerun()

        # 3. Render Audit Reports
        if st.session_state.messages:
            # We display the last assistant message containing the audit report
            latest_assistant_msg = None
            for msg in reversed(st.session_state.messages):
                if msg["role"] == "assistant":
                    latest_assistant_msg = msg
                    break
            
            if latest_assistant_msg:
                content = latest_assistant_msg["content"]
                
                # Check for Graph Violations to help decide risk
                violations = _kg_store.find_violations()
                
                # Dynamic Risk Score Calculation
                # If there are direct conflicts -> High Risk
                # If we required human review -> Medium Risk
                # Otherwise -> Low Risk
                risk_level = "Low"
                risk_class = "risk-low"
                if len(violations) > 0 or "NON-COMPLIANT" in content.upper() or "VIOLATION" in content.upper():
                    risk_level = "High"
                    risk_class = "risk-high"
                elif latest_assistant_msg.get("requires_review"):
                    risk_level = "Medium"
                    risk_class = "risk-medium"

                # Metric Row
                st.markdown("### 📊 Compliance Summary Metrics")
                col_m1, col_m2, col_m3 = st.columns(3)
                with col_m1:
                    st.markdown(f"""
                    <div style="text-align:center;">
                        <span style="font-size:0.85rem; color:#64748B; font-weight:600;">RISK CLASSIFICATION</span>
                        <div class="risk-badge {risk_class}" style="margin-top:6px;">{risk_level} Risk</div>
                    </div>
                    """, unsafe_allow_html=True)
                with col_m2:
                    confidence = latest_assistant_msg.get("confidence_score", 1.0)
                    st.metric("Confidence Score", f"{int(confidence * 100)}%", help="LLM Confidence Score mapping.")
                with col_m3:
                    st.metric("Self-Correction Loops", f"{latest_assistant_msg.get('iterations', 1)}/3", help="Iterations executed by the Critic Agent loop.")

                # Final Report — a real container, so the card styling wraps
                # the body instead of an empty div.
                with st.container(border=True):
                    st.markdown(
                        '<span class="report-card-marker"></span>',
                        unsafe_allow_html=True,
                    )
                    st.markdown("### 📋 Final Compliance Audit Report")
                    st.markdown(content)

                    # Download Buttons
                    col_dl1, col_dl2 = st.columns(2)
                    with col_dl1:
                        st.download_button(
                            label="📥 Download Markdown Report",
                            data=content,
                            file_name="compliance_audit_report.md",
                            mime="text/markdown",
                            key="btn_download_report"
                        )
                    with col_dl2:
                        try:
                            # Determine framework name
                            fw_name = "General"
                            for fw in SUPPORTED_FRAMEWORKS:
                                if fw.lower() in content.lower():
                                    fw_name = fw
                                    break
                            # Parse structured audit data
                            audit_data = parse_markdown_to_audit_data(content, fw_name)
                            # Generate PDF bytes
                            pdf_bytes = generate_audit_pdf(audit_data)

                            st.download_button(
                                label="📄 Download PDF Report",
                                data=pdf_bytes,
                                file_name=f"compliance_audit_report_{fw_name.lower()}.pdf",
                                mime="application/pdf",
                                key="btn_download_report_pdf"
                            )
                        except Exception as e:
                            st.error(f"Failed to generate PDF Report: {e}")

                # Show tool usage if present
                tools_used = latest_assistant_msg.get("tools", [])
                if tools_used:
                    st.markdown("<br>", unsafe_allow_html=True)
                    with st.expander(f"🔧 Tool Executions Trace ({len(tools_used)})", expanded=False):
                        for tc in tools_used:
                            st.markdown(f"**{tc['name']}**")
                            st.json(tc.get("args", {}))
                            if "result" in tc:
                                st.text(tc["result"][:300])
                            st.markdown("---")
            else:
                st.info("Intake Policy Audit reports will appear here once you launch the pipeline.")
        else:
            st.info("Intake Policy Audit reports will appear here once you launch the pipeline.")

    with tab_kg:
        st.markdown("### 🕸️ Local Knowledge Graph Explorer")
        st.caption("Zero-cost Graph-RAG system powered by NetworkX + Local Ollama.")

        # Get graph stats
        stats = _kg_store.get_stats()
        violations = _kg_store.find_violations()

        # Dashboard Metrics
        col1, col2, col3 = st.columns(3)
        with col1:
            st.metric("Total Entities (Nodes)", stats["num_nodes"])
        with col2:
            st.metric("Total Relationships (Edges)", stats["num_edges"])
        with col3:
            st.metric("Detected Conflicts", len(violations))

        st.markdown("---")

        # Layout for Policy Upload & Mapping
        st.markdown("#### 📂 Extract & Map Compliance Documents")
        
        with st.form("kg_upload_form"):
            source_name = st.text_input("Source Document Name", placeholder="e.g., GDPR Article 33, Company Password Policy v1")
            policy_text_kg = st.text_area("Document Content (Policy, Regulation, or Law)", height=150, placeholder="Paste policy paragraphs or regulatory statements here...")
            submitted = st.form_submit_button("🚀 Extract Entities & Map to Graph")
            
            if submitted:
                if not source_name.strip() or not policy_text_kg.strip():
                    st.error("Please provide both a Source Name and the Document Content.")
                else:
                    with st.spinner("Extracting entities and relationships..."):
                        result = add_to_knowledge_graph.invoke({"text": policy_text_kg, "source_name": source_name})
                        st.success(result)
                        st.rerun()

        st.markdown("---")

        # Dual column for Relationships & Conflicts
        col_l, col_r = st.columns(2)

        with col_l:
            st.markdown("#### 🔗 Extracted Relationships")
            triplets = _kg_store.get_all_triplets()
            if triplets:
                for u, rel, v, data in triplets:
                    st.markdown(f"**{u}** — `[{rel}]` ➔ **{v}**")
                    if data.get("reason"):
                        st.caption(f"Reason: {data['reason']} | Source: {data.get('source_name', 'Unknown')}")
                    st.markdown("---")
            else:
                st.info("No relationships in the graph yet. Upload a document above to get started.")

        with col_r:
            st.markdown("#### ⚠️ Graph Network Conflicts")
            if violations:
                for idx, v in enumerate(violations, 1):
                    st.warning(f"**{idx}. {v['type']}**")
                    st.markdown(f"_{v['description']}_")
                    if v['type'] == "Indirect Conflict":
                        st.code(" ➔ ".join(v['path']))
                    st.markdown("---")
            else:
                st.success("No compliance conflicts detected in the network!")

        st.markdown("---")
        if st.button("🗑️ Reset Knowledge Graph", use_container_width=True):
            _kg_store.clear()
            st.success("Knowledge Graph cleared successfully!")
            st.rerun()

    with tab_documents:
        import time
        st.markdown("### 📂 Multi-Document RAG Ingestion")
        st.caption("Upload company policies, security guidelines, or system architecture documents to index them into a private semantic RAG database.")

        col_up, col_list = st.columns([1, 1])

        with col_up:
            st.markdown("#### 📤 Upload Document")
            uploaded_file = st.file_uploader(
                "Select PDF, DOCX, or TXT file",
                type=["pdf", "docx", "txt"],
                help="Maximum file size 200MB. Content is chunked and embedded locally.",
            )
            
            if uploaded_file is not None:
                if st.button("🚀 Ingest & Index Document", use_container_width=True):
                    with st.spinner(f"Ingesting '{uploaded_file.name}' into local vector database..."):
                        try:
                            # Read file content bytes
                            content_bytes = uploaded_file.read()
                            # Determine type
                            filename = uploaded_file.name
                            ext = filename.split(".")[-1].lower()
                            
                            ingestor = get_ingestor()
                            chunks = ingestor.ingest_bytes(
                                content=content_bytes,
                                filename=filename,
                                doc_type=ext,
                            )
                            st.success(f"Successfully indexed '{filename}' ({chunks} semantic chunks created)!")
                            time.sleep(1)
                            st.rerun()
                        except Exception as e:
                            st.error(f"Ingestion failed: {e}")

        with col_list:
            st.markdown("#### 📋 Ingested Documents Store")
            try:
                ingestor = get_ingestor()
                docs = ingestor.list_ingested_documents()
                if docs:
                    for d in docs:
                        st.markdown(f"📄 **{d['source_file']}**")
                        st.caption(f"Type: `{d['doc_type'].upper()}` | Vector Chunks: `{d['chunk_count']}`")
                        st.markdown("---")
                else:
                    st.info("No documents uploaded yet.")
            except Exception as e:
                st.error(f"Failed to load documents: {e}")

        st.markdown("---")
        st.markdown("#### 🔍 Semantic Query Over Ingested Documents")
        doc_query = st.text_input("Enter query to search uploaded files", placeholder="e.g. password rotation policy or encryption standards")
        if doc_query:
            with st.spinner("Searching private document store..."):
                try:
                    ingestor = get_ingestor()
                    matches = ingestor.search(doc_query, n_results=3)
                    if matches:
                        for idx, match in enumerate(matches, 1):
                            st.info(f"**Match #{idx}** — Source: `{match['source_file']}` (Page {match['page_number']}, Similarity: `{match['similarity_score']:.4f}`)")
                            st.markdown(match["text"])
                            st.markdown("---")
                    else:
                        st.warning("No semantic matches found in uploaded documents.")
                except Exception as e:
                    st.error(f"Search failed: {e}")

    with tab_metrics:
        import os
        st.markdown("### 📈 Performance & Tracing Metrics")
        st.caption("Live system telemetry, cache hits, latencies, and transaction logs.")

        metrics = get_metrics()
        summary = metrics.get_summary()

        # Cache stats row
        st.markdown("#### ⚡ Semantic Caching Performance")
        c1, c2, c3, c4 = st.columns(4)
        try:
            cache = get_cache()
            c_stats = cache.stats()
            c1.metric("Cache Hit Rate", f"{int(c_stats['hit_rate'] * 100)}%")
            c2.metric("Cache Hits", c_stats["hit_count"])
            c3.metric("Cache Misses", c_stats["miss_count"])
            c4.metric("Total Cached Queries", c_stats["total_entries"])
        except Exception:
            st.info("Cache stats unavailable")

        st.markdown("---")

        # Telemetry metrics row
        st.markdown("#### 📊 Execution Latencies & Counts")
        col_t1, col_t2 = st.columns(2)
        with col_t1:
            st.metric("Total Requests Processed", summary.get("total_requests", 0))
        with col_t2:
            st.markdown("**Tool Invocation Breakdown:**")
            tool_calls = summary.get("tool_calls", {})
            if tool_calls:
                for tool, count in tool_calls.items():
                    st.markdown(f"- `{tool}`: **{count}** call(s)")
            else:
                st.caption("No tools called yet.")

        st.markdown("---")

        # Live transaction log viewer
        st.markdown("#### 📜 Audit Trail Log Viewer")
        log_path = "./logs/audit_trail.jsonl"
        if os.path.exists(log_path):
            with st.expander("Show Latest JSON Trace Logs (Last 10 Actions)", expanded=True):
                try:
                    with open(log_path, "r", encoding="utf-8") as f:
                        lines = f.readlines()
                        latest_lines = lines[-10:] if len(lines) > 10 else lines
                        latest_lines.reverse()
                        for line in latest_lines:
                            st.json(line.strip())
                except Exception as e:
                    st.error(f"Failed to read logs: {e}")
        else:
            st.info("Audit trail log file (audit_trail.jsonl) not found. Log traces will appear here.")

