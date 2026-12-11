"""Repeat-question cache benchmark: base + paraphrases (must hit) + grade/tier flips (must miss).

Usage:
  python eval/repeat_test.py
  python eval/repeat_test.py --config ALL --tests data/repeat_tests.jsonl --outdir runs_v2
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from galent.evalkit import score_turn  # noqa: E402
from galent.factory import build_pipeline  # noqa: E402
from galent.memory import Conversation  # noqa: E402


def run_repeat_benchmark(config_name="ALL", tests_path="data/repeat_tests.jsonl", outdir="runs_v2"):
    """Run repeat-question benchmark on a single pipeline instance so cache persists across cases."""
    cases = [json.loads(l) for l in Path(tests_path).read_text(encoding="utf-8").splitlines() if l.strip()]
    pipe = build_pipeline(config_name, f"{config_name}-repeat")
    rows = []
    for case in cases:
        conv = Conversation(case["id"])
        for i, turn in enumerate(case["turns"]):
            res = pipe.turn(conv, turn["user"])
            rows.append({
                "case": case["id"],
                "kind": case.get("kind", "unknown"),
                "turn": i,
                "expect_cache_hit": bool(case.get("expect_cache_hit", False)),
                "cache_hit": bool(res.cache_hit),
                "correct": bool(score_turn(res, turn["expect"])),
                "behavior": res.behavior,
                "tier": res.tier,
                "cost_usd": float(res.cost_usd),
                "latency_s": float(res.latency_s),
                "text": res.text,
            })

    by_kind = {k: [r for r in rows if r["kind"] == k] for k in ("base", "paraphrase", "hard_negative")}
    para = by_kind["paraphrase"]
    neg = by_kind["hard_negative"]
    summary = {
        "config": config_name,
        "tests_path": str(tests_path),
        "n_cases": len(cases),
        "n_correct": sum(1 for r in rows if r["correct"]),
        "accuracy": sum(1 for r in rows if r["correct"]) / len(rows) if rows else 0.0,
        "paraphrase_cache_hits": sum(1 for r in para if r["cache_hit"]),
        "paraphrase_total": len(para),
        "paraphrase_hit_rate": sum(1 for r in para if r["cache_hit"]) / len(para) if para else 0.0,
        "hard_neg_wrong_hits": sum(1 for r in neg if r["cache_hit"]),
        "hard_neg_total": len(neg),
        "hard_neg_wrong_hit_rate": sum(1 for r in neg if r["cache_hit"]) / len(neg) if neg else 0.0,
        "total_cost_usd": sum(r["cost_usd"] for r in rows),
        "mean_latency_s": sum(r["latency_s"] for r in rows) / len(rows) if rows else 0.0,
    }

    out_path = Path(outdir) / "repeat_test.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps({"summary": summary, "rows": rows}, indent=2), encoding="utf-8")
    return summary, rows, out_path


def main(argv=None):
    ap = argparse.ArgumentParser(description="Run repeat-question slot-gated cache benchmark.")
    ap.add_argument("--config", default="ALL")
    ap.add_argument("--tests", default="data/repeat_tests.jsonl")
    ap.add_argument("--outdir", default="runs_v2")
    args = ap.parse_args(argv)

    summary, _, out_path = run_repeat_benchmark(args.config, args.tests, args.outdir)
    print(f"wrote {out_path}")
    print(
        f"accuracy: {summary['n_correct']}/{summary['n_cases']} ({summary['accuracy']:.3f}) | "
        f"paraphrase cache hits: {summary['paraphrase_cache_hits']}/{summary['paraphrase_total']} | "
        f"hard-neg wrong hits: {summary['hard_neg_wrong_hits']}/{summary['hard_neg_total']}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
