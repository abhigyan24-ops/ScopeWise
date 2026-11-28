"""See what retrieval returns for your questions, to check chunking and the embedding model.
Usage: python eval/peek.py "What is my meal limit for Grade 3 Tier 1?" "Who approves 7000 rupees?" """
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from galent.embed import get_embedder  # noqa: E402
from galent.factory import get_index   # noqa: E402

store, version, _ = get_index()
emb = get_embedder()
print(f"{len(store.meta)} chunks, policy version {version}")
for q in sys.argv[1:]:
    print(f"\nQ: {q}")
    for score, m in store.search(emb.encode([q])[0], 5):
        print(f"  {score:.3f} [{m['id']}] {m['text'][:90]!r}")
