"""ScopeWise UI.  Real mode:    streamlit run app/streamlit_app.py
                  Preview mode (fake models, FAKE numbers): GALENT_PREVIEW=1 streamlit run app/streamlit_app.py"""
import html
import inspect
import json
import os
import sys
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "app"))
PREVIEW = os.environ.get("GALENT_PREVIEW") == "1"
if PREVIEW:
    import preview
    preview.enable()

import altair as alt            # noqa: E402  (ships with streamlit)
import pandas as pd             # noqa: E402
import streamlit as st          # noqa: E402
from galent import config       # noqa: E402
from galent.factory import build_pipeline  # noqa: E402
from galent.memory import Conversation     # noqa: E402

try:
    from galent import whatif as whatif_mod  # noqa: E402
except Exception as exc:
    whatif_mod = None
    WHATIF_IMPORT_ERROR = str(exc)
else:
    WHATIF_IMPORT_ERROR = None

try:
    from galent.policy_doctor import (  # noqa: E402
        find_numeric_conflicts,
        find_gap_patterns,
    )
except Exception as exc:
    find_numeric_conflicts = None
    find_gap_patterns = None
    POLICY_DOCTOR_IMPORT_ERROR = str(exc)
else:
    POLICY_DOCTOR_IMPORT_ERROR = None

st.set_page_config(
    page_title="ScopeWise",
    layout="wide",
    initial_sidebar_state="expanded",
)

CSS = """
<style>
:root {
  --sw-bg: #0b0b0f;
  --sw-bg-sidebar: #0e0e13;
  --sw-surface: #15151c;
  --sw-surface-alt: #1b1b24;
  --sw-border: #26262f;
  --sw-border-hover: #3a3a46;
  --sw-text: #f3f3f5;
  --sw-text-muted: #9a9aa6;
  --sw-red: #e53935;
  --sw-red-soft: #ff8a80;
  --sw-green: #22c55e;
  --sw-amber: #f59e0b;
  --sw-purple: #8b5cf6;
}

/* Global Canvas — neutral dark theme, default clean Streamlit typography */
html, body, [data-testid="stAppViewContainer"] {
  background-color: var(--sw-bg) !important;
  color: var(--sw-text) !important;
}

[data-testid="stAppViewContainer"] {
  overflow-x: clip;
}

[data-testid="stHeader"] {
  background: rgba(11, 11, 15, 0.85) !important;
  border-bottom: 1px solid var(--sw-border);
  height: 2.75rem;
}

#MainMenu, footer { visibility: hidden; }

.block-container {
  padding: 1.2rem 2rem 2.2rem 2rem !important;
  max-width: 1440px !important;
}

/* Sidebar — clean, compact, grouped */
section[data-testid="stSidebar"] {
  background-color: var(--sw-bg-sidebar) !important;
  border-right: 1px solid var(--sw-border) !important;
  min-width: 268px !important;
  max-width: 292px !important;
}

section[data-testid="stSidebar"] > div:first-child {
  padding: 0.9rem 0.95rem 1.4rem 0.95rem !important;
}

.sw-sb-brand {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 6px 4px 12px 4px;
  border-bottom: 1px solid var(--sw-border);
  margin-bottom: 12px;
}

.sw-sb-logo {
  width: 28px;
  height: 28px;
  border-radius: 8px;
  background: var(--sw-surface);
  border: 1px solid var(--sw-border-hover);
  border-left: 3px solid var(--sw-red);
  display: grid;
  place-items: center;
  color: var(--sw-text);
  font-weight: 800;
  font-size: 0.78rem;
}

.sw-sb-title { font-weight: 700; font-size: 1rem; color: var(--sw-text); line-height: 1.15; }
.sw-sb-title span { color: var(--sw-red); }
.sw-sb-sub { font-size: 0.74rem; color: var(--sw-text-muted); margin-top: 2px; }

.sw-sb-group {
  font-size: 0.70rem;
  font-weight: 600;
  letter-spacing: 0.08em;
  text-transform: uppercase;
  color: var(--sw-text-muted);
  margin: 14px 0 6px 2px;
  display: flex;
  align-items: center;
  gap: 8px;
}

.sw-sb-group::after {
  content: "";
  flex: 1;
  height: 1px;
  background: var(--sw-border);
}

.sw-sb-note {
  background: var(--sw-surface);
  border: 1px solid var(--sw-border);
  border-radius: 10px;
  padding: 8px 10px;
  font-size: 0.75rem;
  color: var(--sw-text-muted);
  margin-top: 4px;
  line-height: 1.38;
}

.sw-sb-note strong { color: var(--sw-text); font-weight: 600; }

/* Sidebar Buttons & Demo Cards */
section[data-testid="stSidebar"] .stButton > button {
  background-color: var(--sw-surface) !important;
  border: 1px solid var(--sw-border) !important;
  border-left: 3px solid var(--sw-border-hover) !important;
  border-radius: 10px !important;
  color: var(--sw-text) !important;
  text-align: left !important;
  justify-content: flex-start !important;
  padding: 0.52rem 0.72rem !important;
  font-size: 0.82rem !important;
  line-height: 1.32 !important;
  min-height: 0 !important;
  transition: border-color 0.15s ease, background-color 0.15s ease !important;
}

section[data-testid="stSidebar"] .stButton > button:hover {
  background-color: var(--sw-surface-alt) !important;
  border-color: var(--sw-border-hover) !important;
  border-left-color: var(--sw-red) !important;
  color: #ffffff !important;
}

section[data-testid="stSidebar"] .stButton > button p {
  text-align: left !important;
  margin: 0 !important;
  font-size: 0.80rem !important;
}

/* Inputs & Controls */
[data-baseweb="select"] > div {
  background-color: var(--sw-surface) !important;
  border: 1px solid var(--sw-border) !important;
  border-radius: 10px !important;
  color: var(--sw-text) !important;
}

[data-baseweb="select"] > div:hover {
  border-color: var(--sw-border-hover) !important;
}

/* Top Brand Header */
.sw-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 16px;
  flex-wrap: wrap;
  background: var(--sw-surface);
  border: 1px solid var(--sw-border);
  border-radius: 14px;
  padding: 14px 20px;
  margin-bottom: 14px;
}

.sw-brand { display: flex; align-items: center; gap: 14px; }

.sw-brand h1 {
  margin: 0;
  font-size: 1.75rem;
  font-weight: 800;
  color: var(--sw-text);
  line-height: 1.1;
}

.sw-brand h1 span {
  color: var(--sw-red);
}

.sw-tagline {
  margin: 3px 0 0 0;
  font-size: 0.90rem;
  color: var(--sw-text-muted);
}

.sw-status-row {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
}

.sw-pill {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 3px 10px;
  border-radius: 999px;
  font-size: 0.74rem;
  font-weight: 600;
  border: 1px solid #333;
  background: var(--sw-bg);
  color: var(--sw-text);
  white-space: nowrap;
}

.sw-pill.muted { color: var(--sw-text-muted); border-color: var(--sw-border); }
.sw-pill.green { border-color: var(--sw-green); color: #86efac; }
.sw-pill.amber { border-color: var(--sw-amber); color: #fcd34d; }
.sw-pill.red { border-color: var(--sw-red); color: var(--sw-red-soft); }
.sw-pill.warn { border-color: var(--sw-red); background: rgba(229, 57, 53, 0.16); color: #ff8a80; }

.sw-dot { width: 6px; height: 6px; border-radius: 50%; background: currentColor; display: inline-block; }

/* Navigation Tabs */
[data-testid="stTabs"] [role="tablist"] {
  background: var(--sw-surface);
  border: 1px solid var(--sw-border);
  border-radius: 12px;
  padding: 4px 6px;
  gap: 4px;
  margin-bottom: 14px;
}

[data-testid="stTabs"] button[role="tab"] {
  border-radius: 9px !important;
  padding: 7px 15px !important;
  color: var(--sw-text-muted) !important;
  font-weight: 600 !important;
  font-size: 0.88rem !important;
  border: 1px solid transparent !important;
  transition: all 0.15s ease !important;
}

[data-testid="stTabs"] button[role="tab"]:hover {
  color: var(--sw-text) !important;
  background: rgba(255, 255, 255, 0.04) !important;
}

[data-testid="stTabs"] button[role="tab"][aria-selected="true"] {
  background: var(--sw-surface-alt) !important;
  border-color: var(--sw-border-hover) !important;
  border-bottom: 2px solid var(--sw-red) !important;
  color: var(--sw-text) !important;
}

[data-testid="stTabs"] [data-baseweb="tab-highlight"] {
  display: none !important;
}

/* Section Headers */
.sw-sec-head {
  display: flex;
  justify-content: space-between;
  align-items: flex-end;
  flex-wrap: wrap;
  gap: 10px;
  margin: 2px 0 14px 0;
  padding-bottom: 10px;
  border-bottom: 1px solid var(--sw-border);
}

.sw-eyebrow {
  font-size: 0.72rem;
  font-weight: 600;
  letter-spacing: 0.10em;
  text-transform: uppercase;
  color: var(--sw-text-muted);
  margin-bottom: 2px;
}

.sw-sec-title {
  font-size: 1.25rem;
  font-weight: 700;
  color: var(--sw-text);
  margin: 0;
}

.sw-sec-desc {
  font-size: 0.85rem;
  color: var(--sw-text-muted);
  margin: 2px 0 0 0;
}

/* KPI & Surface Cards */
.kpi {
  background: var(--sw-surface);
  border: 1px solid var(--sw-border);
  border-radius: 14px;
  padding: 14px 16px;
  margin-bottom: 8px;
}

.kpi:hover { border-color: var(--sw-border-hover); }
.kl { color: var(--sw-text-muted); font-size: 0.72rem; letter-spacing: 0.08em; text-transform: uppercase; }
.kv { font-size: 1.40rem; font-weight: 700; margin-top: 3px; color: var(--sw-text); }
.ks { color: var(--sw-text-muted); font-size: 0.78rem; margin-top: 2px; }

.sw-panel-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  background: var(--sw-surface);
  border: 1px solid var(--sw-border);
  border-radius: 12px;
  padding: 10px 14px;
  margin-bottom: 8px;
}

.sw-panel-title { font-weight: 700; font-size: 0.96rem; color: var(--sw-text); }
.sw-panel-sub { font-size: 0.78rem; color: var(--sw-text-muted); }

/* Empty Chat Welcome State */
.sw-welcome {
  background: var(--sw-surface);
  border: 1px dashed var(--sw-border-hover);
  border-radius: 14px;
  padding: 20px 22px;
  margin: 4px 0 10px 0;
}

.sw-welcome h3 {
  margin: 0 0 6px 0;
  font-size: 1.05rem;
  font-weight: 700;
  color: var(--sw-text);
}

.sw-welcome p {
  margin: 0 0 12px 0;
  font-size: 0.86rem;
  color: var(--sw-text-muted);
  max-width: 680px;
  line-height: 1.5;
}

.sw-welcome-tags {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

/* Chat Messages Styling */
[data-testid="stChatMessage"] {
  border-radius: 12px !important;
  padding: 0.75rem 0.95rem !important;
  margin-bottom: 0.55rem !important;
  border: 1px solid var(--sw-border) !important;
  background: var(--sw-surface) !important;
}

[data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarUser"]) {
  background: var(--sw-surface-alt) !important;
  border-color: var(--sw-border-hover) !important;
}

[data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarAssistant"]) {
  background: var(--sw-surface) !important;
  border-color: var(--sw-border) !important;
  border-left: 3px solid var(--sw-red) !important;
}

/* Main Area Suggestion / Action Buttons */
.main .stButton > button {
  background: var(--sw-surface) !important;
  border: 1px solid var(--sw-border) !important;
  border-radius: 10px !important;
  color: var(--sw-text) !important;
  font-size: 0.84rem !important;
  font-weight: 500 !important;
  padding: 0.55rem 0.85rem !important;
  text-align: left !important;
  transition: border-color 0.15s ease, background-color 0.15s ease !important;
}

.main .stButton > button:hover {
  border-color: var(--sw-red) !important;
  background: var(--sw-surface-alt) !important;
  color: #ffffff !important;
}

/* Prominent Chat Input */
[data-testid="stChatInput"] {
  background: var(--sw-surface) !important;
  border: 1px solid var(--sw-border-hover) !important;
  border-radius: 12px !important;
}

[data-testid="stChatInput"]:focus-within {
  border-color: var(--sw-red) !important;
}

/* Status Chips & Pending Boxes */
.chip {
  display: inline-block;
  padding: 2px 10px;
  border-radius: 999px;
  font-size: 0.74rem;
  border: 1px solid #333;
  color: var(--sw-text);
  margin: 4px 6px 4px 0;
}

.chip.red { border-color: #e53935; color: #ff8a80; }
.chip.green { border-color: #22c55e; color: #86efac; }
.chip.amber { border-color: #f59e0b; color: #fcd34d; }
.chip.purple { border-color: #8b5cf6; color: #c4b5fd; }

.sw-pending-box {
  background: var(--sw-surface);
  border: 1px solid var(--sw-border);
  border-left: 3px solid var(--sw-amber);
  border-radius: 12px;
  padding: 12px 15px;
  margin: 8px 0 12px 0;
  font-size: 0.86rem;
  color: var(--sw-text);
}

.sw-pending-box strong { color: #fcd34d; }

.sw-card-box {
  background: var(--sw-surface);
  border: 1px solid var(--sw-border);
  border-radius: 14px;
  padding: 15px 17px;
  margin-bottom: 12px;
}

.sw-card-box h4 {
  margin: 0 0 5px 0;
  font-size: 0.96rem;
  font-weight: 700;
  color: var(--sw-text);
}

.sw-card-box p {
  margin: 0;
  font-size: 0.83rem;
  color: var(--sw-text-muted);
}

/* DataFrames & Containers */
[data-testid="stDataFrame"] {
  border: 1px solid var(--sw-border) !important;
  border-radius: 12px !important;
  overflow: hidden;
}

[data-testid="stVerticalBlockBorderWrapper"] {
  border-color: var(--sw-border) !important;
  border-radius: 13px !important;
}

/* Responsive adjustments for ordinary laptop resolutions */
@media (max-width: 1366px) {
  .block-container { padding: 0.95rem 1.35rem 1.8rem 1.35rem !important; }
  .kv { font-size: 1.24rem; }
  .sw-header { padding: 12px 16px; }
}
</style>
"""
st.markdown(CSS, unsafe_allow_html=True)

GROUP = {
    "llm_generate": "LLM",
    "escalation_llm": "LLM",
    "embed_query": "Retrieval",
    "vector_search": "Retrieval",
    "rerank": "Retrieval",
    "cache_lookup": "Retrieval",
    "guard_in": "Guard and memory",
    "memory_update": "Guard and memory",
}
COLORS = {
    "LLM": "#e53935",
    "Retrieval": "#f59e0b",
    "Guard and memory": "#8b5cf6",
    "Other": "#9a9aa6",
}
TIER = {
    "rule": ("Rule engine · 0 model calls", "green"),
    "cache": ("Semantic cache hit", "green"),
    "small": ("Local small model", "amber"),
    "large": ("Local large model", "red"),
    "large(escalated)": ("Escalated to large model", "red"),
}
DEMO_PROMPTS = [
    "What's my daily meal limit?",
    "Grade 3, Tier 1.",
    "How much can I claim for food per day as Grade 3 in a Tier 1 city?",
    "Same question, but I'm Grade 5.",
]
ROLES = ["employee", "manager", "hr"]
TENANTS = ["northwind", "acme"]
PIPELINES = ("ALL", "B0", "C1", "C2", "C3", "C4")


def fmt(x):
    return f"${x:.6f}"


def esc(text):
    return html.escape(str(text))


def card(label, value, sub=""):
    sub_html = f'<div class="ks">{esc(sub)}</div>' if sub else ""
    return (
        f'<div class="kpi"><div class="kl">{esc(label)}</div>'
        f'<div class="kv">{esc(value)}</div>{sub_html}</div>'
    )


def section_header(eyebrow, title, desc="", badge_html=""):
    st.markdown(
        f'<div class="sw-sec-head">'
        f'<div><div class="sw-eyebrow">{esc(eyebrow)}</div>'
        f'<div class="sw-sec-title">{esc(title)}</div>'
        f'{"<div class=sw-sec-desc>" + esc(desc) + "</div>" if desc else ""}</div>'
        f'<div>{badge_html}</div></div>',
        unsafe_allow_html=True,
    )


def pending_box(title, detail):
    st.markdown(
        f'<div class="sw-pending-box"><strong>Pending · {esc(title)}</strong><br>{esc(detail)}</div>',
        unsafe_allow_html=True,
    )


def read_json(path: Path):
    """Safely load JSON from path, returning (data, status_reason)."""
    if not path.exists():
        return None, "missing"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data, None
    except Exception as exc:
        return None, f"invalid JSON ({exc})"



def conversation_param_support():
    """Check whether Conversation.__init__ accepts role and tenant."""
    sig = inspect.signature(Conversation.__init__)
    params = sig.parameters
    has_varkw = any(
        p.kind == inspect.Parameter.VAR_KEYWORD
        for p in params.values()
    )

    tenant_key = (
        "tenant_id" if "tenant_id" in params
        else "tenant" if "tenant" in params
        else "tenant_id" if has_varkw
        else None
    )

    return ("role" in params or has_varkw), tenant_key


def make_conversation(conv_id, role, tenant):
    """Instantiate Conversation with role/tenant when supported."""
    supports_role, tenant_key = conversation_param_support()
    kwargs = {}

    if supports_role:
        kwargs["role"] = role

    if tenant_key:
        kwargs[tenant_key] = tenant

    return Conversation(conv_id, **kwargs)



def current_context():
    return (
        st.session_state.get("ui_role", ROLES[0]),
        st.session_state.get("ui_tenant", TENANTS[0]),
    )


def reset_conversations(role, tenant):
    """Reset all active conversations cleanly while keeping cache and ledger."""
    for n in PIPELINES:
        s = st.session_state.get(f"S_{n}")
        if s:
            s.update(
                conv=make_conversation(uuid.uuid4().hex[:6], role, tenant),
                log=[],
                last=None,
                cum=[],
            )


def get_state(name):
    key = f"S_{name}"
    role, tenant = current_context()
    if key not in st.session_state:
        st.session_state[key] = dict(
            pipe=build_pipeline(name, f"live-{name}-{uuid.uuid4().hex[:6]}"),
            conv=make_conversation(uuid.uuid4().hex[:6], role, tenant),
            log=[],
            last=None,
            cum=[],
        )
    return st.session_state[key]


def run_turn(name, prompt):
    s = get_state(name)
    L = s["pipe"].L
    n0 = len(L.rows)
    res = s["pipe"].turn(s["conv"], prompt)
    stages = {}
    for r in L.rows[n0:]:
        stages[r["stage"]] = stages.get(r["stage"], 0.0) + r["cost_usd"]
    conv_total = sum(r["cost_usd"] for r in L.rows if r["conv_id"] == s["conv"].id)
    s["log"] += [("user", prompt, None), ("assistant", res.text, res)]
    s["cum"].append(conv_total)
    s["last"] = dict(res=res, stages=stages, conv_total=conv_total)


def stage_chart(stages):
    df = pd.DataFrame([
        {"stage": k, "cost": v, "group": GROUP.get(k, "Other")}
        for k, v in stages.items()
    ])
    if df.empty:
        return None
    return (
        alt.Chart(df)
        .mark_bar(cornerRadiusEnd=4, height=18)
        .encode(
            x=alt.X("cost:Q", title="USD this turn", axis=alt.Axis(labelColor="#9a9aa6", titleColor="#9a9aa6", gridColor="#26262f")),
            y=alt.Y("stage:N", sort="-x", title=None, axis=alt.Axis(labelColor="#f3f3f5")),
            color=alt.Color(
                "group:N",
                scale=alt.Scale(domain=list(COLORS), range=list(COLORS.values())),
                legend=alt.Legend(orient="top", title=None, labelColor="#9a9aa6"),
            ),
            tooltip=["stage", "group", alt.Tooltip("cost:Q", format=".8f")],
        )
        .configure_view(strokeWidth=0, fill="transparent")
        .configure(background="transparent")
        .properties(height=max(125, 30 * len(df)))
    )


def render_empty_welcome(prefix_key, show_suggestions=True):
    st.markdown(
        '<div class="sw-welcome">'
        '<h3>Ready to trace reimbursement policy costs in real time</h3>'
        '<p>Ask a multi-turn policy question below or launch one of the curated prompts. '
        'Every turn records exact stage costs across guardrails, slot memory, semantic cache, retrieval, and local LLM tiers.</p>'
        '<div class="sw-welcome-tags">'
        '<span class="chip green">Slot-gated semantic cache</span>'
        '<span class="chip amber">Adaptive retrieval</span>'
        '<span class="chip purple">Rule-based clarification</span>'
        '<span class="chip red">Small → Large cascade</span>'
        '</div></div>',
        unsafe_allow_html=True,
    )
    if show_suggestions:
        st.caption("Suggested questions (click to run immediately):")
        cols = st.columns(2)
        for i, p in enumerate(DEMO_PROMPTS):
            with cols[i % 2]:
                if st.button(f"{i + 1}. {p}", key=f"{prefix_key}_{i}", width="stretch"):
                    st.session_state["queued"] = p
                    st.rerun()


def panel(name, height=360, show_empty_suggestions=True):
    s = get_state(name)
    desc = (
        "Baseline · large model every turn, no cache" if name == "B0"
        else "Optimized · cache, adaptive RAG, slot memory & cascade" if name == "ALL"
        else f"Ablation config · {name}"
    )
    turns_done = len(s["cum"])
    st.markdown(
        f'<div class="sw-panel-head">'
        f'<div><div class="sw-panel-title">{esc(name)}</div>'
        f'<div class="sw-panel-sub">{esc(desc)}</div></div>'
        f'<span class="sw-pill muted">{turns_done} turn(s)</span>'
        f'</div>',
        unsafe_allow_html=True,
    )

    if not s["log"]:
        render_empty_welcome(f"empty_{name}", show_suggestions=show_empty_suggestions)
    else:
        box = st.container(height=height)
        with box:
            for m_role, text, _ in s["log"]:
                st.chat_message(m_role).write(text)

    last = s["last"]
    if last:
        res = last["res"]
        label, color = TIER.get(res.tier, (res.tier, "amber"))
        c = st.columns(4)
        c[0].markdown(card("This turn", fmt(res.cost_usd)), unsafe_allow_html=True)
        c[1].markdown(card("Conversation", fmt(last["conv_total"])), unsafe_allow_html=True)
        c[2].markdown(card("Latency", f"{res.latency_s:.2f}s"), unsafe_allow_html=True)
        c[3].markdown(card("Behavior", res.behavior), unsafe_allow_html=True)
        st.markdown(
            f'<span class="chip {color}">{esc(label)}</span>'
            f'<span class="chip">cache hit: {esc(res.cache_hit)}</span>'
            f'<span class="chip">cited: {esc(", ".join(res.chunk_ids) or "none")}</span>',
            unsafe_allow_html=True,
        )
        ch = stage_chart(last["stages"])
        if ch is not None:
            with st.expander("Stage-level cost breakdown", expanded=True):
                st.altair_chart(ch, width="stretch")


def _sanitize_df(rows):
    """Convert nested lists/dicts inside row dicts to readable strings for st.dataframe."""
    clean = []
    for row in rows:
        if isinstance(row, dict):
            clean.append({
                k: (", ".join(str(x) for x in v) if isinstance(v, list)
                    else json.dumps(v) if isinstance(v, dict) else v)
                for k, v in row.items()
            })
        else:
            clean.append({"item": str(row)})
    return pd.DataFrame(clean)


def _metric_mean(entry):
    if isinstance(entry, (list, tuple)) and entry:
        return entry[0]
    if isinstance(entry, dict):
        return entry.get("mean", entry.get("value"))
    if isinstance(entry, (int, float)):
        return entry
    return None


def _metric_std(entry):
    if isinstance(entry, (list, tuple)) and len(entry) > 1:
        return entry[1]
    if isinstance(entry, dict):
        return entry.get("std")
    return None


def _metric_ci95(entry):
    if isinstance(entry, dict):
        ci = entry.get("ci95") or entry.get("ci_95")
        if isinstance(ci, (list, tuple)) and len(ci) >= 2:
            return ci[0], ci[1]
        if "ci_low" in entry and "ci_high" in entry:
            return entry["ci_low"], entry["ci_high"]
    if isinstance(entry, (list, tuple)) and len(entry) >= 4:
        return entry[2], entry[3]
    return None


def _format_metric(entry, is_cost=False):
    mean = _metric_mean(entry)
    if mean is None:
        return "n/a"
    std = _metric_std(entry)
    ci = _metric_ci95(entry)
    prec = 6 if is_cost else 3
    base = f"{mean:.{prec}f}"
    if std is not None and not is_cost:
        base += f" ± {std:.{prec}f}"
    if ci is not None and ci[0] is not None and ci[1] is not None:
        base += f" [95% CI: {ci[0]:.{prec}f}, {ci[1]:.{prec}f}]"
    return base


def _usable_payload(data):
    return isinstance(data, dict) and bool(data) and data.get("status") != "pending"


def _load_v2_artifact(filename, result_key):
    """Prefer local runs/v2 output, then use the tracked landing results snapshot."""
    rel = Path("runs") / "v2" / filename
    data, err = read_json(ROOT / rel)
    if _usable_payload(data):
        return data, str(rel).replace("\\", "/"), None

    landing_path = ROOT / "app" / "landing" / "results.json"
    landing, landing_err = read_json(landing_path)
    v2 = landing.get("v2", {}) if isinstance(landing, dict) else {}
    fallback = v2.get(result_key) if isinstance(v2, dict) else None
    if _usable_payload(fallback):
        return fallback, "app/landing/results.json", None

    if err not in (None, "missing"):
        return None, str(rel).replace("\\", "/"), err
    if landing_err not in (None, "missing"):
        return None, "app/landing/results.json", landing_err
    return None, str(rel).replace("\\", "/"), "missing"


def _load_calc_baseline():
    """Load held-out baseline, including tracked v2 results on a clean clone."""
    data, source, err = _load_v2_artifact("summary_heldout.json", "summary_heldout")
    if data is not None:
        return source, data, None

    rel = Path("runs") / "summary_heldout.json"
    fallback, fallback_err = read_json(ROOT / rel)
    if _usable_payload(fallback):
        return str(rel).replace("\\", "/"), fallback, None
    if fallback_err not in (None, "missing"):
        return str(rel).replace("\\", "/"), None, fallback_err
    return None, None, err or "missing"

def _call_with_signature(fn, candidates):
    """Invoke fn using only the keyword parameters it accepts."""
    sig = inspect.signature(fn)
    params = sig.parameters
    has_varkw = any(p.kind == inspect.Parameter.VAR_KEYWORD for p in params.values())
    if has_varkw:
        kwargs = {k: v for k, v in candidates.items() if v is not None}
    else:
        kwargs = {k: v for k, v in candidates.items() if k in params and v is not None}
    return fn(**kwargs)


# ---------------------------------------------------------------- sidebar
with st.sidebar:
    st.markdown(
        '<div class="sw-sb-brand">'
        '<div class="sw-sb-logo">SW</div>'
        '<div><div class="sw-sb-title">Scope<span>Wise</span></div>'
        '<div class="sw-sb-sub">Control Console</div></div>'
        '</div>',
        unsafe_allow_html=True,
    )

    st.markdown('<div class="sw-sb-group">Execution Mode</div>', unsafe_allow_html=True)
    compare = st.toggle("Compare mode (B0 vs ALL)", value=False)
    cfg_name = st.selectbox(
        "Pipeline",
        ["ALL", "B0", "C1", "C2", "C3", "C4"],
        disabled=compare,
        help="B0 = unoptimized baseline, ALL = every optimization on",
    )

    st.markdown('<div class="sw-sb-group">Context Scope</div>', unsafe_allow_html=True)
    sc1, sc2 = st.columns(2)
    with sc1:
        role = st.selectbox("Role", ROLES, key="ui_role", help="Employee role scope for policy answers")
    with sc2:
        tenant = st.selectbox("Tenant", TENANTS, key="ui_tenant", help="Organization tenant scope")

    prev_role = st.session_state.get("_active_role")
    prev_tenant = st.session_state.get("_active_tenant")
    if prev_role is None or prev_tenant is None:
        st.session_state["_active_role"] = role
        st.session_state["_active_tenant"] = tenant
    elif prev_role != role or prev_tenant != tenant:
        st.session_state["_active_role"] = role
        st.session_state["_active_tenant"] = tenant
        reset_conversations(role, tenant)

    supports_role, tenant_key = conversation_param_support()
    if supports_role and tenant_key:
        st.markdown(
            f'<div class="sw-sb-note"><strong>Scope active:</strong> <code>{esc(role)}</code> @ <code>{esc(tenant)}</code></div>',
            unsafe_allow_html=True,
        )
    else:
        st.markdown(
            f'<div class="sw-sb-note"><strong>UI scope:</strong> <code>{esc(role)}</code> @ <code>{esc(tenant)}</code><br>'
            f'Backend <code>Conversation</code> accepts <code>conv_id</code> only.</div>',
            unsafe_allow_html=True,
        )

    st.markdown('<div class="sw-sb-group">Demo Prompts</div>', unsafe_allow_html=True)
    for i, p in enumerate(DEMO_PROMPTS):
        if st.button(f"{i + 1}. {p}", key=f"demo{i}", width="stretch"):
            st.session_state["queued"] = p

    st.markdown('<div class="sw-sb-group">Session</div>', unsafe_allow_html=True)
    if st.button("New conversation (keeps cache and ledger)", width="stretch"):
        reset_conversations(role, tenant)
        st.rerun()
    if st.button("Reset everything (clears cache and ledger)", width="stretch"):
        for k in [k for k in st.session_state if k.startswith("S_")]:
            del st.session_state[k]
        st.rerun()

    try:
        t = config.load("models")["tiers"]
        st.markdown(
            f'<div class="sw-sb-note"><strong>Local Models (Ollama)</strong><br>'
            f'small: <code>{esc(t["small"]["id"])}</code><br>'
            f'large: <code>{esc(t["large"]["id"])}</code></div>',
            unsafe_allow_html=True,
        )
    except Exception:
        pass

# ---------------------------------------------------------------- top brand header
mode_pill = (
    '<span class="sw-pill red"><span class="sw-dot"></span>Compare · B0 vs ALL</span>'
    if compare
    else f'<span class="sw-pill muted"><span class="sw-dot"></span>Pipeline · {esc(cfg_name)}</span>'
)
scope_pill = f'<span class="sw-pill muted"><span class="sw-dot"></span>{esc(role)} · {esc(tenant)}</span>'
env_pill = (
    '<span class="sw-pill warn">PREVIEW MODE · stand-in models &amp; fake numbers</span>'
    if PREVIEW
    else (
        '<span class="sw-pill amber">DEV ASSUMPTIONS · placeholder costs</span>'
        if os.environ.get("GALENT_ASSUMPTIONS")
        else '<span class="sw-pill green"><span class="sw-dot"></span>Local Method A Accounting</span>'
    )
)

st.markdown(
    f'<div class="sw-header">'
    f'  <div class="sw-brand">'
    f'    <div>'
    f'      <h1>Scope<span>Wise</span></h1>'
    f'      <p class="sw-tagline">An HR assistant that counts its own cost.</p>'
    f'    </div>'
    f'  </div>'
    f'  <div class="sw-status-row">{mode_pill}{scope_pill}{env_pill}</div>'
    f'</div>',
    unsafe_allow_html=True,
)

# ---------------------------------------------------------------- input
queued = st.session_state.pop("queued", None)
typed = st.chat_input("Ask about reimbursement policy, e.g. 'What is my daily meal limit?'")
prompt = queued or typed
names = ["B0", "ALL"] if compare else [cfg_name]
if prompt:
    try:
        with st.spinner("Running pipeline" + (" (B0 + ALL)" if compare else "")):
            for n in names:
                run_turn(n, prompt)
    except RuntimeError as e:
        st.error(str(e))

tab_demo, tab_calc, tab_doc, tab_res, tab_how = st.tabs(
    ["Live Demo", "What-If Calculator", "Policy Doctor", "Results", "How It Works"]
)

# ---------------------------------------------------------------- live demo
with tab_demo:
    section_header(
        "Interactive Workspace",
        "Live Policy Assistant",
        "Inspect multi-turn policy answers, semantic cache hits, and stage-by-stage USD ledger costs.",
        badge_html=f'<span class="chip">role: {esc(role)}</span><span class="chip">tenant: {esc(tenant)}</span>',
    )
    if compare:
        sb, sa = get_state("B0")["last"], get_state("ALL")["last"]
        if sb and sa and sb["res"].cost_usd > 0:
            d = 1 - sa["res"].cost_usd / sb["res"].cost_usd
            st.markdown(
                f'<div style="margin-bottom:10px">'
                f'<span class="chip green">This turn: ALL cost {d * 100:.0f}% less than B0</span>'
                f'<span class="chip">single turn only · not an average</span>'
                f'</div>',
                unsafe_allow_html=True,
            )
        a, b = st.columns(2, gap="medium")
        with a:
            panel("B0", height=340, show_empty_suggestions=True)
        with b:
            panel("ALL", height=340, show_empty_suggestions=False)
        cb, ca = get_state("B0")["cum"], get_state("ALL")["cum"]
        if cb and ca:
            n = min(len(cb), len(ca))
            st.markdown("**Cumulative Conversation Cost (USD)**")
            st.line_chart(
                pd.DataFrame({"B0": cb[:n], "ALL": ca[:n]}, index=range(1, n + 1)),
                y_label="Cumulative USD",
                x_label="Turn",
            )
    else:
        panel(cfg_name, height=380, show_empty_suggestions=True)

# ---------------------------------------------------------------- what-if calculator
with tab_calc:
    baseline_src, baseline_data, baseline_err = _load_calc_baseline()

    calc_badge = (
        f'<span class="chip green">Baseline: {esc(baseline_src)}</span>'
        if baseline_data is not None
        else '<span class="chip amber">Status: Pending</span>'
    )

    section_header(
        "Scale Projection",
        "What-If Cost Calculator",
        "Project monthly costs using measured B0 and ALL evaluation costs, "
        "with adjustable workforce and traffic assumptions.",
        badge_html=calc_badge,
    )

    left_col, right_col = st.columns([1, 1.35], gap="large")

    with left_col:
        st.markdown(
            '<div class="sw-card-box"><h4>Workload Parameters</h4>'
            '<p>Adjust deployment assumptions. Baseline unit costs come from evaluation results.</p></div>',
            unsafe_allow_html=True,
        )

        employees = st.slider(
            "Employees", min_value=250, max_value=25000,
            value=1000, step=250
        )
        convs_per_emp = st.slider(
            "Conversations per employee per month",
            min_value=1, max_value=10, value=2, step=1
        )
        repeat_pct = st.slider(
            "Repeat-query fraction (%)",
            min_value=0, max_value=100, value=0, step=5
        )
        cache_hit_cost = st.number_input(
            "Assumed cache-hit cost per conversation (USD)",
            min_value=0.0, max_value=1.0,
            value=0.0, step=0.000001, format="%.6f"
        )
        assumptions = config.load("assumptions")
        monthly_infra = st.number_input(
            "Monthly infrastructure cost (USD)",
            min_value=0.0, max_value=100000.0,
            value=float(assumptions.get("monthly_infra_usd", 0)),
            step=10.0
        )

        st.caption(
            "Cache-hit cost is a scenario assumption, not a measured value. "
            "Human-handoff costs are not included because the backend does not "
            "currently expose a measured handoff-cost model."
        )

    with right_col:
        if whatif_mod is None:
            pending_box(
                "What-If Calculator Dependencies Missing",
                f"Could not import galent.whatif: {esc(WHATIF_IMPORT_ERROR or 'unknown error')}"
            )
        elif baseline_data is None:
            pending_box(
                "Measured Baseline Pending",
                "Waiting for runs/v2/summary_heldout.json or runs/summary_heldout.json. "
                "No placeholder savings are displayed."
            )
            p1, p2 = st.columns(2)
            p1.markdown(
                card("Monthly conversations", f"{employees * convs_per_emp:,}",
                     "Selected workload volume"),
                unsafe_allow_html=True
            )
            p2.markdown(
                card("B0 monthly cost", "Pending", "Requires measured evaluation"),
                unsafe_allow_html=True
            )
            p3, p4 = st.columns(2)
            p3.markdown(
                card("ALL monthly cost", "Pending", "Requires measured evaluation"),
                unsafe_allow_html=True
            )
            p4.markdown(
                card("Estimated monthly savings", "Pending",
                     "Requires measured evaluation"),
                unsafe_allow_html=True
            )
            if baseline_err and baseline_err != "missing":
                st.caption(f"Baseline loading detail: {baseline_err}")
        else:
            cf = baseline_data.get("configs", {})
            b0_cost = _metric_mean(cf.get("B0", {}).get("cost_per_conv"))
            all_cost = _metric_mean(cf.get("ALL", {}).get("cost_per_conv"))

            if b0_cost is None or all_cost is None:
                pending_box(
                    "Evaluation Costs Incomplete",
                    "Both B0 and ALL must have a valid cost_per_conv measurement."
                )
            else:
                try:
                    projection = whatif_mod.project_monthly(
                        baseline_cost_per_conv=float(b0_cost),
                        optimized_cost_per_conv=float(all_cost),
                        employees=employees,
                        convs_per_employee_month=convs_per_emp,
                        monthly_infra_usd=monthly_infra,
                        repeat_fraction=repeat_pct / 100.0,
                        cache_hit_cost_per_conv=cache_hit_cost,
                    )

                    k1, k2 = st.columns(2)
                    k1.markdown(
                        card(
                            "Monthly conversations",
                            f"{int(projection['monthly_convs']):,}",
                            f"Source: {esc(baseline_src)}"
                        ),
                        unsafe_allow_html=True
                    )
                    k2.markdown(
                        card(
                            "B0 monthly cost",
                            f"${projection['baseline_monthly_usd']:,.2f}"
                        ),
                        unsafe_allow_html=True
                    )
                    k3, k4 = st.columns(2)
                    k3.markdown(
                        card(
                            "ALL monthly cost",
                            f"${projection['optimized_monthly_usd']:,.2f}"
                        ),
                        unsafe_allow_html=True
                    )
                    k4.markdown(
                        card(
                            "Monthly savings",
                            f"${projection['savings_usd']:,.2f}",
                            f"{projection['savings_pct']:.1f}% reduction"
                        ),
                        unsafe_allow_html=True
                    )

                    st.markdown("**Scale Ladder**")
                    ladder_rows = []
                    for size in (250, 500, 1000, 2500, 5000, 10000):
                        row = whatif_mod.project_monthly(
                            baseline_cost_per_conv=float(b0_cost),
                            optimized_cost_per_conv=float(all_cost),
                            employees=size,
                            convs_per_employee_month=convs_per_emp,
                            monthly_infra_usd=monthly_infra,
                            repeat_fraction=repeat_pct / 100.0,
                            cache_hit_cost_per_conv=cache_hit_cost,
                        )
                        ladder_rows.append({
                            "Employees": size,
                            "Monthly conversations": row["monthly_convs"],
                            "B0 monthly USD": row["baseline_monthly_usd"],
                            "ALL monthly USD": row["optimized_monthly_usd"],
                            "Savings USD": row["savings_usd"],
                            "Savings %": row["savings_pct"],
                        })
                    st.dataframe(
                        pd.DataFrame(ladder_rows).set_index("Employees"),
                        width="stretch"
                    )
                except Exception as exc:
                    pending_box(
                        "Calculator Could Not Complete",
                        f"{type(exc).__name__}: {esc(str(exc))}"
                    )


# ---------------------------------------------------------------- policy doctor
with tab_doc:
    policy_data, policy_src, policy_err = _load_v2_artifact(
        "policy_doctor.json", "policy_doctor"
    )
    section_header(
        "Corpus & Runtime Diagnostics",
        "Policy Doctor",
        "Static policy checks plus the frozen Round 2 planted-conflict and runtime hotspot report.",
        badge_html=(
            f'<span class="chip green">Loaded from {esc(policy_src)}</span>'
            if policy_data else '<span class="chip amber">Status: Pending</span>'
        ),
    )

    conflicts, gaps = [], []
    if find_numeric_conflicts is not None and find_gap_patterns is not None:
        try:
            policy_dir = ROOT / "data" / "policies_v2"
            slots_path = ROOT / "configs" / "slots.yaml"
            conflicts = find_numeric_conflicts(policy_dir)
            gaps = find_gap_patterns(policy_dir, slots_path)
        except Exception as exc:
            st.caption(f"Live static checks unavailable: {type(exc).__name__}: {exc}")
    else:
        st.caption(
            "Live static checks unavailable: "
            + (POLICY_DOCTOR_IMPORT_ERROR or "diagnostic dependency missing")
        )

    d1, d2 = st.columns(2)
    d1.markdown(
        card("Candidate numeric conflicts", str(len(conflicts)),
             "No conflicts detected" if not conflicts else "Review required"),
        unsafe_allow_html=True,
    )
    d2.markdown(
        card("Policy gap patterns", str(len(gaps)),
             "No gaps detected" if not gaps else "Review required"),
        unsafe_allow_html=True,
    )

    st.markdown("#### Candidate Numeric Conflicts")
    if conflicts:
        st.dataframe(_sanitize_df(conflicts), width="stretch")
    else:
        st.success("0 numeric conflicts detected in data/policies_v2.")

    st.markdown("#### Policy Gap Audit")
    if gaps:
        st.dataframe(_sanitize_df(gaps), width="stretch")
    else:
        st.success("0 policy gaps detected against configs/slots.yaml.")

    st.markdown("#### Frozen Policy Doctor Evaluation")
    if not policy_data:
        pending_box(
            "Policy Doctor Evaluation",
            "Neither runs/v2/policy_doctor.json nor app/landing/results.json contains a completed report."
            + (f" ({policy_err})" if policy_err and policy_err != "missing" else ""),
        )
    else:
        planted = policy_data.get("planted", {})
        injected = planted.get("injected")
        found = planted.get("found")
        recall = planted.get("recall")
        recall_text = (
            f"{found}/{injected} ({float(recall):.1%})"
            if injected is not None and found is not None and recall is not None
            else "Unavailable"
        )
        st.markdown(
            card("Planted-conflict recall", recall_text,
                 "Measured planted-conflict detection"),
            unsafe_allow_html=True,
        )

        hotspots = policy_data.get("hotspots", {})
        hotspot_rows = []
        for key, label in (
            ("clarified", "Clarification"),
            ("refused", "Refusal"),
            ("failed", "Failure"),
        ):
            items = hotspots.get(key, [])
            if isinstance(items, list):
                hotspot_rows.append({"behavior": label, "count": len(items)})
                with st.expander(f"{label} hotspots ({len(items)})"):
                    if items:
                        st.dataframe(_sanitize_df(items), width="stretch")
                    else:
                        st.caption("No hotspot rows recorded.")
            else:
                hotspot_rows.append({"behavior": label, "count": "Unavailable"})
        st.dataframe(pd.DataFrame(hotspot_rows).set_index("behavior"), width="stretch")

        for key, label in (
            ("numeric_conflicts", "Numeric conflicts in frozen report"),
            ("gap_patterns", "Gap patterns in frozen report"),
        ):
            rows = policy_data.get(key, [])
            st.markdown(f"**{label}:** {len(rows) if isinstance(rows, list) else 'Unavailable'}")
            if isinstance(rows, list) and rows:
                st.dataframe(_sanitize_df(rows), width="stretch")


# ---------------------------------------------------------------- results
def load_summary():
    for split, label in (
        ("heldout", "Held-out (looked at once, repeats shown as mean ± std)"),
        ("dev", "DEV set (used for tuning, not a final result)"),
    ):
        p = ROOT / "runs" / f"summary_{split}.json"
        if p.exists():
            return split, label, json.loads(p.read_text(encoding="utf-8"))
    return None, None, None


def stage_table(split):
    out = {}
    for name in ("B0", "ALL"):
        p = ROOT / "runs" / f"{name}-{split}-r0.csv"
        if p.exists():
            df = pd.read_csv(p)
            n = df["conv_id"].nunique()
            out[name] = df.groupby("stage")["cost_usd"].sum() / n
    return pd.DataFrame(out).fillna(0.0) if out else None


with tab_res:
    split, label, data = load_summary()
    section_header(
        "Evaluation Harness",
        "Round 1 Results",
        "Local compute costed with Method A (electricity + hardware amortization) from runs/summary_*.json.",
        badge_html=(
            f'<span class="chip green">{esc(split)} · {esc(data["repeats"])} repeat(s)</span>'
            if data else '<span class="chip amber">Status: Pending</span>'
        ),
    )
    if not data:
        pending_box(
            "Round 1 Summary Missing",
            "No results yet. Run `python eval/run_eval.py --split dev --configs B0 ALL`, then reload.",
        )
    else:
        st.markdown(f"**{label}**, {data['repeats']} repeat(s)")
        cf = data["configs"]
        if "B0" in cf and "ALL" in cf:
            def m(c, k):
                return cf[c][k][0]
            cols = st.columns(4)
            cols[0].markdown(
                card("Cost / conversation", f"B0 {fmt(m('B0','cost_per_conv'))}", f"ALL {fmt(m('ALL','cost_per_conv'))}"),
                unsafe_allow_html=True,
            )
            cb_, ca_ = m("B0", "cost_per_correct"), m("ALL", "cost_per_correct")
            cols[1].markdown(
                card(
                    "Cost / correct resolution",
                    f"B0 {fmt(cb_) if cb_ is not None else 'n/a'}",
                    f"ALL {fmt(ca_) if ca_ is not None else 'n/a'}",
                ),
                unsafe_allow_html=True,
            )
            cols[2].markdown(
                card("Conversation accuracy", f"B0 {m('B0','conv_acc'):.2f}", f"ALL {m('ALL','conv_acc'):.2f}"),
                unsafe_allow_html=True,
            )
            cols[3].markdown(
                card("Cache hit / escalation", f"{m('ALL','cache_hit_rate'):.2f}", f"escalation {m('ALL','escalation_rate'):.2f}"),
                unsafe_allow_html=True,
            )
        rows = []
        for name, s in cf.items():
            rows.append({
                "config": name,
                **{
                    k: (
                        f"{v[0]:.6f}" if "cost" in k and v[0] is not None
                        else f"{v[0]:.3f} ± {v[1]:.3f}" if v[0] is not None and v[1] is not None
                        else "n/a"
                    )
                    for k, v in s.items() if k not in ("n_conv", "n_turns")
                },
            })
        st.dataframe(pd.DataFrame(rows).set_index("config"), width="stretch")
        g1, g2 = st.columns(2)
        cost_df = pd.DataFrame({"cost_per_conv": {n: s["cost_per_conv"][0] for n, s in cf.items()}})
        acc_df = pd.DataFrame({"conv_acc": {n: s["conv_acc"][0] for n, s in cf.items()}})
        g1.markdown("**Cost per conversation (USD)**")
        g1.bar_chart(cost_df)
        g2.markdown("**Conversation accuracy**")
        g2.bar_chart(acc_df)
        stg = stage_table(split)
        if stg is not None:
            st.markdown("**Serving cost by stage, per conversation (excludes ingestion and infrastructure shares)**")
            st.bar_chart(stg)
        st.caption(
            "Local compute costed with Method A (electricity + hardware amortization). Both model tiers are local. "
            "Numbers come from runs/summary_*.json written by the evaluation harness."
        )

    v2_summary, v2_summary_src, _ = _load_v2_artifact("summary_heldout.json", "summary_heldout")
    v2_stats, v2_stats_src, _ = _load_v2_artifact("stats_report.json", "stats_report")
    v2_handoff, _, _ = _load_v2_artifact("handoff_sensitivity.json", "handoff_sensitivity")
    v2_repeat, _, _ = _load_v2_artifact("repeat_bench.json", "repeat_bench")
    v2_auto, _, _ = _load_v2_artifact("autopilot_dev.json", "autopilot_dev")
    v2_policy, _, _ = _load_v2_artifact("policy_doctor.json", "policy_doctor")
    artifacts = (v2_summary, v2_stats, v2_handoff, v2_repeat, v2_auto, v2_policy)
    v2_present = sum(1 for item in artifacts if item is not None)
    section_header(
        "Round 2 Frozen Benchmark",
        "Second Evaluation — v2-frozen",
        "Loads local runs/v2 outputs first, with the tracked results.json snapshot as a clean-clone fallback.",
        badge_html=f'<span class="chip {"green" if v2_present == 6 else "amber"}">{v2_present}/6 artifacts loaded</span>',
    )

    st.markdown("#### Held-out Summary")
    if not isinstance(v2_summary, dict) or not isinstance(v2_summary.get("configs"), dict):
        pending_box("Held-out Summary", "No completed held-out summary is available.")
    else:
        st.caption(
            f"Source: {esc(v2_summary_src)} · Split: `{esc(v2_summary.get('split', 'heldout'))}` · "
            f"Repeats: {v2_summary.get('repeats', 'n/a')}"
        )
        v2_cf = v2_summary["configs"]
        stat_cf = v2_stats.get("configs", {}) if isinstance(v2_stats, dict) else {}
        kpis = st.columns(4)
        for idx, (name, title) in enumerate((("B0", "Baseline"), ("ALL", "Optimized"))):
            metrics = v2_cf.get(name, {})
            cost = _metric_mean(metrics.get("cost_per_conv"))
            cpc = _metric_mean(metrics.get("cost_per_correct"))
            kpis[idx].markdown(
                card(
                    f"{title} cost / conversation",
                    fmt(cost) if cost is not None else "n/a",
                    f"Cost / correct: {fmt(cpc) if cpc is not None else 'n/a'}",
                ),
                unsafe_allow_html=True,
            )
        for idx, name in enumerate(("B0", "ALL")):
            stats = stat_cf.get(name, {}) if isinstance(stat_cf, dict) else {}
            p50, p95 = stats.get("latency_p50_s"), stats.get("latency_p95_s")
            metrics = v2_cf.get(name, {})
            accuracy = _metric_mean(metrics.get("conv_acc"))
            kpis[idx + 2].markdown(
                card(
                    f"{name} p50 / p95 latency",
                    f"{p50:.2f}s / {p95:.2f}s" if isinstance(p50, (int, float)) and isinstance(p95, (int, float)) else "n/a",
                    f"Conversation accuracy: {accuracy:.3f}" if accuracy is not None else "",
                ),
                unsafe_allow_html=True,
            )

        summary_rows = []
        for name, metrics in v2_cf.items():
            if isinstance(metrics, dict):
                row = {"config": name}
                for key in ("n_conv", "n_turns", "turn_acc", "conv_acc", "cost_per_conv", "cost_per_correct", "latency_s"):
                    if key in metrics:
                        row[key] = _format_metric(metrics[key], is_cost="cost" in key)
                summary_rows.append(row)
        if summary_rows:
            st.dataframe(pd.DataFrame(summary_rows).set_index("config"), width="stretch")

    st.markdown("#### Statistical Report & 95% Paired Bootstrap Intervals")
    if isinstance(v2_stats, dict):
        stat_configs = v2_stats.get("configs", {})
        if isinstance(stat_configs, dict) and stat_configs:
            stat_rows = []
            for name, metrics in stat_configs.items():
                if isinstance(metrics, dict):
                    stat_rows.append({
                        "config": name,
                        "p50_latency_s": metrics.get("latency_p50_s"),
                        "p95_latency_s": metrics.get("latency_p95_s"),
                        "correct": metrics.get("correct"),
                        "total": metrics.get("total"),
                        "cost_per_correct_usd": metrics.get("cost_per_correct_usd"),
                    })
            st.dataframe(pd.DataFrame(stat_rows).set_index("config"), width="stretch")
        bootstrap = v2_stats.get("paired_bootstrap", {})
        if isinstance(bootstrap, dict) and bootstrap:
            boot_rows = []
            for metric, values in bootstrap.items():
                if isinstance(values, dict) and "mean" in values:
                    boot_rows.append({
                        "metric": metric,
                        "mean": values.get("mean"),
                        "ci_low": values.get("ci_lo"),
                        "ci_high": values.get("ci_hi"),
                    })
            if boot_rows:
                st.markdown("**Paired bootstrap (95% CI)**")
                st.dataframe(pd.DataFrame(boot_rows).set_index("metric"), width="stretch")
            st.caption(
                f"Resamples: {bootstrap.get('n_resamples', 'n/a')} · "
                f"Seed: {bootstrap.get('seed', 'n/a')} · "
                f"Confidence level: {float(bootstrap.get('level', 0.95)):.0%}"
            )
    else:
        pending_box("Statistical Report", "No completed stats_report.json or results.json snapshot is available.")

    left, right = st.columns(2, gap="medium")
    with left:
        st.markdown("#### Handoff Sensitivity")
        handoff_rows = v2_handoff.get("rows", []) if isinstance(v2_handoff, dict) else v2_handoff
        if isinstance(handoff_rows, list) and handoff_rows:
            flat = []
            for row in handoff_rows:
                if isinstance(row, dict):
                    flat.append({
                        "handoff_usd": row.get("handoff_usd"),
                        "B0_handoffs": row.get("B0", {}).get("handoffs"),
                        "B0_cost_per_correct_usd": row.get("B0", {}).get("cost_per_correct_usd"),
                        "ALL_handoffs": row.get("ALL", {}).get("handoffs"),
                        "ALL_cost_per_correct_usd": row.get("ALL", {}).get("cost_per_correct_usd"),
                    })
            st.dataframe(pd.DataFrame(flat), hide_index=True, width="stretch")
        else:
            pending_box("Handoff Sensitivity", "No completed handoff sensitivity rows are available.")

    with right:
        st.markdown("#### Repeat-Traffic Benchmark")
        repeat_cfg = v2_repeat.get("configs", {}) if isinstance(v2_repeat, dict) else {}
        if isinstance(repeat_cfg, dict) and repeat_cfg:
            repeat_rows = [{"config": name, **metrics} for name, metrics in repeat_cfg.items() if isinstance(metrics, dict)]
            st.dataframe(pd.DataFrame(repeat_rows).set_index("config"), width="stretch")
        repeat_details = v2_repeat.get("rows", v2_repeat.get("cases", [])) if isinstance(v2_repeat, dict) else []
        if isinstance(repeat_details, list) and repeat_details:
            with st.expander(f"Repeat benchmark cases ({len(repeat_details)})"):
                st.dataframe(_sanitize_df(repeat_details), width="stretch")
        elif not repeat_cfg:
            pending_box("Repeat Benchmark", "No completed repeat benchmark data is available.")

    st.markdown("#### Cost Autopilot — Development Sweep")
    if isinstance(v2_auto, dict):
        chosen = v2_auto.get("chosen", {})
        baseline = v2_auto.get("baseline_dev", {})
        if chosen:
            st.markdown(
                card(
                    "Selected setting",
                    str(chosen.get("name", "Unavailable")),
                    f"Accuracy: {chosen.get('accuracy', 'n/a')} · "
                    f"Cost / conversation: {fmt(chosen.get('cost_per_conv_usd')) if chosen.get('cost_per_conv_usd') is not None else 'n/a'}",
                ),
                unsafe_allow_html=True,
            )
        if baseline:
            n_conv = baseline.get("n_conv", "n/a")
            n_conv = n_conv[0] if isinstance(n_conv, (list, tuple)) and n_conv else n_conv
            base_acc = _metric_mean(baseline.get("conv_acc"))
            base_cost = _metric_mean(baseline.get("cost_per_conv"))
            st.caption(
                f"Dev baseline: {n_conv} conversations · Accuracy: {base_acc if base_acc is not None else 'n/a'} · "
                f"Cost / conversation: {fmt(base_cost) if base_cost is not None else 'n/a'}"
            )
        trials = v2_auto.get("trials", v2_auto.get("sweep", []))
        if isinstance(trials, list) and trials:
            st.dataframe(_sanitize_df(trials), width="stretch")
        else:
            pending_box("Autopilot Trials", "No trial rows are available.")
    else:
        pending_box("Cost Autopilot", "No completed autopilot_dev.json or results.json snapshot is available.")


# ---------------------------------------------------------------- how it works
with tab_how:
    section_header(
        "Architecture",
        "How ScopeWise Controls Cost Without Losing Grounding",
        "Baseline (B0) and Optimized (ALL) share one code path; four modular levers route each query to the cheapest valid stage.",
    )
    st.graphviz_chart("""
    digraph G {
      rankdir=LR;
      bgcolor="transparent";
      node [shape=box, style="rounded,filled", fillcolor="#15151c", color="#3a3a46", fontcolor="#f3f3f5", fontname="Helvetica"];
      edge [color="#9a9aa6", fontcolor="#9a9aa6", fontsize=10];
      msg [label="Employee message"];
      guard [label="Guard + slot memory\\n(0 model calls)"];
      clar [label="Missing grade or tier?\\nrule-based question", fillcolor="#1f2a1f"];
      cache [label="Slot-gated cache", fillcolor="#1f2a1f"];
      rag [label="Adaptive retrieval\\n+ conditional rerank", fillcolor="#2a2410"];
      small [label="Small local model", fillcolor="#2a1414"];
      ok [label="Grounded?", shape=diamond];
      large [label="Large local model\\n(escalation)", fillcolor="#2a1414"];
      ans [label="Answer + ledger row"];
      msg -> guard -> clar;
      guard -> cache [label="slots known"];
      cache -> ans [label="hit"];
      cache -> rag [label="miss"];
      rag -> small -> ok;
      ok -> ans [label="yes"];
      ok -> large [label="no"];
      large -> ans;
    }
    """)
    st.markdown("""
| Lever | What it does | Guard against |
|---|---|---|
| **Slot-gated cache** | Reuses an answer only when category, grade, tier, and policy version match | Wrong-grade or stale answers |
| **Adaptive retrieval** | Uses fewer chunks and skips rerank when the vector match is already clear | Missed policy clauses |
| **Slot + summary memory** | Sends extracted slots and recent turns instead of full history; asks missing slots by rule | Lost slot values |
| **Cascade** | Routes to the small local model first, escalating to large only when ungrounded | Excessive escalations |
""")
