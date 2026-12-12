"""Tiny in-memory vector store (cosine similarity on normalized vectors).
Interface is deliberately minimal so Chroma can replace it later without touching the pipeline."""
import numpy as np


class VectorStore:
    def __init__(self):
        self.vecs, self.meta = None, []

    def add(self, vecs, metas):
        self.vecs = vecs if self.vecs is None else np.vstack([self.vecs, vecs])
        self.meta.extend(metas)

    def search(self, qvec, k, role=None, tenant_id=None):
        eff_role = (role or "all").lower()
        eff_tenant = (tenant_id or "northwind").lower()
        sims = self.vecs @ qvec
        allowed = []
        for i, m in enumerate(self.meta):
            m_roles = [r.lower() for r in m.get("roles", ["all"])]
            m_tenants = [t.lower() for t in m.get("tenants", ["northwind"])]
            if ("all" in m_roles or eff_role in m_roles) and (eff_tenant in m_tenants):
                allowed.append(i)
        if not allowed:
            return []
        allowed.sort(key=lambda i: -float(sims[i]))
        return [(float(sims[i]), self.meta[i]) for i in allowed[:k]]
