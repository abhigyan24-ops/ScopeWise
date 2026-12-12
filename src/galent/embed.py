"""Embedding model and reranker, loaded once and shared (important on an 8 GB GPU)."""
import hashlib
import os
import re
import numpy as np
from . import config

_EMB = _RER = None
FAKE_DIM = 256


def _tokens(s):
    return re.findall(r"\w+", s.lower())


def _hash_vec(text):
    """Test-only stand-in embedding: hashed bag of words. Never used in real runs."""
    v = np.zeros(FAKE_DIM, dtype="float32")
    for t in _tokens(text):
        v[int(hashlib.md5(t.encode()).hexdigest(), 16) % FAKE_DIM] += 1.0
    n = np.linalg.norm(v)
    return v / n if n else v


class Embedder:
    def __init__(self):
        self.fake = os.environ.get("GALENT_FAKE_MODELS") == "1"
        if not self.fake:
            from sentence_transformers import SentenceTransformer
            name = config.require(config.load("models")["embedder"]["name"], "models.yaml:embedder.name")
            self.model = SentenceTransformer(name)

    def encode(self, texts):
        if self.fake:
            return np.array([_hash_vec(t) for t in texts], dtype="float32")
        return self.model.encode(texts, normalize_embeddings=True, convert_to_numpy=True).astype("float32")


class Reranker:
    def __init__(self):
        self.fake = os.environ.get("GALENT_FAKE_MODELS") == "1"
        if not self.fake:
            from sentence_transformers import CrossEncoder
            name = config.require(config.load("models")["reranker"]["name"], "models.yaml:reranker.name")
            self.model = CrossEncoder(name)

    def score(self, query, docs):
        if self.fake:
            q = set(_tokens(query))
            return [len(q & set(_tokens(d))) / (len(q) or 1) for d in docs]
        return [float(s) for s in self.model.predict([(query, d) for d in docs])]


def _detect_watts_key(model_obj=None):
    """Return 'gpu_watts' only if embedding/reranking actually runs on CUDA, else 'cpu_watts'."""
    forced = os.environ.get("GALENT_FORCE_DEVICE", "").strip().lower()
    if forced == "cuda":
        return "gpu_watts"
    if forced == "cpu":
        return "cpu_watts"
    if model_obj is not None:
        inner = getattr(model_obj, "model", model_obj)
        dev = getattr(inner, "device", None)
        if dev is not None:
            return "gpu_watts" if "cuda" in str(dev).lower() else "cpu_watts"
    try:
        import torch
        return "gpu_watts" if torch.cuda.is_available() else "cpu_watts"
    except Exception:
        return "cpu_watts"


def get_embedder():
    global _EMB
    if _EMB is None:
        _EMB = Embedder()
    return _EMB


def get_reranker():
    global _RER
    if _RER is None:
        _RER = Reranker()
    return _RER
