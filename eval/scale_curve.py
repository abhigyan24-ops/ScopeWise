"""Cost per conversation as monthly volume grows (fixed infra cost spreads over more conversations).
Usage: python eval/scale_curve.py runs/ALL-heldout-r0.csv runs/B0-heldout-r0.csv
Limit: cache hit rate is whatever your test workload produced; it is NOT extrapolated."""
import csv
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from galent import config  # noqa: E402

a = config.load("assumptions")
infra = config.require(a["monthly_infra_usd"], "assumptions.yaml:monthly_infra_usd")
ingest_total = sum(float(r["cost_usd"]) for r in csv.DictReader(open("runs/ingest.csv", encoding="utf-8")))
ingest_share = ingest_total / config.require(a["ingest_amortize_convs"], "assumptions.yaml:ingest_amortize_convs")

volumes = [1_000, 10_000, 100_000, 1_000_000]
print("| run | " + " | ".join(f"{v:,} convs/month" for v in volumes) + " |")
print("|---|" + "---|" * len(volumes))
for path in sys.argv[1:]:
    rows = list(csv.DictReader(open(path, encoding="utf-8")))
    convs = {r["conv_id"] for r in rows}
    direct = sum(float(r["cost_usd"]) for r in rows) / len(convs)
    cells = [f"{direct + ingest_share + infra / v:.6f}" for v in volumes]
    print(f"| {Path(path).stem} | " + " | ".join(cells) + " |")
