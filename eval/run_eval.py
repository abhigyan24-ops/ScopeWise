"""Usage:
  python eval/run_eval.py --split dev --configs B0 ALL --repeats 1
  python eval/run_eval.py --split heldout --confirm-heldout --configs B0 ALL --repeats 3
"""
import argparse
import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from galent.evalkit import markdown_table, run_experiment, summarize  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--split", default="dev", choices=["dev", "heldout", "all"])
ap.add_argument("--configs", nargs="+", default=["B0", "ALL"])
ap.add_argument("--repeats", type=int, default=1)
ap.add_argument("--tests", default="data/tests.jsonl")
ap.add_argument("--policy-dir", default="data/policies")
ap.add_argument("--outdir", default="runs")
ap.add_argument("--max-hosted-calls", type=int, default=None)
ap.add_argument("--confirm-heldout", action="store_true",
                help="required for the held-out split: freeze configs first, look once")
a = ap.parse_args()
if a.split in ("heldout", "all") and not a.confirm_heldout:
    sys.exit("Held-out split needs --confirm-heldout. Freeze your configs and thresholds first.")

summaries = {}
for name in a.configs:
    summaries[name] = summarize(run_experiment(name, a.tests, a.split, a.repeats,
                                               outdir=a.outdir,
                                               max_hosted_calls=a.max_hosted_calls,
                                               policy_dir=a.policy_dir))
print(markdown_table(summaries))


def clean(v):
    return v if math.isfinite(v) else None      # JSON has no Infinity (cost/correct is inf when 0 correct)


out_dir = Path(a.outdir)
out_dir.mkdir(parents=True, exist_ok=True)
import os  # noqa: E402
payload = {"split": a.split, "repeats": a.repeats,
           "assumptions_file": os.environ.get("GALENT_ASSUMPTIONS") or "configs/assumptions.yaml",
           "configs": {n: {k: [clean(v[0]), clean(v[1])] for k, v in s.items()} for n, s in summaries.items()}}
(out_dir / f"summary_{a.split}.json").write_text(json.dumps(payload, indent=1), encoding="utf-8")
print(f"wrote {out_dir / f'summary_{a.split}.json'}")
