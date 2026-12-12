"""Handoff cost sensitivity analysis (read-only on existing run files).

Recomputes cost per correct resolution for handoff costs $0, $2, $5, $10 per human handoff.

Usage:
  python eval/handoff_analysis.py --runs-dir runs --split heldout --out runs/v2/r1_handoff_sensitivity.json
"""
import argparse
import json
import sys
from pathlib import Path

HANDOFF_LEVELS = (0, 2, 5, 10)


def handoff_extra_cost(rows, handoff_usd):
    """Return total extra handoff cost in USD across `rows` and number of handoffs."""
    handoffs = sum(1 for r in rows if r.get("behavior") == "handoff")
    return float(handoffs) * float(handoff_usd), handoffs


def _load_repeat_files(runs_dir, config_name, split):
    files = sorted(Path(runs_dir).glob(f"{config_name}-{split}-r*.json"))
    if not files:
        raise FileNotFoundError(f"No files matching {config_name}-{split}-r*.json in {runs_dir}")
    return [json.loads(p.read_text(encoding="utf-8")) for p in files]


def _eval_at_handoff(repeats, handoff_usd):
    total_handoffs = 0
    total_correct = 0
    total_cost = 0.0
    for rows in repeats:
        extra, h_cnt = handoff_extra_cost(rows, handoff_usd)
        total_handoffs += h_cnt
        by_case = {}
        for r in rows:
            by_case.setdefault(r["case"], []).append(r)
        total_correct += sum(1 for turns in by_case.values() if all(t["correct"] for t in turns))
        total_cost += sum(float(r["cost_usd"]) for r in rows) + extra
    n_rep = len(repeats)
    mean_handoffs = total_handoffs / n_rep if n_rep else 0.0
    cpc = (total_cost / total_correct) if total_correct > 0 else None
    return {"handoffs": round(mean_handoffs, 4), "cost_per_correct_usd": cpc}


def build_handoff_sensitivity(runs_dir, split="heldout", levels=HANDOFF_LEVELS):
    b0_reps = _load_repeat_files(runs_dir, "B0", split)
    all_reps = _load_repeat_files(runs_dir, "ALL", split)
    rows = []
    for h_usd in levels:
        rows.append({
            "handoff_usd": h_usd,
            "B0": _eval_at_handoff(b0_reps, h_usd),
            "ALL": _eval_at_handoff(all_reps, h_usd),
        })
    return {"split": split, "rows": rows}


def main(argv=None):
    ap = argparse.ArgumentParser(description="Handoff cost sensitivity analysis ($0, $2, $5, $10).")
    ap.add_argument("--runs-dir", default="runs")
    ap.add_argument("--split", default="heldout")
    ap.add_argument("--out", default=None)
    args = ap.parse_args(argv)

    out_path = Path(args.out) if args.out else Path(args.runs_dir) / f"handoff_sensitivity_{args.split}.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    report = build_handoff_sensitivity(args.runs_dir, args.split)
    out_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"wrote {out_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
