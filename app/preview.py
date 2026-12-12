"""Preview mode: lets the UI run with no Ollama, no real models and FAKE numbers.
Enabled by GALENT_PREVIEW=1. Never screenshot or record anything produced in this mode."""
import os
import re
import time


def _oracle(tier, system, messages):
    time.sleep(1.1 if tier == "large" else 0.5)   # make latency visible in the UI
    last = messages[-1]["content"]
    m = re.search(r"Question: (.*)", last, re.S)
    q = (m.group(1) if m else last).lower()
    qw = set(re.findall(r"\w+", q))
    best, best_s = None, 0
    for cid, text in re.findall(r"^\[([a-z0-9_]+-\d{3})\] (.*?)(?=^\[[a-z0-9_]+-\d{3}\]|\Z)", last, re.S | re.M):
        s = len(qw & set(re.findall(r"\w+", text.lower())))
        if s > best_s:
            best, best_s = (cid, text), s
    if best is None or best_s < 2:
        return "[REFUSE] The policy excerpts do not cover this.", len(last) // 4, 10
    return f"[ANSWER] {best[1].strip()} [{best[0]}]", len(last) // 4, 30


def enable():
    os.environ["GALENT_FAKE_MODELS"] = "1"
    from galent import config, llm as llm_mod
    config.override("models", {"tiers": {
        "small": {"backend": "ollama", "id": "preview-small", "max_tokens": 100},
        "large": {"backend": "ollama", "id": "preview-large", "max_tokens": 100}},
        "embedder": {"name": "x", "device": "cpu"}, "reranker": {"name": "x", "device": "cpu"}})
    # FAKE numbers, inflated so the UI has something to draw. NOT measurements.
    config.override("assumptions", {"gpu_watts": 400, "cpu_watts": 40, "kwh_price_usd": 0.5,
                                    "hw_price_usd": 500000, "hw_life_hours": 2000, "utilization": 0.5,
                                    "employees": 100, "convs_per_employee_month": 2,
                                    "monthly_infra_usd": 0, "ingest_amortize_convs": 1000})
    llm_mod.FAKE = _oracle
