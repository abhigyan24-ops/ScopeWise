"""Per-stage cost per conversation (the brief's cost-breakdown deliverable).
Usage: python eval/stage_breakdown.py runs/B0-heldout-r0.csv runs/ALL-heldout-r0.csv"""
import argparse
import csv
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from galent import config  # noqa: E402


def main(argv=None):
    ap = argparse.ArgumentParser(description="Per-stage cost breakdown per conversation.")
    ap.add_argument("csv_files", nargs="+", help="Run CSV file(s)")
    ap.add_argument("--ingest", default=None, help="Optional path to ingest.csv (defaults to <first_csv_dir>/ingest.csv)")
    args = ap.parse_args(argv)

    ingest_path = Path(args.ingest) if args.ingest else Path(args.csv_files[0]).parent / "ingest.csv"
    if not ingest_path.exists():
        print(f"Error: ingest file not found: {ingest_path}", file=sys.stderr)
        return 1

    a = config.load("assumptions")
    with open(ingest_path, encoding="utf-8") as f:
        ingest_total = sum(float(r["cost_usd"]) for r in csv.DictReader(f))
    ingest_share = ingest_total / config.require(a["ingest_amortize_convs"], "assumptions.yaml:ingest_amortize_convs")
    infra_share = (config.require(a["monthly_infra_usd"], "assumptions.yaml:monthly_infra_usd")
                   / (config.require(a["employees"], "assumptions.yaml:employees")
                      * config.require(a["convs_per_employee_month"], "assumptions.yaml:convs_per_employee_month")))

    table, order = {}, []
    for path in args.csv_files:
        p = Path(path)
        if not p.exists():
            print(f"Error: CSV file not found: {p}", file=sys.stderr)
            return 1
        with open(p, encoding="utf-8") as f:
            rows = list(csv.DictReader(f))
        n = len({r["conv_id"] for r in rows})
        per = defaultdict(float)
        for r in rows:
            per[r["stage"]] += float(r["cost_usd"]) / n
        per["ingestion_share"], per["infrastructure_share"] = ingest_share, infra_share
        table[p.stem] = per
        order += [s for s in per if s not in order]

    names = list(table)
    print("| stage | " + " | ".join(names) + " |")
    print("|---|" + "---|" * len(names))
    for s in order:
        print(f"| {s} | " + " | ".join(f"{table[n].get(s, 0):.6f}" for n in names) + " |")
    print("| **total per conversation** | " + " | ".join(f"**{sum(table[n].values()):.6f}**" for n in names) + " |")
    return 0


if __name__ == "__main__":
    sys.exit(main())
