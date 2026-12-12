"""CLI for Policy Doctor: numeric conflicts, gap patterns, eval hotspots, and --planted-check.

Usage:
  python eval/run_policy_doctor.py --policy-dir data/policies_v2 --runs-dir runs/v2 --planted-check --out runs/v2/policy_doctor.json
"""
import argparse
import json
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from galent.policy_doctor import find_gap_patterns, find_numeric_conflicts  # noqa: E402


def _run_planted_check(policy_dir):
    """Copy policies to a temp dir, inject 3 known numeric contradictions, measure recall."""
    with tempfile.TemporaryDirectory() as td:
        tmp_pol = Path(td) / "policies"
        shutil.copytree(policy_dir, tmp_pol)
        planted_sentences = [
            ("meals.md", "Grade 1, 2 or 3 in a Tier 1 city: 950 rupees per day."),
            ("lodging.md", "Grade 4 or 5 in a Tier 2 city: 6200 rupees per night."),
            ("meals.md", "Grade 6 or 7 in a Tier 3 city: 1350 rupees per day."),
        ]
        for fname, line in planted_sentences:
            fp = tmp_pol / fname
            if fp.exists():
                fp.write_text(fp.read_text(encoding="utf-8") + "\n" + line + "\n", encoding="utf-8")
            else:
                fp.write_text(f"# {fname}\n\n{line}\n", encoding="utf-8")

        conflicts = find_numeric_conflicts(tmp_pol)
        expected_vals = {"950", "6200", "1350"}
        found = 0
        for val in expected_vals:
            if any(val in str(c) for c in conflicts):
                found += 1
        return {"injected": 3, "found": found, "recall": found / 3.0}


def _collect_hotspots(runs_dir):
    rdir = Path(runs_dir)
    refused, clarified, failed = [], [], []
    if not rdir.exists():
        return {"refused": refused, "clarified": clarified, "failed": failed}
    for jf in sorted(rdir.glob("*-r*.json")):
        try:
            rows = json.loads(jf.read_text(encoding="utf-8"))
        except Exception:
            continue
        if not isinstance(rows, list):
            continue
        for r in rows:
            item = {"file": jf.name, "case": r.get("case"), "turn": r.get("turn"), "behavior": r.get("behavior")}
            if r.get("behavior") == "refuse":
                refused.append(item)
            elif r.get("behavior") == "clarify":
                clarified.append(item)
            if r.get("correct") is False:
                failed.append(item)
    return {"refused": refused[:20], "clarified": clarified[:20], "failed": failed[:20]}


def main(argv=None):
    ap = argparse.ArgumentParser(description="Run Policy Doctor checks and planted contradiction check.")
    ap.add_argument("--policy-dir", default="data/policies_v2")
    ap.add_argument("--runs-dir", default="runs/v2")
    ap.add_argument("--fact-sheet", default=None)
    ap.add_argument("--planted-check", action="store_true")
    ap.add_argument("--out", default="runs/v2/policy_doctor.json")
    args = ap.parse_args(argv)

    fact_sheet = args.fact_sheet
    if fact_sheet is None and Path(args.policy_dir).name == "policies_v2" and Path("data/fact_sheet_v2.yaml").exists():
        fact_sheet = "data/fact_sheet_v2.yaml"

    planted = _run_planted_check(args.policy_dir) if args.planted_check else None
    conflicts = find_numeric_conflicts(args.policy_dir, fact_sheet_path=fact_sheet)
    gaps = find_gap_patterns(args.policy_dir)
    hotspots = _collect_hotspots(args.runs_dir)

    payload = {
        "policy_dir": args.policy_dir,
        "runs_dir": args.runs_dir,
        "fact_sheet": fact_sheet,
        "planted": planted,
        "numeric_conflicts": conflicts,
        "gap_patterns": gaps,
        "hotspots": hotspots,
    }
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(f"wrote {out_path}")
    if planted:
        print(f"  planted-check recall: {planted['found']}/{planted['injected']}")
    print(f"  numeric_conflicts={len(conflicts)}, gap_patterns={len(gaps)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
