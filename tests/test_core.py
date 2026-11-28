import pytest
from galent import config, factory, llm as llm_mod
from galent.evalkit import load_tests, run_experiment, score_turn, summarize
from galent.grounding import grounded, parse_tag
from galent.ledger import Ledger
from galent.memory import Conversation
from galent.pipeline import CONFIGS, TurnResult, redact

MEAL_Q = "I am Grade {g} in a Tier 1 city. How much can I claim for food per day?"


def test_ledger_total_matches_rows():
    p = factory.build_pipeline("B0", "t")
    p.turn(Conversation("c"), MEAL_Q.format(g=3))
    assert p.L.total() == pytest.approx(sum(r["cost_usd"] for r in p.L.rows)) and p.L.total() > 0
    assert {"embed_query", "vector_search", "rerank", "llm_generate"} <= {r["stage"] for r in p.L.rows}


def test_todo_placeholder_fails_loudly():
    config.override("assumptions", {**config.load("assumptions"), "gpu_watts": "TODO"})
    with pytest.raises(RuntimeError, match="gpu_watts"):
        Ledger.local_cost(1.0)


def test_redact_and_raw_pii_not_stored():
    assert "9876543210" not in redact("call me on 9876543210")
    p = factory.build_pipeline("B0", "t")
    conv = Conversation("c")
    p.turn(conv, "My phone is 9876543210. " + MEAL_Q.format(g=3))
    assert all("9876543210" not in t["content"] for t in conv.turns)


def test_grounding_checks_citations_and_numbers():
    chunks = [{"id": "meals-001", "text": "Meals: limit 800 rupees"}]
    assert grounded("[ANSWER] 800 rupees [meals-001]", chunks)
    assert not grounded("[ANSWER] 900 rupees [meals-001]", chunks)      # number not in excerpts
    assert not grounded("[ANSWER] 800 rupees [meals-009]", chunks)      # cites a chunk we did not retrieve
    assert not grounded("[ANSWER] 800 rupees", chunks)                  # no citation
    assert parse_tag("[CLARIFY] which grade?") == ("clarify", "which grade?")


def test_cache_slot_gate_and_hit():
    p = factory.build_pipeline("C1", "t")
    r1 = p.turn(Conversation("a"), MEAL_Q.format(g=3))
    r2 = p.turn(Conversation("b"), MEAL_Q.format(g=5))     # different grade: must NOT hit
    r3 = p.turn(Conversation("c"), MEAL_Q.format(g=3))     # same slots: should hit
    assert not r1.cache_hit and not r2.cache_hit and r3.cache_hit
    assert r3.cost_usd < r1.cost_usd


def test_policy_version_invalidates_cache():
    p = factory.build_pipeline("C1", "t")
    p.turn(Conversation("a"), MEAL_Q.format(g=3))
    p.version = "changed"
    assert not p.turn(Conversation("b"), MEAL_Q.format(g=3)).cache_hit


def test_rule_based_clarify_makes_no_llm_call():
    p = factory.build_pipeline("C3", "t")
    r = p.turn(Conversation("c"), "What is my daily meal limit?")
    assert r.behavior == "clarify" and r.tier == "rule"
    assert not [x for x in p.L.rows if x["stage"] in ("llm_generate", "escalation_llm")]


def test_cascade_escalates_only_when_not_grounded():
    calls = []

    def fake(tier, system, messages):
        calls.append(tier)
        if tier == "small":
            return "[ANSWER] It is 999 rupees [meals-001]", 100, 10     # ungrounded number
        return llm_mod_oracle(tier, system, messages)

    from conftest import oracle as llm_mod_oracle
    llm_mod.FAKE = fake
    p = factory.build_pipeline("C4", "t")
    r = p.turn(Conversation("c"), MEAL_Q.format(g=3))
    assert calls == ["small", "large"] and r.tier == "large(escalated)"
    assert any(x["stage"] == "escalation_llm" for x in p.L.rows)

    calls.clear()
    llm_mod.FAKE = lambda t, s, m: (calls.append(t) or llm_mod_oracle(t, s, m))
    p2 = factory.build_pipeline("C4", "t2")
    r2 = p2.turn(Conversation("c2"), MEAL_Q.format(g=3))
    assert calls == ["small"] and r2.tier == "small"


def test_score_turn():
    res = TurnResult("[ANSWER] 800 rupees", "answer", "x", False, 0, 0)
    assert score_turn(res, {"behavior": "answer", "include": ["800"]})
    assert not score_turn(res, {"behavior": "answer", "include": ["900"]})
    assert not score_turn(res, {"behavior": "clarify"})
    assert not score_turn(res, {"behavior": "answer", "exclude": ["800"]})


def test_experiment_smoke_and_repeats(tmp_path):
    rows = run_experiment("ALL", "data/tests.jsonl", "dev", repeats=2, outdir=str(tmp_path))
    s = summarize(rows)
    assert len(rows) == 2 and s["cost_per_conv"][0] > 0 and 0 <= s["conv_acc"][0] <= 1
    assert len(list(tmp_path.glob("ALL-dev-r*.csv"))) == 2   # one ledger file per repeat
    assert (tmp_path / "ingest.csv").exists()


def test_baseline_and_optimized_share_code_path():
    assert set(CONFIGS) == {"B0", "C1", "C2", "C3", "C4", "ALL"}
    assert CONFIGS["B0"].rerank == "always" and not CONFIGS["B0"].use_cache


def test_autopilot_smoke(tmp_path, monkeypatch):
    from galent import autopilot
    monkeypatch.setattr(autopilot, "GRID", {"cache_thr": [0.9], "sim_floor": [0.5], "margin_floor": [0.05]})
    out = autopilot.autopilot("data/tests.jsonl", tol=0.5, confirm_heldout=True, outdir=str(tmp_path))
    assert out["winner"] is not None and "heldout_winner" in out


def test_all_stack_cache_hit_across_conversations_and_slot_gate():
    p = factory.build_pipeline("ALL", "t")
    a = p.turn(Conversation("a"), MEAL_Q.format(g=3))
    b = p.turn(Conversation("b"), MEAL_Q.format(g=5))
    c = p.turn(Conversation("c"), MEAL_Q.format(g=3))
    assert (a.cache_hit, b.cache_hit, c.cache_hit) == (False, False, True)
    assert a.tier == "small"                      # cascade answered with the small model
