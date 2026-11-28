import os
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from galent import config, embed, factory, llm as llm_mod  # noqa: E402


def oracle(tier, system, messages):
    """TEST-ONLY stand-in for a model: quotes the best-matching excerpt with its citation."""
    last = messages[-1]["content"]
    q = re.search(r"Question: (.*)", last, re.S).group(1).lower()
    qw = set(re.findall(r"\w+", q))
    best, best_s = None, 0
    for cid, text in re.findall(r"^\[([a-z0-9_]+-\d{3})\] (.*?)(?=^\[[a-z0-9_]+-\d{3}\]|\Z)", last, re.S | re.M):
        s = len(qw & set(re.findall(r"\w+", text.lower())))
        if s > best_s:
            best, best_s = (cid, text), s
    if best is None or best_s < 2:
        return "[REFUSE] The policy excerpts do not cover this.", len(last) // 4, 10
    return f"[ANSWER] {best[1].strip()} [{best[0]}]", len(last) // 4, 30


@pytest.fixture(autouse=True)
def env(monkeypatch):
    monkeypatch.setenv("GALENT_FAKE_MODELS", "1")
    config.clear_overrides()
    # TEST-ONLY numbers. They exist so unit tests can run; they are NOT real prices or measurements.
    config.override("models", {"tiers": {
        "small": {"backend": "ollama", "id": "fake-small", "max_tokens": 100},
        "large": {"backend": "bedrock", "id": "fake-large", "region": "fake", "max_tokens": 100}},
        "embedder": {"name": "x"}, "reranker": {"name": "x"}})
    config.override("pricing", {"hosted": {"fake-large": {"in": 1.0, "out": 2.0}}})
    config.override("assumptions", {"gpu_watts": 100, "cpu_watts": 20, "kwh_price_usd": 0.1,
                                    "hw_price_usd": 1000, "hw_life_hours": 10000, "utilization": 0.5,
                                    "employees": 100, "convs_per_employee_month": 2,
                                    "monthly_infra_usd": 10, "ingest_amortize_convs": 1000})
    embed._EMB = embed._RER = None
    factory._INDEX.clear()
    llm_mod.FAKE = oracle
    yield
    llm_mod.FAKE = None
    config.clear_overrides()
