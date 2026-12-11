"""One conversation turn. The baseline and the optimized stack run this SAME code;
only the Cfg flags differ, so the comparison is fair."""
import re
import time
from dataclasses import dataclass, field, replace
from .cache import SemanticCache
from .embed import _detect_watts_key
from .grounding import grounded, parse_tag
from .llm import llm
from .retrieve import search_and_rank

SYSTEM = """You are an HR reimbursement assistant for Northwind Ltd, a fictional company.
Answer ONLY from the policy excerpts provided.
Start EVERY reply (including follow-ups, even if earlier messages have no tag) with exactly one tag:
[ANSWER]  answer concisely and cite every fact with the excerpt id in square brackets, e.g. [meals-001]. Answer straight away when the excerpts answer the question. If the policy says something is not allowed, still use [ANSWER] and say it is not reimbursable.
[CLARIFY] only when the rule depends on a grade or city tier the user has not given. Never ask about anything else and never ask for something already given. Ask ONE short question.
[REFUSE]  only when the excerpts say nothing about the topic. Say they do not cover it. Never guess.
[HANDOFF] for grievances, harassment or disputes about a rejected claim, tell the user to contact HR. Do not ask questions first.
You explain policy. You never approve or reject a claim.

Examples (start every turn with a tag):
- User: "What is my parking limit?"
  [CLARIFY] Which grade are you?
- User: "Grade 2."
  [ANSWER] For Grade 2, parking is reimbursed up to the grade limit [parking-001].
- User: "Can I claim a parking fine?"
  [ANSWER] No, parking fines are not reimbursable [parking-001]."""

REDACT = [(re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b"), "[PAN]"),
          (re.compile(r"\b\d{4}\s?\d{4}\s?\d{4}\b"), "[ID_NUMBER]"),
          (re.compile(r"\b\d{10}\b"), "[PHONE]"),
          (re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+"), "[EMAIL]")]


def redact(text):
    for pat, tag in REDACT:
        text = pat.sub(tag, text)
    return text


@dataclass(frozen=True)
class Cfg:
    name: str
    k: int = 8                  # chunks fetched
    n_keep: int = 5             # chunks sent to the model
    adaptive_k: bool = False
    k_small: int = 3
    sim_floor: float = 0.55     # TUNE ON DEV: "confident" first-stage similarity
    rerank: str = "always"      # always | conditional
    margin_floor: float = 0.05  # TUNE ON DEV
    use_cache: bool = False
    cache_thr: float = 0.92     # TUNE ON DEV
    det_clarify: bool = False   # rule-based clarifying question (no LLM call)
    compress: bool = False      # slots + last 2 turns instead of full history
    cascade: bool = False       # small model first, escalate if not grounded


B0 = Cfg("B0")
CONFIGS = {
    "B0": B0,
    "C1": replace(B0, name="C1", use_cache=True),
    "C2": replace(B0, name="C2", adaptive_k=True, rerank="conditional"),
    "C3": replace(B0, name="C3", compress=True, det_clarify=True),
    "C4": replace(B0, name="C4", cascade=True),
}
CONFIGS["ALL"] = replace(B0, name="ALL", use_cache=True, adaptive_k=True, rerank="conditional",
                         compress=True, det_clarify=True, cascade=True)


@dataclass
class TurnResult:
    text: str
    behavior: str
    tier: str
    cache_hit: bool
    cost_usd: float
    latency_s: float
    chunk_ids: list = field(default_factory=list)


class Pipeline:
    def __init__(self, cfg, store, version, emb, reranker, ledger):
        self.cfg, self.store, self.version = cfg, store, version
        self.emb, self.rer, self.L = emb, reranker, ledger
        self.cache = SemanticCache()

    @staticmethod
    def _query(msg, conv):
        cat = conv.category
        return f"{cat}: {msg}" if cat and cat not in msg.lower() else msg

    def _finish(self, conv, msg, behavior, text, n0, t0, tier, cache_hit=False, ids=()):
        conv.add("user", msg)                    # redacted text only, never the raw message
        conv.add("assistant", text)
        return TurnResult(text, behavior, tier, cache_hit, self.L.total(n0),
                          time.perf_counter() - t0, list(ids))

    def turn(self, conv, user_msg):
        L, cfg = self.L, self.cfg
        L.set_ctx(conv.id, len(conv.turns) // 2)
        n0, t0 = len(L.rows), time.perf_counter()
        with L.timed("guard_in", watts_key="cpu_watts"):
            msg = redact(user_msg)
        with L.timed("memory_update", watts_key="cpu_watts"):
            conv.update_slots(msg)
        if cfg.det_clarify and conv.missing():
            return self._finish(conv, msg, "clarify", conv.clarify_text(), n0, t0, "rule")

        qtext = self._query(msg, conv)
        with L.timed("embed_query", watts_key=_detect_watts_key(self.emb)):
            qvec = self.emb.encode([qtext])[0]

        sig = conv.signature()
        if cfg.use_cache:
            with L.timed("cache_lookup", watts_key="cpu_watts") as box:
                hit = self.cache.lookup(qvec, sig, self.version, cfg.cache_thr)
                box["cache_hit"] = hit is not None
            if hit:
                return self._finish(conv, msg, "answer", hit["text"], n0, t0, "cache", True, hit["ids"])

        chunks, _ = search_and_rank(qvec, qtext, self.store, self.rer, L, cfg,
                                    role=conv.role, tenant_id=conv.tenant_id)
        ctx = "\n".join(f"[{c['id']}] {c['text']}" for c in chunks)
        facts = f"Known user facts: {conv.known_facts()}\n\n" if cfg.compress and conv.slots else ""
        user_prompt = f"Policy excerpts:\n{ctx}\n\n{facts}Question: {msg}"
        messages = conv.history(cfg.compress) + [{"role": "user", "content": user_prompt}]
        allowed = msg + " " + " ".join(conv.slots.values())

        if cfg.cascade:
            behavior, text = parse_tag(llm(SYSTEM, messages, "small", L, "llm_generate"))
            tier = "small"
            if behavior == "answer" and not grounded(text, chunks, allowed):
                behavior, text = parse_tag(llm(SYSTEM, messages, "large", L, "escalation_llm"))
                tier = "large(escalated)"
        else:
            behavior, text = parse_tag(llm(SYSTEM, messages, "large", L, "llm_generate"))
            tier = "large"

        ids = [c["id"] for c in chunks]
        if cfg.use_cache and behavior == "answer" and grounded(text, chunks, allowed):
            self.cache.store(qvec, sig, self.version, text, ids)
        return self._finish(conv, msg, behavior, text, n0, t0, tier, False, ids)
