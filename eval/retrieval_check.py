"""Retrieval-only check. No Ollama, no GPU: runs on any laptop (the embedder runs on CPU).
For every answerable test turn, are the required facts inside the top-k retrieved chunks?
Costs here use DUMMY numbers and are discarded; never quote anything this script prints about cost.
Usage:
  python eval/retrieval_check.py                    # all answerable turns in data/tests.jsonl, k=3
  python eval/retrieval_check.py --k 5 --split dev
  python eval/retrieval_check.py "What is the meal limit for Grade 3 in Tier 1?"   # ad hoc peek
A pass means every `include` string appears in the text of the top-k chunks (substring match, so a short
number can match by accident: eyeball passes for numbers like 30 or 200)."""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from galent import config  # noqa: E402

# Retrieval-only dummy values so the ingestion ledger can run. Not measurements. Never reported.
config.override("assumptions", {"gpu_watts": 1, "cpu_watts": 1, "kwh_price_usd": 0, "hw_price_usd": 1,
                                "hw_life_hours": 1, "utilization": 1, "employees": 1,
                                "convs_per_employee_month": 1, "monthly_infra_usd": 0,
                                "ingest_amortize_convs": 1})
from galent.embed import get_embedder      # noqa: E402
from galent.factory import get_index       # noqa: E402
from galent.grounding import norm          # noqa: E402
from galent.memory import Conversation     # noqa: E402
from galent.pipeline import Pipeline, redact  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("questions", nargs="*")
ap.add_argument("--k", type=int, default=3)
ap.add_argument("--split", default="all", choices=["all", "dev", "heldout"])
ap.add_argument("--tests", default="data/tests.jsonl")
ap.add_argument("--policy-dir", "--policies", dest="policies", default="data/policies")
a = ap.parse_args()

store, version, _ = get_index(Path(a.policies))
emb = get_embedder()
print(f"{len(store.meta)} chunks, policy version {version}")

if a.questions:
    for q in a.questions:
        print(f"\nQ: {q}")
        for score, m in store.search(emb.encode([q])[0], a.k):
            print(f"  {score:.3f} [{m['id']}] {m['text'][:100]!r}")
    sys.exit(0)

cases = [json.loads(l) for l in Path(a.tests).read_text(encoding="utf-8").splitlines() if l.strip()]
if a.split != "all":
    cases = [c for c in cases if c["split"] == a.split]
checked = failed = 0
for case in cases:
    conv = Conversation(case["id"])
    for i, turn in enumerate(case["turns"]):
        msg = redact(turn["user"])
        conv.update_slots(msg)
        exp = turn["expect"]
        if exp["behavior"] != "answer" or not exp.get("include"):
            continue
        qtext = Pipeline._query(msg, conv)        # same query construction as the real pipeline
        hits = store.search(emb.encode([qtext])[0], a.k)
        blob = norm(" ".join(m["text"] for _, m in hits))
        missing = [x for x in exp["include"] if norm(x) not in blob]
        checked += 1
        if missing:
            failed += 1
            print(f"MISS {case['id']} turn {i}: {turn['user']!r}\n     query={qtext!r}\n"
                  f"     missing={missing} top{a.k}={[m['id'] for _, m in hits]}")
print(f"\nretrieval check: {checked - failed}/{checked} answerable turns have all required facts in the top {a.k}")
