"""Per-stage cost per conversation (the brief's cost-breakdown deliverable).
Usage: python eval/stage_breakdown.py runs/B0-heldout-r0.csv runs/ALL-heldout-r0.csv"""
import csv
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from galent import config  # noqa: E402

a = config.load("assumptions")
ingest_total = sum(float(r["cost_usd"]) for r in csv.DictReader(open("runs/ingest.csv", encoding="utf-8")))
ingest_share = ingest_total / config.require(a["ingest_amortize_convs"], "assumptions.yaml:ingest_amortize_convs")
infra_share = (config.require(a["monthly_infra_usd"], "assumptions.yaml:monthly_infra_usd")
               / (config.require(a["employees"], "assumptions.yaml:employees")
                  * config.require(a["convs_per_employee_month"], "assumptions.yaml:convs_per_employee_month")))

table, order = {}, []
for path in sys.argv[1:]:
    rows = list(csv.DictReader(open(path, encoding="utf-8")))
    n = len({r["conv_id"] for r in rows})
    per = defaultdict(float)
    for r in rows:
        per[r["stage"]] += float(r["cost_usd"]) / n
    per["ingestion_share"], per["infrastructure_share"] = ingest_share, infra_share
    table[Path(path).stem] = per
    order += [s for s in per if s not in order]

names = list(table)
print("| stage | " + " | ".join(names) + " |")
print("|---|" + "---|" * len(names))
for s in order:
    print(f"| {s} | " + " | ".join(f"{table[n].get(s, 0):.6f}" for n in names) + " |")
print("| **total per conversation** | " + " | ".join(f"**{sum(table[n].values()):.6f}**" for n in names) + " |")
