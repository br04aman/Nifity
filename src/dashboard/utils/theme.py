"""Shared visual theme for the Nifty-100 Streamlit dashboard.

Centralises the brand palette (navy ``#17365D`` and maroon ``#8F1118``), the
global CSS injection and small reusable layout components (page header,
section title, footer, sidebar brand) so every screen renders with a
consistent, polished look.

Call :func:`apply_theme` once near the top of each page.
"""

from __future__ import annotations

import streamlit as st

# ---------------------------------------------------------------------------
# Palette
# ---------------------------------------------------------------------------
NAVY = "#17365D"
NAVY_DEEP = "#102847"
MAROON = "#8F1118"
INK = "#1F2A44"
MUTED = "#5B6B84"
LINE = "#E3E8EF"
SURFACE = "#FFFFFF"
CANVAS = "#F4F6FB"
TEAL = "#2E7D8F"
GOLD = "#C08A2E"
GREEN = "#2E7D32"

BRAND = "NIFTY 100 \u00b7 FINANCIAL INTELLIGENCE"

# Plain (non f-string) stylesheet so CSS braces need no escaping.
_CSS = """
<style>
/* ---- App canvas ---------------------------------------------------- */
.stApp {
  background:
    radial-gradient(1200px 620px at 100% -12%, #EAF0FA 0%, rgba(234,240,250,0) 55%),
    linear-gradient(180deg, #F4F6FB 0%, #FFFFFF 62%);
}
.block-container { padding-top: 1.6rem; padding-bottom: 2.4rem; }

/* ---- Typography ---------------------------------------------------- */
h1, h2, h3, h4 {
  color: #17365D;
  font-family: Georgia, "Times New Roman", serif;
  letter-spacing: .2px;
}

/* ---- Sidebar ------------------------------------------------------- */
[data-testid="stSidebar"] {
  background: linear-gradient(180deg, #17365D 0%, #102847 100%);
  border-right: 3px solid #8F1118;
}
[data-testid="stSidebar"] * { color: #E8EEF7 !important; }
[data-testid="stSidebar"] a:hover { color: #FFFFFF !important; }
[data-testid="stSidebar"] hr { border-color: rgba(255,255,255,.18); }
.nx-side-title {
  color:#FFFFFF !important; font-family:Georgia,"Times New Roman",serif;
  font-size:1.06rem; letter-spacing:.4px; margin:.1rem 0 .15rem 0; font-weight:700;
}
.nx-side-sub {
  color:#B9C7DD !important; font-size:.68rem; letter-spacing:1.8px;
  text-transform:uppercase; margin:.35rem 0 .1rem 0;
}
.nx-side-tag {
  display:inline-block; margin-top:.4rem; padding:.12rem .5rem; border-radius:999px;
  background:rgba(143,17,24,.85); color:#fff !important; font-size:.66rem;
  letter-spacing:1px; text-transform:uppercase;
}

/* ---- Metric cards -------------------------------------------------- */
[data-testid="stMetric"] {
  background: #FFFFFF;
  border: 1px solid #E3E8EF;
  border-left: 5px solid #8F1118;
  border-radius: 12px;
  padding: 14px 16px 12px 16px;
  box-shadow: 0 4px 14px rgba(23,54,93,.07);
}
[data-testid="stMetricLabel"] p {
  color: #5B6B84 !important; font-size: .74rem !important;
  letter-spacing: .6px; text-transform: uppercase;
}
[data-testid="stMetricValue"] { color: #17365D; font-weight: 700; }

/* ---- Buttons / links ---------------------------------------------- */
.stButton > button, .stDownloadButton > button, .stLinkButton > a {
  background: #17365D; color:#ffffff !important; border:none; border-radius:9px;
  font-weight:600; padding:.5rem 1rem; box-shadow:0 3px 10px rgba(23,54,93,.16);
}
.stButton > button:hover, .stDownloadButton > button:hover, .stLinkButton > a:hover {
  background: #8F1118; color:#ffffff !important;
}

/* ---- Tabs ---------------------------------------------------------- */
.stTabs [data-baseweb="tab-list"] { gap:.4rem; }
.stTabs [data-baseweb="tab"] {
  border-radius:9px 9px 0 0; padding:.4rem .95rem; font-weight:600;
}
.stTabs [aria-selected="true"] { background:#17365D; color:#ffffff !important; }

/* ---- Data / containers -------------------------------------------- */
[data-testid="stDataFrame"], [data-testid="stTable"] {
  border:1px solid #E3E8EF; border-radius:12px; overflow:hidden;
}
[data-testid="stExpander"] { border:1px solid #E3E8EF; border-radius:12px; }
[data-testid="stAlert"] { border-radius:12px; }
hr { border-color:#E3E8EF; }

/* ---- Header banner ------------------------------------------------- */
.nx-header {
  background: linear-gradient(120deg, #17365D 0%, #234B7F 55%, #8F1118 132%);
  border-radius:16px; padding:22px 26px; margin-bottom:18px;
  box-shadow: 0 10px 26px rgba(23,54,93,.18);
}
.nx-eyebrow {
  color:#EFC7CB; letter-spacing:3px; font-size:.68rem; text-transform:uppercase;
  margin-bottom:6px; font-weight:600;
}
.nx-title { color:#FFFFFF !important; margin:0; font-size:1.9rem; }
.nx-sub { color:#D7E1F1 !important; margin:6px 0 0 0; font-size:.95rem; }

/* ---- Section title ------------------------------------------------- */
.nx-section { display:flex; align-items:center; gap:10px; margin:.5rem 0 .2rem 0; }
.nx-section .bar { width:6px; height:20px; background:#8F1118; border-radius:3px; }
.nx-section .txt {
  color:#17365D; font-family:Georgia,"Times New Roman",serif;
  font-size:1.18rem; font-weight:700;
}

/* ---- Footer -------------------------------------------------------- */
.nx-footer {
  margin-top:28px; padding-top:12px; border-top:1px solid #E3E8EF;
  color:#5B6B84; font-size:.78rem; text-align:center;
}

/* ---- Hero band ----------------------------------------------------- */
.nx-hero {
  display:grid; grid-template-columns:repeat(auto-fit,minmax(170px,1fr));
  gap:16px; background:linear-gradient(120deg,#102847 0%,#17365D 58%,#234B7F 100%);
  border-radius:16px; padding:18px 22px; margin:0 0 18px 0;
  box-shadow:0 10px 26px rgba(16,40,71,.22);
}
.nx-hero .cell { border-left:1px solid rgba(255,255,255,.16); padding-left:16px; }
.nx-hero .cell:first-child { border-left:none; padding-left:0; }
.nx-hero .k {
  color:#B9C7DD !important; font-size:.66rem; letter-spacing:1.6px;
  text-transform:uppercase; margin-bottom:4px;
}
.nx-hero .v {
  color:#FFFFFF !important; font-family:Georgia,"Times New Roman",serif;
  font-size:1.7rem; font-weight:700; line-height:1.12;
}
.nx-hero .d { color:#9FE0B5 !important; font-size:.72rem; margin-top:2px; letter-spacing:.3px; }

/* ---- Stat card grid ------------------------------------------------ */
.nx-cards {
  display:grid; grid-template-columns:repeat(auto-fit,minmax(185px,1fr));
  gap:12px; margin-bottom:6px;
}
.nx-card {
  background:#FFFFFF; border:1px solid #E3E8EF; border-radius:12px;
  padding:14px 16px; box-shadow:0 4px 14px rgba(23,54,93,.07);
}
.nx-card .lbl { color:#5B6B84; font-size:.7rem; letter-spacing:.7px; text-transform:uppercase; }
.nx-card .val {
  color:#17365D; font-family:Georgia,"Times New Roman",serif;
  font-size:1.45rem; font-weight:700; margin-top:3px;
}
.nx-card.accent { border-left:5px solid #8F1118; }

/* ---- Callout ------------------------------------------------------- */
.nx-callout {
  border:1px solid #E3E8EF; border-left:5px solid #17365D; border-radius:12px;
  background:linear-gradient(180deg,#F8FAFD,#FFFFFF); padding:14px 16px; height:100%;
  box-shadow:0 4px 14px rgba(23,54,93,.06);
}
.nx-callout.maroon { border-left-color:#8F1118; }
.nx-callout.teal { border-left-color:#2E7D8F; }
.nx-callout.green { border-left-color:#2E7D32; }
.nx-callout .t {
  color:#17365D; font-family:Georgia,"Times New Roman",serif;
  font-weight:700; font-size:.98rem; margin-bottom:3px;
}
.nx-callout .b { color:#42536B; font-size:.86rem; line-height:1.45; }

/* ---- Badges -------------------------------------------------------- */
.nx-badge {
  display:inline-block; padding:.13rem .55rem; border-radius:999px; font-size:.68rem;
  letter-spacing:.6px; text-transform:uppercase; font-weight:600;
  background:rgba(23,54,93,.08); color:#17365D;
}
.nx-badge.maroon { background:rgba(143,17,24,.1); color:#8F1118; }
.nx-badge.teal { background:rgba(46,125,143,.12); color:#2E7D8F; }
.nx-badge.green { background:rgba(46,125,50,.13); color:#2E7D32; }

/* ---- Bordered containers as floating cards ------------------------- */
div[data-testid="stVerticalBlockBorderWrapper"] { border-radius:14px; }
div[data-testid="stVerticalBlockBorderWrapper"] > div {
  border-radius:14px !important; border-color:#E3E8EF !important;
  box-shadow:0 5px 18px rgba(23,54,93,.06);
}

/* ---- Sidebar navigation -------------------------------------------- */
[data-testid="stSidebarNav"] { padding-top:.3rem; }
[data-testid="stSidebarNav"] a { border-radius:9px; }
[data-testid="stSidebarNav"] a:hover { background:rgba(255,255,255,.09) !important; }
[data-testid="stSidebarNav"] span { font-size:.92rem; }
[data-testid="stSidebarNav"] a[aria-current="page"] { background:rgba(143,17,24,.85) !important; }
[data-testid="stSidebar"] h2, [data-testid="stSidebar"] h3 {
  color:#FFFFFF !important; font-family:Georgia,"Times New Roman",serif;
}

/* ---- Inputs / captions / metric hover ------------------------------ */
[data-baseweb="select"] > div { border-radius:9px !important; border-color:#D5DBE5 !important; }
[data-testid="stCaptionContainer"] p, .stCaption p { color:#5B6B84 !important; }
[data-testid="stMetric"] { transition:box-shadow .15s ease; }
[data-testid="stMetric"]:hover { box-shadow:0 8px 22px rgba(23,54,93,.14); }
</style>
"""


def apply_theme() -> None:
    """Inject the global stylesheet and render the sidebar brand block."""
    st.markdown(_CSS, unsafe_allow_html=True)
    with st.sidebar:
        st.markdown(
            '<div class="nx-side-sub">Financial Intelligence</div>'
            '<div class="nx-side-title">Nifty 100 Platform</div>'
            '<span class="nx-side-tag">Analytics Suite</span>',
            unsafe_allow_html=True,
        )
        st.markdown("---")


def page_header(title: str, subtitle: str = "", eyebrow: str = BRAND) -> None:
    """Render the branded gradient header banner."""
    html = (
        f'<div class="nx-header">'
        f'<div class="nx-eyebrow">{eyebrow}</div>'
        f'<h1 class="nx-title">{title}</h1>'
    )
    if subtitle:
        html += f'<p class="nx-sub">{subtitle}</p>'
    html += "</div>"
    st.markdown(html, unsafe_allow_html=True)


def section(title: str, caption: str = "") -> None:
    """Render a styled section title with a maroon accent bar and caption."""
    st.markdown(
        f'<div class="nx-section"><div class="bar"></div>'
        f'<div class="txt">{title}</div></div>',
        unsafe_allow_html=True,
    )
    if caption:
        st.caption(caption)


def footer() -> None:
    """Render the standard page footer."""
    st.markdown(
        '<div class="nx-footer">Nifty 100 Financial Intelligence Platform &middot; '
        "Source: data/nifty100.db &middot; Figures in INR crore unless stated.</div>",
        unsafe_allow_html=True,
    )


def hero_band(items: list[dict]) -> None:
    """Render a navy gradient band of headline stats.

    Each item is ``{"label": str, "value": str, "delta": str | None}``.
    """
    cells = "".join(
        f'<div class="cell"><div class="k">{item["label"]}</div>'
        f'<div class="v">{item["value"]}</div>'
        + (f'<div class="d">{item["delta"]}</div>' if item.get("delta") else "")
        + "</div>"
        for item in items
    )
    st.markdown(f'<div class="nx-hero">{cells}</div>', unsafe_allow_html=True)


def stat_cards(cards: list[dict]) -> None:
    """Render a responsive grid of stat cards.

    Each card is ``{"label": str, "value": str, "accent": bool}``.
    """
    html = "".join(
        f'<div class="nx-card{" accent" if card.get("accent") else ""}">'
        f'<div class="lbl">{card["label"]}</div>'
        f'<div class="val">{card["value"]}</div></div>'
        for card in cards
    )
    st.markdown(f'<div class="nx-cards">{html}</div>', unsafe_allow_html=True)


def callout(title: str, body: str, tone: str = "navy") -> None:
    """Render an insight callout card; ``tone`` is navy, maroon, teal or green."""
    cls = "nx-callout" + (f" {tone}" if tone and tone != "navy" else "")
    st.markdown(
        f'<div class="{cls}"><div class="t">{title}</div>'
        f'<div class="b">{body}</div></div>',
        unsafe_allow_html=True,
    )


def badge(text: str, tone: str = "") -> str:
    """Return an HTML pill badge; ``tone`` is maroon, teal or green."""
    cls = "nx-badge" + (f" {tone}" if tone else "")
    return f'<span class="{cls}">{text}</span>'
