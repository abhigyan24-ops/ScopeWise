"""Cost Autopilot runner: tunes on dev within an accuracy tolerance, outputs JSON.

Usage:
  python eval/run_autopilot.py --tol 0.05 --out runs/v2/autopilot_dev.json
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
    ap.add_argument("--split", default="dev", choices=["dev", "heldout"])
    ap.add_argument("--tol", type=float, default=0.05,
                    help="Allowed conv_acc drop vs B0 baseline (e.g. 0.05 = 5 points).")
    ap.add_argument("--confirm-heldout", action="store_true",
                    help="Required if --split heldout is requested.")
    ap.add_argument("--out", default="runs/v2/autopilot_dev.json")
    args = ap.parse_args(argv)

    if args.split == "heldout" and not args.confirm_heldout:
        sys.exit("Refusing heldout split without --confirm-heldout. Tune on dev first.")

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    work_dir = out_path.parent / "_autopilot_runs"
    work_dir.mkdir(parents=True, exist_ok=True)

    result = autopilot(args.tests, tol=args.tol, confirm_heldout=args.confirm_heldout, outdir=str(work_dir))
    cleaned = _clean_obj(result)

    sweep = []
    for t in cleaned.get("trials", []):
        setting = {k: t[k] for k in ("cache_thr", "sim_floor", "margin_floor") if k in t}
        sweep.append({
            "setting": setting,
            "name": t.get("cfg", {}).get("name"),
            "accuracy": t.get("conv_acc"),
            "cost_per_conv_usd": t.get("cost"),
        })

    w = cleaned.get("winner")
    chosen = None
    if w:
        chosen = {
            "setting": {k: w[k] for k in ("cache_thr", "sim_floor", "margin_floor") if k in w},
            "name": w.get("cfg", {}).get("name"),
            "accuracy": w.get("conv_acc"),
            "cost_per_conv_usd": w.get("cost"),
        }

    payload = {
        "split": args.split,
        "tol": args.tol,
        "tests_path": args.tests,
        "baseline_dev": cleaned.get("baseline_dev"),
        "floor": cleaned.get("floor"),
        "sweep": sweep,
        "trials": sweep,
        "chosen": chosen,
    }
    if "heldout_B0" in cleaned:
        payload["heldout_B0"] = cleaned["heldout_B0"]
        payload["heldout_winner"] = cleaned["heldout_winner"]

    out_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(f"wrote {out_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
