"""Usage: python eval/export_results.py   -> writes app/landing/results.json
Prefers the held-out summary for Round 1 keys, preserves them, and adds a 'v2' block
from runs/v2/*.json (using 'pending' for missing v2 files). Never invents a number."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
V2_FILES = (
    ("summary_heldout", "summary_heldout.json"),
    ("stats_report", "stats_report.json"),
    ("handoff_sensitivity", "handoff_sensitivity.json"),
    ("repeat_bench", "repeat_bench.json"),
    ("autopilot_dev", "autopilot_dev.json"),
    ("policy_doctor", "policy_doctor.json"),
)


def build_v2_block(v2_dir):
    v2 = {}
    for key, fname in V2_FILES:
        p = Path(v2_dir) / fname
        if p.exists():
            v2[key] = json.loads(p.read_text(encoding="utf-8"))
        else:
            v2[key] = {"status": "pending"}
    return v2


def export_results(root=ROOT):
    root = Path(root)
    for split in ("heldout", "dev"):
        p = root / "runs" / f"summary_{split}.json"
        if p.exists():
            data = json.loads(p.read_text(encoding="utf-8"))
            if data.get("assumptions_file") != "configs/assumptions.yaml":
                raise SystemExit(
                    f"{p.name} was produced with {data.get('assumptions_file')} (dev-wiring). "
                    "Re-run on the headline machine with GALENT_ASSUMPTIONS unset."
                )
            data["label"] = "held-out" if split == "heldout" else "dev (tuning set, not a final result)"
            data["v2"] = build_v2_block(root / "runs" / "v2")
            out = root / "app" / "landing" / "results.json"
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(json.dumps(data, indent=1), encoding="utf-8")
            print(f"wrote {out} from {p.name}")
            return out
    raise SystemExit("No runs/summary_*.json found. Run eval/run_eval.py first.")


if __name__ == "__main__":
    export_results()
