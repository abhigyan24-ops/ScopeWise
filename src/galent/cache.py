"""Semantic cache gated by slot signature and policy version, so a Grade 5 question can never
get a Grade 3 answer and an edited policy invalidates old answers."""
import numpy as np


class SemanticCache:
    def __init__(self):
        self.items = []

    def lookup(self, qvec, sig, version, thr):
        best, best_s = None, thr
        for it in self.items:
            if it["sig"] != sig or it["version"] != version:
                continue
            s = float(np.dot(it["vec"], qvec))
            if s >= best_s:
                best, best_s = it, s
        return best

    def store(self, qvec, sig, version, text, ids):
        self.items.append({"vec": qvec, "sig": sig, "version": version, "text": text, "ids": ids})
