"""Usage: python eval/export_results.py   -> writes app/landing/results.json
Prefers the held-out summary; falls back to dev and says so. Never invents a number."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for split in ("heldout", "dev"):
    p = ROOT / "runs" / f"summary_{split}.json"
    if p.exists():
        data = json.loads(p.read_text(encoding="utf-8"))
        if data.get("assumptions_file") != "configs/assumptions.yaml":
            raise SystemExit(f"{p.name} was produced with {data.get('assumptions_file')} (dev-wiring). "
                             "Re-run on the headline machine with GALENT_ASSUMPTIONS unset.")
        data["label"] = "held-out" if split == "heldout" else "dev (tuning set, not a final result)"
        out = ROOT / "app" / "landing" / "results.json"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(data, indent=1), encoding="utf-8")
        print(f"wrote {out} from {p.name}")
        break
else:
    raise SystemExit("No runs/summary_*.json found. Run eval/run_eval.py first.")
