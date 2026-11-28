"""First real-model check. Run after filling configs/*.yaml:  python eval/smoke.py
Prints each answer, which tier answered, and what it cost, then the ledger stage totals."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from galent.factory import build_pipeline  # noqa: E402
from galent.memory import Conversation     # noqa: E402

for name in ("B0", "ALL"):
    pipe, conv = build_pipeline(name, f"smoke-{name}"), Conversation("smoke")
    for q in ("What is my daily meal limit?", "Grade 3, Tier 1.", "What about Tier 2?"):
        r = pipe.turn(conv, q)
        print(f"[{name}] {q!r} -> {r.behavior}/{r.tier} ${r.cost_usd:.6f} | {r.text[:110]!r}")
    by_stage = {}
    for row in pipe.L.rows:
        by_stage[row["stage"]] = by_stage.get(row["stage"], 0) + row["cost_usd"]
    print(f"[{name}] total ${pipe.L.total():.6f}  by stage: " +
          ", ".join(f"{k}={v:.6f}" for k, v in by_stage.items()), "\n")
