"""Statistical report on existing evaluation runs (read-only on existing CSV/JSON).

Computes p95 latency, 95% cluster-bootstrap confidence intervals across
conversations, and human-handoff sensitivity cost without modifying any
existing Round 1 run files.

Usage:
  python eval/stats_report.py --runs-dir runs --split heldout
  python eval/stats_report.py --runs-dir runs --split heldout --handoff-usd 2.50
"""
import argparse
import json
import random
import sys
from pathlib import Path
import numpy as np


def p95_latency(latencies):
    """Return the 95th percentile latency in seconds (0.0 if empty)."""
    vals = [float(x) for x in latencies if x is not None]
    if not vals:
        return 0.0
    return float(np.percentile(vals, 95))


def bootstrap_ci(values, n_boot=2000, seed=42, alpha=0.05):
    """Return (mean, lo, hi) 100*(1-alpha)% bootstrap CI over values.

    Guarantees lo <= mean <= hi even when all values are identical.
    """
    vals = [float(x) for x in values]
    if not vals:
        return (0.0, 0.0, 0.0)
    mean = sum(vals) / len(vals)
    if len(vals) == 1:
        return (mean, mean, mean)
    rng = random.Random(seed)
    n = len(vals)
    means = []
    for _ in range(n_boot):
        sample = [vals[rng.randrange(n)] for _ in range(n)]
        means.append(sum(sample) / n)
    lo, hi = np.percentile(means, [100 * (alpha / 2), 100 * (1 - alpha / 2)])
    lo = min(float(lo), mean)
    hi = max(float(hi), mean)
    return (mean, lo, hi)


def handoff_extra_cost(rows, handoff_usd):
    """Return extra per-conversation cost (USD) from handoff turns.

    Counts turns where behavior == 'handoff' and divides total handoff cost
    by the number of distinct conversations in `rows`.
    """
    if not rows or handoff_usd <= 0:
        return 0.0
    cases = {r["case"] for r in rows}
    if not cases:
        return 0.0
    handoffs = sum(1 for r in rows if r.get("behavior") == "handoff")
    return (handoffs * float(handoff_usd)) / len(cases)


def _load_repeat_files(runs_dir, config_name, split):
    pattern = f"{config_name}-{split}-r*.json"
    files = sorted(Path(runs_dir).glob(pattern))
    return [(p.name, json.loads(p.read_text(encoding="utf-8"))) for p in files]


def analyze_config(runs_dir, config_name, split, handoff_usd_list, n_boot=2000, seed=42):
    """Compute p95 latency, bootstrap CIs, and handoff cost sensitivity for one config."""
    repeats = _load_repeat_files(runs_dir, config_name, split)
    if not repeats:
        raise FileNotFoundError(f"No files matching {config_name}-{split}-r*.json in {runs_dir}")

    all_rows = [r for _, rows in repeats for r in rows]
    latencies = [r["latency_s"] for r in all_rows]

    # Cluster-level conversation accuracy & cost across repeats:
    # average per-conversation outcomes across repeats so each conversation is 1 cluster.
    conv_correct_by_case = {}
    conv_cost_by_case = {}
    for _, rows in repeats:
        by_case = {}
        for r in rows:
            by_case.setdefault(r["case"], []).append(r)
        for cid, turns in by_case.items():
            conv_correct_by_case.setdefault(cid, []).append(1.0 if all(t["correct"] for t in turns) else 0.0)
            conv_cost_by_case.setdefault(cid, []).append(sum(t["cost_usd"] for t in turns))

    conv_acc_clusters = [sum(v) / len(v) for v in conv_correct_by_case.values()]
    conv_cost_clusters = [sum(v) / len(v) for v in conv_cost_by_case.values()]

    turn_correct = [1.0 if r["correct"] else 0.0 for r in all_rows]
    handoff_turns = sum(1 for r in all_rows if r.get("behavior") == "handoff")
    handoff_sensitivity = {}
    for h_usd in handoff_usd_list:
        extra_per_repeat = [handoff_extra_cost(rows, h_usd) for _, rows in repeats]
        mean_extra = sum(extra_per_repeat) / len(extra_per_repeat)
        base_mean_cost = sum(conv_cost_clusters) / len(conv_cost_clusters) if conv_cost_clusters else 0.0
        handoff_sensitivity[f"{h_usd:.2f}"] = {
            "handoff_usd": float(h_usd),
            "extra_cost_per_conv_usd": mean_extra,
            "total_direct_plus_handoff_per_conv_usd": base_mean_cost + mean_extra,
        }

    return {
        "n_repeats": len(repeats),
        "n_conv": len(conv_correct_by_case),
        "n_turns_total": len(all_rows),
        "p95_latency_s": p95_latency(latencies),
        "mean_latency_s": sum(latencies) / len(latencies) if latencies else 0.0,
        "conv_acc_ci95": list(bootstrap_ci(conv_acc_clusters, n_boot=n_boot, seed=seed)),
        "turn_acc_ci95": list(bootstrap_ci(turn_correct, n_boot=n_boot, seed=seed)),
        "direct_cost_per_conv_ci95": list(bootstrap_ci(conv_cost_clusters, n_boot=n_boot, seed=seed)),
        "handoff_turns_total": handoff_turns,
        "handoff_sensitivity": handoff_sensitivity,
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description="Compute p95 latency, 95% bootstrap CI, and handoff cost sensitivity.")
    ap.add_argument("--runs-dir", default="runs")
    ap.add_argument("--split", default="heldout")
    ap.add_argument("--configs", nargs="+", default=["B0", "ALL"])
    ap.add_argument("--handoff-usd", type=float, nargs="+", default=[0.0, 2.50],
                    help="Handoff cost(s) in USD per handoff turn for sensitivity analysis.")
    ap.add_argument("--n-boot", type=int, default=2000)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--out", default=None, help="Output JSON path (default: <runs-dir>/stats_<split>.json)")
    args = ap.parse_args(argv)

    runs_dir = Path(args.runs_dir)
    out_path = Path(args.out) if args.out else runs_dir / f"stats_{args.split}.json"

    summary_path = runs_dir / f"summary_{args.split}.json"
    summary_ref = json.loads(summary_path.read_text(encoding="utf-8")) if summary_path.exists() else None

    report = {
        "split": args.split,
        "runs_dir": str(runs_dir),
        "n_boot": args.n_boot,
        "seed": args.seed,
        "configs": {},
    }
    for cfg in args.configs:
        report["configs"][cfg] = analyze_config(
            runs_dir, cfg, args.split, args.handoff_usd, n_boot=args.n_boot, seed=args.seed
        )
        if summary_ref and cfg in summary_ref.get("configs", {}):
            report["configs"][cfg]["summary_ref"] = summary_ref["configs"][cfg]

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"wrote {out_path}")
    for cfg, s in report["configs"].items():
        m, lo, hi = s["conv_acc_ci95"]
        print(f"  {cfg}: conv_acc={m:.3f} (95% CI [{lo:.3f}, {hi:.3f}]), "
              f"p95_latency={s['p95_latency_s']:.3f}s, handoffs={s['handoff_turns_total']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
