"""ScopeWise UI.  Real mode:    streamlit run app/streamlit_app.py
                  Preview mode (fake models, FAKE numbers): GALENT_PREVIEW=1 streamlit run app/streamlit_app.py"""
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

st.set_page_config(page_title="ScopeWise", layout="wide")

CSS = """
<style>
.block-container{padding-top:3.2rem;padding-bottom:2rem;max-width:1460px}
section[data-testid="stSidebar"] .block-container{padding-top:1.5rem}
.kpi{background:linear-gradient(145deg,#181822,#121218);border:1px solid #2b2b38;border-radius:14px;padding:14px 16px;box-shadow:0 4px 18px rgba(0,0,0,.25);margin-bottom:8px}
.kl{color:#9a9aa6;font-size:.70rem;letter-spacing:.09em;text-transform:uppercase;font-weight:600}
.kv{font-size:1.38rem;font-weight:750;margin-top:3px;color:#f3f3f5}
.ks{color:#9a9aa6;font-size:.76rem;margin-top:3px}
.chip{display:inline-block;padding:3px 11px;border-radius:999px;font-size:.74rem;font-weight:500;background:#1a1a24;border:1px solid #323242;margin:4px 6px 4px 0}
.chip.red{border-color:#e53935;color:#ff8a80;background:rgba(229,57,53,.10)}
.chip.green{border-color:#22c55e;color:#86efac;background:rgba(34,197,94,.10)}
.chip.amber{border-color:#f59e0b;color:#fcd34d;background:rgba(245,158,11,.10)}
.chip.purple{border-color:#8b5cf6;color:#c4b5fd;background:rgba(139,92,246,.10)}
.ribbon{background:linear-gradient(90deg,#c62828,#e53935);color:#fff;text-align:center;font-weight:700;font-size:.86rem;padding:8px 12px;border-radius:10px;margin-bottom:14px;letter-spacing:.02em}
.hero-wrap{padding:4px 0 10px 0;border-bottom:1px solid #242430;margin-bottom:14px}
.hero{font-size:2.1rem;font-weight:800;margin:0;letter-spacing:-.02em}.hero span{color:#e53935}
.sub{color:#9a9aa6;margin:4px 0 0 0;font-size:.98rem}
.panel-hdr{background:#15151c;border:1px solid #262632;border-radius:12px;padding:10px 14px;margin-bottom:10px}
</style>
"""
st.markdown(CSS, unsafe_allow_html=True)

GROUP = {"llm_generate": "LLM", "escalation_llm": "LLM", "embed_query": "Retrieval", "vector_search": "Retrieval",
         "rerank": "Retrieval", "cache_lookup": "Retrieval", "guard_in": "Guard and memory",
         "memory_update": "Guard and memory"}
COLORS = {"LLM": "#e53935", "Retrieval": "#f59e0b", "Guard and memory": "#8b5cf6"}
TIER = {"rule": ("Rule engine, 0 model calls", "green"), "cache": ("Semantic cache hit", "green"),
        "small": ("Local small model", "amber"), "large": ("Local large model", "red"),
        "large(escalated)": ("Escalated to large model", "red")}
DEMO_PROMPTS = ["What's my daily meal limit?", "Grade 3, Tier 1.",
                "How much can I claim for food per day as Grade 3 in a Tier 1 city?",
                "Same question, but I'm Grade 5."]   # EDIT to match your policies


def fmt(x):
    return f"${x:.6f}"


def card(label, value, sub=""):
    return f'<div class="kpi"><div class="kl">{label}</div><div class="kv">{value}</div><div class="ks">{sub}</div></div>'


def get_state(name):
    key = f"S_{name}"
    if key not in st.session_state:
        st.session_state[key] = dict(pipe=build_pipeline(name, f"live-{name}-{uuid.uuid4().hex[:6]}"),
                                     conv=Conversation(uuid.uuid4().hex[:6]), log=[], last=None, cum=[])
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
    df = pd.DataFrame([{"stage": k, "cost": v, "group": GROUP.get(k, "Other")} for k, v in stages.items()])
    if df.empty:
        return None
    return (alt.Chart(df).mark_bar(cornerRadiusEnd=5).encode(
        x=alt.X("cost:Q", title="USD this turn"),
        y=alt.Y("stage:N", sort="-x", title=None),
        color=alt.Color("group:N", scale=alt.Scale(domain=list(COLORS), range=list(COLORS.values())), legend=alt.Legend(orient="bottom", title=None)),
        tooltip=["stage", "group", alt.Tooltip("cost:Q", format=".8f")]
    ).properties(height=max(140, 34 * len(df))).configure(background="transparent").configure_axis(gridColor="#262632", labelColor="#d4d4dc", titleColor="#9a9aa6"))


def _render_telemetry(s):
    last = s["last"]
    conv = s["conv"]
    st.markdown(
        f'<span class="chip purple">category: {conv.category or "none"}</span>'
        + "".join(f'<span class="chip purple">{k}: {v}</span>' for k, v in conv.slots.items()),
        unsafe_allow_html=True,
    )
    if last:
        res = last["res"]
        label, color = TIER.get(res.tier, (res.tier, "amber"))
        c1, c2 = st.columns(2)
        c1.markdown(card("This turn", fmt(res.cost_usd)), unsafe_allow_html=True)
        c2.markdown(card("Conversation", fmt(last["conv_total"])), unsafe_allow_html=True)
        c3, c4 = st.columns(2)
        c3.markdown(card("Latency", f"{res.latency_s:.2f}s"), unsafe_allow_html=True)
        c4.markdown(card("Behavior", res.behavior), unsafe_allow_html=True)
        st.markdown(
            f'<span class="chip {color}">{label}</span>'
            f'<span class="chip">cache hit: {res.cache_hit}</span>'
            f'<span class="chip">cited: {", ".join(res.chunk_ids) or "none"}</span>',
            unsafe_allow_html=True,
        )
        ch = stage_chart(last["stages"])
        if ch is not None:
            st.altair_chart(ch, width="stretch")
    else:
        st.info("Send a message or click a Demo script prompt to inspect per-stage costs and slots.")


def panel(name, height=430, split_cols=False):
    s = get_state(name)
    desc = "baseline: large model every turn, no cache" if name == "B0" else "all four optimizations on" if name == "ALL" else "single-lever ablation"
    st.markdown(f'<div class="panel-hdr"><b>{name}</b> &nbsp; <span style="color:#9a9aa6;font-size:.86rem">{desc}</span></div>', unsafe_allow_html=True)
    if split_cols:
        col_chat, col_tel = st.columns([1.35, 1.0], gap="large")
        with col_chat:
            box = st.container(height=height)
            with box:
                if not s["log"]:
                    st.caption("Ask a reimbursement question below, or pick a prompt from the sidebar.")
                for role, text, _ in s["log"]:
                    st.chat_message(role).write(text)
        with col_tel:
            st.markdown("##### Live Cost & Slot Telemetry")
            _render_telemetry(s)
    else:
        box = st.container(height=height)
        with box:
            if not s["log"]:
                st.caption("Send a message, or use the demo prompts in the sidebar.")
            for role, text, _ in s["log"]:
                st.chat_message(role).write(text)
        _render_telemetry(s)


# ---------------------------------------------------------------- sidebar
with st.sidebar:
    st.markdown("### ScopeWise")
    compare = st.toggle("Compare mode (B0 vs ALL)", value=False)
    cfg_name = st.selectbox("Pipeline", ["ALL", "B0", "C1", "C2", "C3", "C4"], disabled=compare,
                            help="B0 = unoptimized baseline, ALL = every optimization on")
    st.markdown("**Demo script**")
    for i, p in enumerate(DEMO_PROMPTS):
        if st.button(f"{i + 1}. {p}", key=f"demo{i}", width="stretch"):
            st.session_state["queued"] = p
    if st.button("New conversation (keeps cache and ledger)", width="stretch"):
        for n in ("B0", "ALL", "C1", "C2", "C3", "C4"):
            s = st.session_state.get(f"S_{n}")
            if s:
                s.update(conv=Conversation(uuid.uuid4().hex[:6]), log=[], last=None, cum=[])
        st.rerun()
    if st.button("Reset everything (clears cache and ledger)", width="stretch"):
        for k in [k for k in st.session_state if k.startswith("S_")]:
            del st.session_state[k]
        st.rerun()
    try:
        t = config.load("models")["tiers"]
        st.caption(f"small: {t['small']['id']}  \nlarge: {t['large']['id']}  \nboth local (Ollama)")
    except Exception:
        pass

if PREVIEW:
    st.markdown('<div class="ribbon">PREVIEW MODE: stand-in models and FAKE numbers. Do not screenshot or record.</div>',
                unsafe_allow_html=True)
if os.environ.get("GALENT_ASSUMPTIONS"):
    st.markdown('<div class="ribbon" style="background:#b45309">DEV-WIRING ASSUMPTIONS in use: costs are placeholders. Do not capture.</div>',
                unsafe_allow_html=True)
st.markdown('<div class="hero-wrap"><p class="hero">Scope<span>Wise</span></p><p class="sub">A reimbursement assistant that counts its own cost.</p></div>',
            unsafe_allow_html=True)

# ---------------------------------------------------------------- input
queued = st.session_state.pop("queued", None)
typed = st.chat_input("Ask about reimbursement, e.g. 'What is my daily meal limit?'")
prompt = queued or typed
names = ["B0", "ALL"] if compare else [cfg_name]
if prompt:
    try:
        with st.spinner("Running pipeline" + (" (both stacks)" if compare else "")):
            for n in names:
                run_turn(n, prompt)
    except RuntimeError as e:
        st.error(str(e))

tab_demo, tab_res, tab_how = st.tabs(["Live demo", "Results", "How it works"])

# ---------------------------------------------------------------- live demo
with tab_demo:
    if compare:
        a, b = st.columns(2)
        with a:
            panel("B0")
        with b:
            panel("ALL")
        sb, sa = get_state("B0")["last"], get_state("ALL")["last"]
        if sb and sa and sb["res"].cost_usd > 0:
            d = 1 - sa["res"].cost_usd / sb["res"].cost_usd
            st.markdown(f'<span class="chip green">This turn: ALL cost {d * 100:.0f}% less than B0</span>'
                        f'<span class="chip">one turn only, not a measured average</span>', unsafe_allow_html=True)
        cb, ca = get_state("B0")["cum"], get_state("ALL")["cum"]
        if cb and ca:
            n = min(len(cb), len(ca))
            st.line_chart(pd.DataFrame({"B0": cb[:n], "ALL": ca[:n]}, index=range(1, n + 1)),
                          y_label="Cumulative USD", x_label="Turn")
    else:
        panel(cfg_name, height=470, split_cols=True)

# ---------------------------------------------------------------- results
def load_summary():
    for split, label in (("heldout", "Held-out (looked at once, repeats shown as mean ± std)"),
                         ("dev", "DEV set (used for tuning, not a final result)")):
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
    if not data:
        st.info("No results yet. Run `python eval/run_eval.py --split dev --configs B0 ALL`, then reload.")
    else:
        st.markdown(f"**{label}**, {data['repeats']} repeat(s)")
        cf = data["configs"]
        if "B0" in cf and "ALL" in cf:
            def m(c, k):
                v = cf[c][k][0]
                return v
            cols = st.columns(4)
            cols[0].markdown(card("Cost / conversation", f"B0 {fmt(m('B0','cost_per_conv'))}",
                                  f"ALL {fmt(m('ALL','cost_per_conv'))}"), unsafe_allow_html=True)
            cb_, ca_ = m("B0", "cost_per_correct"), m("ALL", "cost_per_correct")
            cols[1].markdown(card("Cost / correct resolution",
                                  f"B0 {fmt(cb_) if cb_ is not None else 'n/a'}",
                                  f"ALL {fmt(ca_) if ca_ is not None else 'n/a'}"), unsafe_allow_html=True)
            cols[2].markdown(card("Conversation accuracy", f"B0 {m('B0','conv_acc'):.2f}",
                                  f"ALL {m('ALL','conv_acc'):.2f}"), unsafe_allow_html=True)
            cols[3].markdown(card("Cache hit / escalation", f"{m('ALL','cache_hit_rate'):.2f}",
                                  f"escalation {m('ALL','escalation_rate'):.2f}"), unsafe_allow_html=True)
        rows = []
        for name, s in cf.items():
            rows.append({"config": name, **{k: (f"{v[0]:.6f}" if "cost" in k and v[0] is not None else
                                                 f"{v[0]:.3f} ± {v[1]:.3f}" if v[0] is not None and v[1] is not None else "n/a")
                                             for k, v in s.items() if k not in ("n_conv", "n_turns")}})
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
        st.caption("Local compute costed with Method A (electricity + hardware amortization). Both model tiers are local. "
                   "Numbers come from runs/summary_*.json written by the evaluation harness.")

# ---------------------------------------------------------------- how it works
with tab_how:
    st.graphviz_chart("""
    digraph G { rankdir=LR; bgcolor="transparent"; node [shape=box, style="rounded,filled", fillcolor="#15151c",
      color="#3a3a46", fontcolor="#f3f3f5", fontname="Helvetica"]; edge [color="#9a9aa6"];
      msg [label="Employee message"]; guard [label="Guard + slot memory\\n(0 model calls)"];
      clar [label="Missing grade or tier?\\nrule-based question", fillcolor="#1f2a1f"];
      cache [label="Slot-gated cache", fillcolor="#1f2a1f"]; rag [label="Adaptive retrieval\\n+ conditional rerank", fillcolor="#2a2410"];
      small [label="Small local model", fillcolor="#2a1414"]; ok [label="Grounded?", shape=diamond];
      large [label="Large local model\\n(escalation)", fillcolor="#2a1414"]; ans [label="Answer + ledger row"];
      msg -> guard -> clar; guard -> cache [label="slots known"]; cache -> ans [label="hit"];
      cache -> rag [label="miss"]; rag -> small -> ok; ok -> ans [label="yes"]; ok -> large [label="no"]; large -> ans; }
    """)
    st.markdown("""
| Lever | What it does | Guard against |
|---|---|---|
| Slot-gated cache | reuses an answer only when category, grade, tier and policy version match | wrong-grade answers |
| Adaptive retrieval | fewer chunks and skipped rerank when the match is clear | missed chunks |
| Slot + summary memory | sends slots and the last turns instead of the whole history; asks for missing slots by rule | lost slot values |
| Cascade | small local model first, larger local model only if the answer is not grounded | too many escalations |
""")
