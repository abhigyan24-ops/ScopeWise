"""Statistical report on evaluation runs (read-only on existing CSV/JSON).

Computes p50/p95 latency per config and 95% paired cluster-bootstrap CIs
for B0 vs ALL differences in correctness and cost per correct resolution.

Usage:
  python eval/stats_report.py --runs-dir runs --split heldout --out runs/v2/r1_stats_report.json
"""
import argparse
import json
import random
import sys
from pathlib import Path
import numpy as np


def p95_latency(values):
    """Return the 95th percentile latency in seconds (0.0 if empty)."""
    vals = [float(x) for x in values if x is not None]
    if not vals:
        return 0.0
    return float(np.percentile(vals, 95))


def p50_latency(values):
    """Return the 50th percentile (median) latency in seconds (0.0 if empty)."""
    vals = [float(x) for x in values if x is not None]
    if not vals:
        return 0.0
    return float(np.percentile(vals, 50))


def bootstrap_ci(values, n=2000, seed=42, alpha=0.05):
    """Return (mean, lo, hi) 100*(1-alpha)% bootstrap CI over values (deterministic for seed)."""
    vals = [float(x) for x in values]
    if not vals:
        return (0.0, 0.0, 0.0)
    mean = sum(vals) / len(vals)
    if len(vals) == 1:
        return (mean, mean, mean)
    rng = random.Random(seed)
    m = len(vals)
    means = []
    for _ in range(n):
        sample = [vals[rng.randrange(m)] for _ in range(m)]
        means.append(sum(sample) / m)
    lo, hi = np.percentile(means, [100 * (alpha / 2), 100 * (1 - alpha / 2)])
    lo = min(float(lo), mean)
    hi = max(float(hi), mean)
    return (mean, lo, hi)


def _load_repeat_files(runs_dir, config_name, split):
    files = sorted(Path(runs_dir).glob(f"{config_name}-{split}-r*.json"))
    if not files:
        raise FileNotFoundError(f"No files matching {config_name}-{split}-r*.json in {runs_dir}")
    return [json.loads(p.read_text(encoding="utf-8")) for p in files]


def _per_case_stats(repeats):
    """Return per-case (correct_rate, cost_usd) averaged across repeats."""
    by_case_ok = {}
    by_case_cost = {}
    latencies = []
    for rows in repeats:
        by_case = {}
        for r in rows:
            latencies.append(float(r["latency_s"]))
            by_case.setdefault(r["case"], []).append(r)
        for cid, turns in by_case.items():
            by_case_ok.setdefault(cid, []).append(1.0 if all(t["correct"] for t in turns) else 0.0)
            by_case_cost.setdefault(cid, []).append(sum(float(t["cost_usd"]) for t in turns))
    cases = sorted(by_case_ok)
    ok_map = {c: sum(by_case_ok[c]) / len(by_case_ok[c]) for c in cases}
    cost_map = {c: sum(by_case_cost[c]) / len(by_case_cost[c]) for c in cases}
    return ok_map, cost_map, latencies


def _paired_bootstrap_diffs(b0_ok, b0_cost, all_ok, all_cost, n=2000, seed=42):
    """Paired cluster bootstrap (resample conversations) for ALL - B0 differences."""
    cases = sorted(set(b0_ok) & set(all_ok))
    if not cases:
        zero = {"mean": 0.0, "ci_lo": 0.0, "ci_hi": 0.0}
        return zero, zero

    acc_diffs = [all_ok[c] - b0_ok[c] for c in cases]
    acc_mean, acc_lo, acc_hi = bootstrap_ci(acc_diffs, n=n, seed=seed)

    def _cpc(ok_vals, cost_vals):
        tot_ok = sum(ok_vals)
        return (sum(cost_vals) / tot_ok) if tot_ok > 0 else None

    obs_b0 = _cpc([b0_ok[c] for c in cases], [b0_cost[c] for c in cases])
    obs_all = _cpc([all_ok[c] for c in cases], [all_cost[c] for c in cases])
    obs_diff = (obs_all - obs_b0) if (obs_all is not None and obs_b0 is not None) else 0.0

    rng = random.Random(seed)
    m = len(cases)
    boot_diffs = []
    for _ in range(n):
        picks = [cases[rng.randrange(m)] for _ in range(m)]
        b_cpc = _cpc([b0_ok[c] for c in picks], [b0_cost[c] for c in picks])
        a_cpc = _cpc([all_ok[c] for c in picks], [all_cost[c] for c in picks])
        if b_cpc is not None and a_cpc is not None:
            boot_diffs.append(a_cpc - b_cpc)
    if boot_diffs:
        lo, hi = np.percentile(boot_diffs, [2.5, 97.5])
        cpc_res = {"mean": obs_diff, "ci_lo": min(float(lo), obs_diff), "ci_hi": max(float(hi), obs_diff)}
    else:
        cpc_res = {"mean": obs_diff, "ci_lo": obs_diff, "ci_hi": obs_diff}
    return cpc_res, {"mean": acc_mean, "ci_lo": acc_lo, "ci_hi": acc_hi}


def build_stats_report(runs_dir, split="heldout", n_boot=2000, seed=42):
    b0_reps = _load_repeat_files(runs_dir, "B0", split)
    all_reps = _load_repeat_files(runs_dir, "ALL", split)

    b0_ok, b0_cost, b0_lat = _per_case_stats(b0_reps)
    all_ok, all_cost, all_lat = _per_case_stats(all_reps)

    def _cfg_entry(ok_map, cost_map, lats):
        total = len(ok_map)
        correct = sum(ok_map.values())
        tot_cost = sum(cost_map.values())
        return {
            "latency_p50_s": p50_latency(lats),
            "latency_p95_s": p95_latency(lats),
            "correct": round(correct, 4),
            "total": total,
            "cost_per_correct_usd": (tot_cost / correct) if correct > 0 else None,
        }

    cpc_diff, acc_diff = _paired_bootstrap_diffs(b0_ok, b0_cost, all_ok, all_cost, n=n_boot, seed=seed)
    return {
        "split": split,
        "n_conversations": len(b0_ok),
        "configs": {
            "B0": _cfg_entry(b0_ok, b0_cost, b0_lat),
            "ALL": _cfg_entry(all_ok, all_cost, all_lat),
        },
        "paired_bootstrap": {
            "cost_per_correct_diff_usd": cpc_diff,
            "correctness_diff": acc_diff,
            "n_resamples": n_boot,
            "seed": seed,
            "level": 0.95,
        },
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description="Compute p50/p95 latency and 95% paired bootstrap CI.")
    ap.add_argument("--runs-dir", default="runs")
    ap.add_argument("--split", default="heldout")
    ap.add_argument("--n-boot", type=int, default=2000)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--out", default=None)
    args = ap.parse_args(argv)

    out_path = Path(args.out) if args.out else Path(args.runs_dir) / f"stats_{args.split}.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    report = build_stats_report(args.runs_dir, args.split, n_boot=args.n_boot, seed=args.seed)
    out_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"wrote {out_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
