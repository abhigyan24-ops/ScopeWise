"""Repeat-question benchmark comparing B0 vs ALL on paraphrases and grade/tier-flip hard negatives.

Usage:
  python eval/run_repeat_bench.py --tests data/tests_repeat.jsonl --out runs/v2/repeat_bench.json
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


def _eval_config(cfg_name, cases):
    pipe = build_pipeline(cfg_name, f"{cfg_name}-repeat")
    rows = []
    para_total = para_hits = neg_total = neg_wrong_hits = exclude_violations = 0
    for case in cases:
        conv = Conversation(case["id"])
        expected_hit = case.get("expect_cache_hit")
        case_type = case.get("kind") or case.get("type") or (
            "paraphrase" if expected_hit is True else "hard_negative" if expected_hit is False else "seed"
        )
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
            if case_type == "paraphrase" or expected_hit is True:
                para_total += 1
                if res.cache_hit:
                    para_hits += 1
            elif expected_hit is False and case_type == "hard_negative":
                neg_total += 1
                if res.cache_hit:
                    neg_wrong_hits += 1
            rows.append({
                "id": case["id"],
                "turn": i,
                "config": cfg_name,
                "type": case_type,
                "expect_cache_hit": expected_hit,
                "cache_hit": bool(res.cache_hit),
                "exclude_violation": excl_bad,
                "ok": ok,
                "cost_usd": float(res.cost_usd),
                "latency_s": float(res.latency_s),
            })

    n_cases = len(cases) or 1
    metrics = {
        "paraphrase_hit_rate": (para_hits / para_total) if para_total else 0.0,
        "wrong_hit_rate": (neg_wrong_hits / neg_total) if neg_total else 0.0,
        "exclude_violations": exclude_violations,
        "cost_per_conv_usd": sum(r["cost_usd"] for r in rows) / n_cases,
        "accuracy": sum(1 for r in rows if r["ok"]) / (len(rows) or 1),
    }
    return metrics, rows


def run_repeat_bench(tests_path="data/tests_repeat.jsonl", out_path="runs/v2/repeat_bench.json"):
    p = Path(tests_path)
    if not p.exists() and tests_path == "data/tests_repeat.jsonl":
        alt = Path("data/repeat_tests.jsonl")
        if alt.exists():
            p = alt
    cases = [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]

    configs = {}
    all_rows = []
    for cfg in ("B0", "ALL"):
        m, r = _eval_config(cfg, cases)
        configs[cfg] = m
        all_rows.extend(r)

    payload = {
        "tests": str(p),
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
    ap.add_argument("--out", default="runs/v2/repeat_bench.json")
    args = ap.parse_args(argv)

    payload, out = run_repeat_bench(args.tests, args.out)
    print(f"wrote {out}")
    for cfg, m in payload["configs"].items():
        print(f"  {cfg}: para_hit={m['paraphrase_hit_rate']:.2f}, wrong_hit={m['wrong_hit_rate']:.2f}, "
              f"excl_viol={m['exclude_violations']}, cost/conv=${m['cost_per_conv_usd']:.6f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
