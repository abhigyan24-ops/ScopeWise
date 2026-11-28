"""Chunk markdown policies, embed them, build the index. Ingestion cost is logged once."""
import hashlib
import re
from pathlib import Path
from .store import VectorStore


def chunk_markdown(text, doc, max_words=140):
    doc_id = re.sub(r"[^a-z0-9_]+", "_", doc.lower()).strip("_")
    sections, title, buf = [], doc, []
    for line in text.splitlines():
        if line.startswith("#"):
            if buf:
                sections.append((title, "\n".join(buf)))
            title, buf = line.lstrip("#").strip(), []
        else:
            buf.append(line)
    if buf:
        sections.append((title, "\n".join(buf)))
    chunks, n = [], 0
    for title, body in sections:
        paras = [p for p in body.split("\n\n") if p.strip()]
        cur, words = [], 0
        for para in paras + [None]:
            if para is None or (cur and words + len(para.split()) > max_words):
                if cur:
                    n += 1
                    chunks.append({"id": f"{doc_id}-{n:03d}", "doc": doc, "section": title,
                                   "text": f"{title}: " + "\n".join(cur)})
                cur, words = [], 0
            if para is not None:
                cur.append("\n".join(l.strip() for l in para.splitlines()))
                words += len(para.split())
    return chunks


def build_index(policy_dir, emb, ledger):
    ledger.set_ctx("ingest", 0)
    chunks, blob = [], []
    for p in sorted(Path(policy_dir).glob("*.md")):
        text = p.read_text(encoding="utf-8")
        blob.append(text)
        chunks += chunk_markdown(text, p.stem)
    if not chunks:
        raise RuntimeError(f"No policy chunks found in {policy_dir}")
    version = hashlib.sha1("".join(blob).encode()).hexdigest()[:8]  # changes when any policy changes
    with ledger.timed("embed_ingest", watts_key="gpu_watts"):
        vecs = emb.encode([c["text"] for c in chunks])
    store = VectorStore()
    with ledger.timed("vector_index", watts_key="cpu_watts"):
        store.add(vecs, chunks)
    return store, version
