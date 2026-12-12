"""Cost per conversation as monthly volume grows (fixed infra cost spreads over more conversations).
Usage: python eval/scale_curve.py runs/ALL-heldout-r0.csv runs/B0-heldout-r0.csv
Limit: cache hit rate is whatever your test workload produced; it is NOT extrapolated."""
import argparse
import csv
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from galent import config  # noqa: E402


def main(argv=None):
    ap = argparse.ArgumentParser(description="Scale curve across monthly conversation volumes.")
    ap.add_argument("csv_files", nargs="+", help="Run CSV file(s)")
    ap.add_argument("--ingest", default=None, help="Optional path to ingest.csv (defaults to <first_csv_dir>/ingest.csv)")
    args = ap.parse_args(argv)

    ingest_path = Path(args.ingest) if args.ingest else Path(args.csv_files[0]).parent / "ingest.csv"
    if not ingest_path.exists():
        print(f"Error: ingest file not found: {ingest_path}", file=sys.stderr)
        return 1

    a = config.load("assumptions")
    infra = config.require(a["monthly_infra_usd"], "assumptions.yaml:monthly_infra_usd")
    with open(ingest_path, encoding="utf-8") as f:
        ingest_total = sum(float(r["cost_usd"]) for r in csv.DictReader(f))
    ingest_share = ingest_total / config.require(a["ingest_amortize_convs"], "assumptions.yaml:ingest_amortize_convs")

    volumes = [1_000, 10_000, 100_000, 1_000_000]
    print("| run | " + " | ".join(f"{v:,} convs/month" for v in volumes) + " |")
    print("|---|" + "---|" * len(volumes))
    for path in args.csv_files:
        p = Path(path)
        if not p.exists():
            print(f"Error: CSV file not found: {p}", file=sys.stderr)
            return 1
        with open(p, encoding="utf-8") as f:
            rows = list(csv.DictReader(f))
        convs = {r["conv_id"] for r in rows}
        direct = sum(float(r["cost_usd"]) for r in rows) / len(convs)
        cells = [f"{direct + ingest_share + infra / v:.6f}" for v in volumes]
        print(f"| {p.stem} | " + " | ".join(cells) + " |")
    return 0


if __name__ == "__main__":
    sys.exit(main())
