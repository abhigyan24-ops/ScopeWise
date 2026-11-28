"""Tiny in-memory vector store (cosine similarity on normalized vectors).
Interface is deliberately minimal so Chroma can replace it later without touching the pipeline."""
import numpy as np


class VectorStore:
    def __init__(self):
        self.vecs, self.meta = None, []

    def add(self, vecs, metas):
        self.vecs = vecs if self.vecs is None else np.vstack([self.vecs, vecs])
        self.meta.extend(metas)

    def search(self, qvec, k):
        sims = self.vecs @ qvec
        idx = np.argsort(-sims)[:k]
        return [(float(sims[i]), self.meta[i]) for i in idx]
