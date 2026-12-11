"""Vector search with optional adaptive-k and conditional rerank."""
from .embed import _detect_watts_key


def search_and_rank(qvec, qtext, store, reranker, ledger, cfg, role=None, tenant_id=None):
    with ledger.timed("vector_search", watts_key="cpu_watts"):
        hits = store.search(qvec, cfg.k, role=role, tenant_id=tenant_id)
    top = hits[0][0] if hits else 0.0
    confident = top >= cfg.sim_floor
    if cfg.adaptive_k and confident:
        hits = hits[:cfg.k_small]                       # fewer chunks when the match is clear
    margin_small = len(hits) > 1 and (hits[0][0] - hits[1][0]) < cfg.margin_floor
    do_rerank = cfg.rerank == "always" or (not confident) or margin_small
    chunks = [dict(m, score=s) for s, m in hits]
    if do_rerank and chunks:
        with ledger.timed("rerank", watts_key=_detect_watts_key(reranker)):
            scores = reranker.score(qtext, [c["text"] for c in chunks])
        chunks = [c for _, c in sorted(zip(scores, chunks), key=lambda x: -x[0])]
    return chunks[:cfg.n_keep], do_rerank
