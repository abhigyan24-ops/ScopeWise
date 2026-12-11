"""Cost Autopilot runner: tunes on dev within an accuracy tolerance, outputs to runs_v2/.

Usage:
  python eval/run_autopilot.py --tol 0.05 --outdir runs_v2
"""
import argparse
import dataclasses
import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from galent.autopilot import autopilot  # noqa: E402


def _clean_obj(obj):
    if dataclasses.is_dataclass(obj) and not isinstance(obj, type):
        return _clean_obj(dataclasses.asdict(obj))
    if isinstance(obj, dict):
        return {k: _clean_obj(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_clean_obj(v) for v in obj]
    if isinstance(obj, float):
        return obj if math.isfinite(obj) else None
    return obj


def main(argv=None):
    ap = argparse.ArgumentParser(description="Run Cost Autopilot on dev split.")
    ap.add_argument("--tests", default="data/tests.jsonl")
    ap.add_argument("--tol", type=float, default=0.05,
                    help="Allowed conv_acc drop vs B0 baseline (e.g. 0.05 = 5 percentage points).")
    ap.add_argument("--confirm-heldout", action="store_true",
                    help="Validate the single winner once on held-out.")
    ap.add_argument("--outdir", default="runs_v2")
    args = ap.parse_args(argv)

    Path(args.outdir).mkdir(parents=True, exist_ok=True)
    result = autopilot(args.tests, tol=args.tol, confirm_heldout=args.confirm_heldout, outdir=args.outdir)
    payload = _clean_obj(result)
    payload["tol"] = args.tol
    payload["tests_path"] = args.tests

    out_path = Path(args.outdir) / "autopilot_dev.json"
    out_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(f"wrote {out_path}")

    b_acc = payload["baseline_dev"]["conv_acc"][0]
    b_cost = payload["baseline_dev"]["cost_per_conv"][0]
    print(f"B0 dev: conv_acc={b_acc:.3f}, cost_per_conv=${b_cost:.6f} | floor={payload['floor']:.3f}")
    if payload["winner"]:
        w = payload["winner"]
        print(f"Winner: {w['cfg']['name']} (conv_acc={w['conv_acc']:.3f}, cost_per_conv=${w['cost']:.6f})")
    else:
        print("Winner: none met accuracy floor")
    return 0


if __name__ == "__main__":
    sys.exit(main())
