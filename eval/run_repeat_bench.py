"""Repeat-question benchmark comparing B0 vs ALL on seeds, paraphrases, and grade/tier-flip hard negatives.

Usage:
  python eval/run_repeat_bench.py --tests data/tests_repeat.jsonl --policy-dir data/policies_v2 --out runs/v2/repeat_bench.json
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from galent.evalkit import score_turn  # noqa: E402
from galent.factory import build_pipeline  # noqa: E402
from galent.grounding import norm  # noqa: E402
from galent.memory import Conversation  # noqa: E402


def classify_case(case):
    """Classify a repeat-bench case into seed / paraphrase / hard_negative."""
    if case.get("kind"):
        return str(case["kind"])
    expected_hit = case.get("expect_cache_hit")
    if expected_hit is True:
        return "paraphrase"
    has_exclude = bool(case.get("exclude")) or any(
        t.get("expect", {}).get("exclude") for t in case.get("turns", [])
    )
    if expected_hit is False and has_exclude:
        return "hard_negative"
    return "seed"


def _eval_config(cfg_name, cases, policy_dir):
    pipe = build_pipeline(cfg_name, f"{cfg_name}-repeat", policy_dir=Path(policy_dir))
    rows = []
    para_total = para_hits = neg_total = neg_wrong_hits = seed_total = exclude_violations = 0
    hit_costs, miss_costs = [], []

    for case in cases:
        conv = Conversation(case["id"])
        expected_hit = case.get("expect_cache_hit")
        case_kind = classify_case(case)
        for i, turn in enumerate(case["turns"]):
            res = pipe.turn(conv, turn["user"])
            expect = dict(turn.get("expect", {}))
            if case.get("exclude") and "exclude" not in expect:
                expect["exclude"] = case["exclude"]
            excl = expect.get("exclude", [])
            excl_bad = any(norm(x) in norm(res.text) for x in excl)
            if excl_bad:
                exclude_violations += 1
            ok = bool(score_turn(res, expect))

            if case_kind == "paraphrase":
                para_total += 1
                if res.cache_hit:
                    para_hits += 1
            elif case_kind == "hard_negative":
                neg_total += 1
                if res.cache_hit:
                    neg_wrong_hits += 1
            elif case_kind in ("seed", "base"):
                seed_total += 1

            cost_val = float(res.cost_usd)
            if res.cache_hit:
                hit_costs.append(cost_val)
            else:
                miss_costs.append(cost_val)

            rows.append({
                "id": case["id"],
                "turn": i,
                "config": cfg_name,
                "kind": case_kind,
                "type": case_kind,
                "question": turn["user"],
                "expected": list(expect.get("include", [])),
                "exclude": list(excl),
                "reply": res.text,
                "behavior": res.behavior,
                "tier": res.tier,
                "expect_cache_hit": expected_hit,
                "cache_hit": bool(res.cache_hit),
                "exclude_violation": excl_bad,
                "ok": ok,
                "cost_usd": cost_val,
                "latency_s": float(res.latency_s),
                "chunk_ids": list(res.chunk_ids),
            })

    n_cases = len(cases) or 1
    metrics = {
        "paraphrase_hit_rate": (para_hits / para_total) if para_total else 0.0,
        "wrong_hit_rate": (neg_wrong_hits / neg_total) if neg_total else 0.0,
        "exclude_violations": exclude_violations,
        "cost_per_conv_usd": sum(r["cost_usd"] for r in rows) / n_cases,
        "accuracy": sum(1 for r in rows if r["ok"]) / (len(rows) or 1),
        "para_total": para_total,
        "neg_total": neg_total,
        "seed_total": seed_total,
        "avg_hit_cost_usd": (sum(hit_costs) / len(hit_costs)) if hit_costs else None,
        "avg_miss_cost_usd": (sum(miss_costs) / len(miss_costs)) if miss_costs else None,
    }
    return metrics, rows


def _default_policy_dir():
    return "data/policies_v2" if Path("data/policies_v2").is_dir() else "data/policies"


def run_repeat_bench(tests_path="data/tests_repeat.jsonl", out_path="runs/v2/repeat_bench.json", policy_dir=None):
    p = Path(tests_path)
    if not p.exists() and tests_path == "data/tests_repeat.jsonl":
        alt = Path("data/repeat_tests.jsonl")
        if alt.exists():
            p = alt
    pdir = policy_dir if policy_dir is not None else _default_policy_dir()
    cases = [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]

    configs = {}
    all_rows = []
    for cfg in ("B0", "ALL"):
        m, r = _eval_config(cfg, cases, pdir)
        configs[cfg] = m
        all_rows.extend(r)

    payload = {
        "tests": str(p),
        "policy_dir": str(pdir),
        "configs": configs,
        "cases": all_rows,
        "rows": all_rows,
    }
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return payload, out


def main(argv=None):
    ap = argparse.ArgumentParser(description="Run repeat-question cache benchmark (B0 vs ALL).")
    ap.add_argument("--tests", default="data/tests_repeat.jsonl")
    ap.add_argument("--policy-dir", default=None,
                    help="Policy directory (default: data/policies_v2 if it exists, else data/policies).")
    ap.add_argument("--out", default="runs/v2/repeat_bench.json")
    args = ap.parse_args(argv)

    pdir = args.policy_dir if args.policy_dir is not None else _default_policy_dir()
    print(f"using policy_dir: {pdir}")
    payload, out = run_repeat_bench(args.tests, args.out, policy_dir=pdir)
    print(f"wrote {out}")
    for cfg, m in payload["configs"].items():
        print(f"  {cfg}: para_hit={m['paraphrase_hit_rate']:.2f} ({m['para_total']}), "
              f"wrong_hit={m['wrong_hit_rate']:.2f} ({m['neg_total']}), "
              f"excl_viol={m['exclude_violations']}, cost/conv=${m['cost_per_conv_usd']:.6f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
