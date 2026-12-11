"""Scoring, experiment runner and metrics. Every cost figure is a sum of ledger rows."""
import json
import statistics as st
from pathlib import Path
from . import config
from .factory import POLICY_DIR, build_pipeline, get_index
from .grounding import norm
from .memory import Conversation


def load_tests(path, split):
    cases = [json.loads(l) for l in Path(path).read_text(encoding="utf-8").splitlines() if l.strip()]
    return cases if split == "all" else [c for c in cases if c["split"] == split]


def score_turn(res, expect):
    """Correct = right behaviour (answer/clarify/refuse/handoff) AND every required fact present
    AND no forbidden text."""
    text = norm(res.text)
    ok = res.behavior == expect["behavior"]
    ok = ok and all(norm(x) in text for x in expect.get("include", []))
    ok = ok and not any(norm(x) in text for x in expect.get("exclude", []))
    return ok


def run_cases(pipe, cases):
    out = []
    for case in cases:
        conv = Conversation(case["id"])
        for i, turn in enumerate(case["turns"]):
            res = pipe.turn(conv, turn["user"])
            out.append(dict(case=case["id"], turn=i, correct=score_turn(res, turn["expect"]),
                            behavior=res.behavior, tier=res.tier, cache_hit=res.cache_hit,
                            cost_usd=res.cost_usd, latency_s=res.latency_s, text=res.text))
    return out


def metrics(ledger, results, ingest_total):
    a = config.load("assumptions")
    n_turns = len(results)
    convs = {}
    for r in results:
        convs.setdefault(r["case"], []).append(r["correct"])
    n_conv, n_correct = len(convs), sum(all(v) for v in convs.values())
    direct = ledger.total()
    ingest_share = ingest_total / config.require(a["ingest_amortize_convs"], "assumptions.yaml:ingest_amortize_convs")
    monthly_convs = (config.require(a["employees"], "assumptions.yaml:employees")
                     * config.require(a["convs_per_employee_month"], "assumptions.yaml:convs_per_employee_month"))
    infra_share = config.require(a["monthly_infra_usd"], "assumptions.yaml:monthly_infra_usd") / monthly_convs
    per_conv = direct / n_conv + ingest_share + infra_share
    stages = [r["stage"] for r in ledger.rows]
    llm_calls = stages.count("llm_generate")
    return dict(
        n_conv=n_conv, n_turns=n_turns,
        turn_acc=sum(r["correct"] for r in results) / n_turns,
        conv_acc=n_correct / n_conv,
        cost_per_conv=per_conv,
        cost_per_correct=(per_conv * n_conv) / n_correct if n_correct else float("inf"),
        cache_hit_rate=sum(r["cache_hit"] for r in results) / n_turns,
        escalation_rate=stages.count("escalation_llm") / llm_calls if llm_calls else 0.0,
        latency_s=sum(r["latency_s"] for r in results) / n_turns,
    )


def run_experiment(cfg, tests_path, split, repeats=1, outdir="runs", max_hosted_calls=None, policy_dir=None):
    """Runs one config `repeats` times. Returns a list of per-repeat metric dicts."""
    pdir = Path(policy_dir) if policy_dir is not None else POLICY_DIR
    Path(outdir).mkdir(parents=True, exist_ok=True)
    cases = load_tests(tests_path, split)
    if not cases:
        raise RuntimeError(f"No test cases for split '{split}'")
    _, _, ingest_ledger = get_index(pdir)
    ingest_total = ingest_ledger.total()
    ingest_ledger.save(Path(outdir) / "ingest.csv")
    name = cfg if isinstance(cfg, str) else cfg.name
    rows = []
    for rep in range(repeats):
        pipe = build_pipeline(cfg, f"{name}-{split}-r{rep}", max_hosted_calls, policy_dir=pdir)
        results = run_cases(pipe, cases)
        pipe.L.save(Path(outdir) / f"{name}-{split}-r{rep}.csv")
        (Path(outdir) / f"{name}-{split}-r{rep}.json").write_text(json.dumps(results, indent=1), encoding="utf-8")
        rows.append(metrics(pipe.L, results, ingest_total))
    return rows


def summarize(rows):
    """mean and std across repeats for each metric."""
    out = {}
    for k in rows[0]:
        vals = [r[k] for r in rows]
        if any(v == float("inf") for v in vals):     # cost/correct is inf when nothing was correct
            out[k] = (float("inf"), 0.0)
            continue
        out[k] = (st.mean(vals), st.pstdev(vals) if len(vals) > 1 else 0.0)
    return out


def markdown_table(summaries):
    head = "| config | turn acc | conv acc | cost/conv (USD) | cost/correct (USD) | cache hit | escalation | latency (s) |\n|---|---|---|---|---|---|---|---|\n"
    lines = []
    for name, s in summaries.items():
        f = lambda k, p=3: f"{s[k][0]:.{p}f} ± {s[k][1]:.{p}f}"
        lines.append(f"| {name} | {f('turn_acc')} | {f('conv_acc')} | {f('cost_per_conv', 6)} | "
                     f"{f('cost_per_correct', 6)} | {f('cache_hit_rate')} | {f('escalation_rate')} | {f('latency_s', 2)} |")
    return head + "\n".join(lines)
