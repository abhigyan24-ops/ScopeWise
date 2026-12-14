import os
import subprocess
import sys
import pytest
from pathlib import Path
from galent import calculator, embed, factory, ledger as ledger_mod
from galent.evalkit import run_experiment
from galent.memory import Conversation

ROOT = Path(__file__).resolve().parents[1]


def test_cli_flags_exist_and_defaults():
    r1 = subprocess.run(
        [sys.executable, str(ROOT / "eval" / "retrieval_check.py"), "--help"],
        capture_output=True, text=True, check=True,
    )
    assert "--policy-dir" in r1.stdout
    assert "--tests" in r1.stdout
    assert "--k" in r1.stdout

    r2 = subprocess.run(
        [sys.executable, str(ROOT / "eval" / "run_eval.py"), "--help"],
        capture_output=True, text=True, check=True,
    )
    assert "--policy-dir" in r2.stdout
    assert "--outdir" in r2.stdout
    assert "--tests" in r2.stdout


def test_retrieval_check_and_run_experiment_outdir_policy_dir(tmp_path):
    pol_dir = tmp_path / "policies"
    pol_dir.mkdir()
    (pol_dir / "meals.md").write_text("# Meals\n\nGrade 3 in Tier 1 city: 800 rupees per day.\n", encoding="utf-8")
    tests_file = tmp_path / "tests.jsonl"
    tests_file.write_text(
        '{"id":"t1","split":"dev","turns":[{"user":"I am Grade 3 in Tier 1. Meal limit?","expect":{"behavior":"answer","include":["800"]}}]}\n',
        encoding="utf-8",
    )

    env = {**os.environ, "GALENT_FAKE_MODELS": "1"}
    r = subprocess.run(
        [
            sys.executable, str(ROOT / "eval" / "retrieval_check.py"),
            "--policy-dir", str(pol_dir), "--tests", str(tests_file), "--k", "3",
        ],
        cwd=str(ROOT), env=env, capture_output=True, text=True, check=True,
    )
    assert "1/1 answerable turns" in r.stdout

    outdir = tmp_path / "runs" / "v2"
    rows = run_experiment("B0", str(tests_file), "dev", repeats=1, outdir=str(outdir), policy_dir=pol_dir)
    assert len(rows) == 1
    assert (outdir / "B0-dev-r0.json").exists()
    assert (outdir / "ingest.csv").exists()


def test_detect_watts_key_and_shared_formula(monkeypatch):
    monkeypatch.setenv("GALENT_FORCE_DEVICE", "cpu")
    assert embed._detect_watts_key() == "cpu_watts"
    monkeypatch.setenv("GALENT_FORCE_DEVICE", "cuda")
    assert embed._detect_watts_key() == "gpu_watts"
    monkeypatch.delenv("GALENT_FORCE_DEVICE", raising=False)

    class DummyModel:
        def __init__(self, dev):
            self.device = dev

    assert embed._detect_watts_key(DummyModel("cpu")) == "cpu_watts"
    assert embed._detect_watts_key(DummyModel("cuda:0")) == "gpu_watts"

    seen = []
    orig = ledger_mod.Ledger.log

    def spy_log(self, stage, backend, model="", in_tok=0, out_tok=0, seconds=0.0,
                cache_hit=False, note="", watts_key="gpu_watts"):
        seen.append((stage, watts_key))
        return orig(self, stage, backend, model, in_tok, out_tok, seconds, cache_hit, note, watts_key)

    monkeypatch.setattr(ledger_mod.Ledger, "log", spy_log)
    monkeypatch.setenv("GALENT_FORCE_DEVICE", "cpu")
    non_llm = {"embed_ingest", "embed_query", "rerank", "vector_search", "cache_lookup", "guard_in", "memory_update", "vector_index"}
    for cfg in ("B0", "ALL"):
        seen.clear()
        p = factory.build_pipeline(cfg, f"w-{cfg}")
        p.turn(Conversation("c"), "I am Grade 3 in Tier 1. Meal limit?")
        checked = [k for st, k in seen if st in non_llm]
        assert checked and all(k == "cpu_watts" for k in checked)


def test_role_and_tenant_scoping(tmp_path):
    pol_dir = tmp_path / "scoped"
    pol_dir.mkdir()
    (pol_dir / "general.md").write_text(
        "# Meals\n\nGrade 3 in Tier 1 city: 800 rupees per day.\n", encoding="utf-8"
    )
    (pol_dir / "manager_perks.md").write_text(
        "<!-- scope: roles=manager,hr; tenants=northwind -->\n# Meals\n\nManager club lounge: 2000 rupees per day.\n",
        encoding="utf-8",
    )
    (pol_dir / "acme_meals.md").write_text(
        "<!-- scope: roles=all; tenants=acme -->\n# Meals\n\nAcme Grade 3 in Tier 1 city: 950 rupees per day.\n",
        encoding="utf-8",
    )

    store, _, _ = factory.get_index(pol_dir)
    emb = embed.get_embedder()
    qvec = emb.encode(["Manager club lounge meal allowance"])[0]

    emp_ids = [m["id"] for _, m in store.search(qvec, 10, role="employee", tenant_id="northwind")]
    mgr_ids = [m["id"] for _, m in store.search(qvec, 10, role="manager", tenant_id="northwind")]
    acme_ids = [m["id"] for _, m in store.search(qvec, 10, role="employee", tenant_id="acme")]
    legacy_ids = [m["id"] for _, m in store.search(qvec, 10)]

    assert "manager_perks-001" not in emp_ids
    assert "manager_perks-001" in mgr_ids
    assert "general-001" in emp_ids
    assert "acme_meals-001" not in emp_ids
    assert "acme_meals-001" in acme_ids
    assert "general-001" not in acme_ids
    assert "manager_perks-001" not in legacy_ids
    assert "acme_meals-001" not in legacy_ids
    assert "general-001" in legacy_ids

    # Cache keys differ by role/tenant and never cross-hit
    p = factory.build_pipeline("C1", "scope-cache", policy_dir=pol_dir)
    c_mgr = Conversation("m1", role="manager", tenant_id="northwind")
    c_emp = Conversation("e1", role="employee", tenant_id="northwind")
    r1 = p.turn(c_mgr, "I am Grade 3 in Tier 1. What is the daily meal limit?")
    r2 = p.turn(c_emp, "I am Grade 3 in Tier 1. What is the daily meal limit?")
    assert c_mgr.signature() != c_emp.signature()
    assert not r1.cache_hit and not r2.cache_hit
    r3 = p.turn(Conversation("m2", role="manager", tenant_id="northwind"),
                "I am Grade 3 in Tier 1. What is the daily meal limit?")
    assert r3.cache_hit


def test_calculator_exact_values():
    # Hand-computed fixture:
    # B0 = $0.0002/conv, ALL = $0.0001/conv, 500 employees * 2 convs/mo = 1000 convs/mo, FX = 90.0
    # b0_usd = 0.0002 * 1000 = $0.20 (INR 18.00), all_usd = 0.0001 * 1000 = $0.10 (INR 9.00)
    # savings = $0.10 (INR 9.00), savings_pct = 50.0%
    summary = {"configs": {"B0": {"cost_per_conv": [0.0002, 0.0]}, "ALL": {"cost_per_conv": [0.0001, 0.0]}}}
    res = calculator.compute_what_if(summary, employees=500, convs_per_employee_month=2, inr_per_usd=90.0)
    assert res["monthly_convs"] == 1000.0
    assert res["b0_monthly_usd"] == pytest.approx(0.20)
    assert res["all_monthly_usd"] == pytest.approx(0.10)
    assert res["savings_usd"] == pytest.approx(0.10)
    assert res["b0_monthly_inr"] == pytest.approx(18.0)
    assert res["all_monthly_inr"] == pytest.approx(9.0)
    assert res["savings_pct"] == pytest.approx(50.0)

    ladder = calculator.scale_ladder(summary, volumes=(1000, 10000), inr_per_usd=90.0)
    assert len(ladder) == 2
    assert ladder[1]["monthly_convs"] == 10000
    assert ladder[1]["b0_monthly_usd"] == pytest.approx(2.0)
    assert ladder[1]["all_monthly_usd"] == pytest.approx(1.0)


def test_api_endpoints():
    from fastapi.testclient import TestClient
    from galent import api

    api._SESSIONS.clear()
    api._PIPES.clear()
    client = TestClient(api.app)
    assert client.get("/health").status_code == 200
    r = client.post("/chat", json={
        "session_id": "s1",
        "message": "I am Grade 3 in Tier 1. How much can I claim for food per day?",
        "role": "employee",
        "tenant_id": "northwind",
        "config": "ALL",
    })
    assert r.status_code == 200
    body = r.json()
    assert body["behavior"] == "answer"
    assert isinstance(body["citations"], list)
    c = client.get("/cost/s1")
    assert c.status_code == 200
    assert c.json()["turns"] == 1
    rs = client.post("/reset/s1")
    assert rs.status_code == 200 and rs.json()["reset"] is True
    assert client.get("/cost/s1").status_code == 404

    # Scope isolation across separate session IDs (role & tenant)
    r_emp = client.post("/chat", json={
        "session_id": "iso_emp",
        "message": "I am Grade 3 in Tier 1. How much can I claim for food per day?",
        "role": "employee",
        "tenant_id": "northwind",
        "config": "ALL",
    })
    r_mgr = client.post("/chat", json={
        "session_id": "iso_mgr",
        "message": "I am Grade 3 in Tier 1. How much can I claim for food per day?",
        "role": "manager",
        "tenant_id": "northwind",
        "config": "ALL",
    })
    r_acme = client.post("/chat", json={
        "session_id": "iso_acme",
        "message": "I am Grade 3 in Tier 1. How much can I claim for food per day?",
        "role": "employee",
        "tenant_id": "acme",
        "config": "ALL",
    })
    assert r_emp.status_code == 200 and r_mgr.status_code == 200 and r_acme.status_code == 200
    assert not r_mgr.json()["cache_hit"]
    assert not r_acme.json()["cache_hit"]

    # Session role/tenant mismatch returns HTTP 400 until /reset is called
    r_bad_role = client.post("/chat", json={
        "session_id": "iso_emp",
        "message": "And Tier 2?",
        "role": "manager",
        "tenant_id": "northwind",
    })
    assert r_bad_role.status_code == 400
    r_bad_tenant = client.post("/chat", json={
        "session_id": "iso_emp",
        "message": "And Tier 2?",
        "role": "employee",
        "tenant_id": "acme",
    })
    assert r_bad_tenant.status_code == 400
    # Omitting role/tenant on existing session keeps working
    r_same = client.post("/chat", json={"session_id": "iso_emp", "message": "And Tier 2?"})
    assert r_same.status_code == 200
    # After /reset, new role works
    assert client.post("/reset/iso_emp").status_code == 200
    r_after = client.post("/chat", json={
        "session_id": "iso_emp",
        "message": "I am Grade 3 in Tier 1. How much can I claim for food per day?",
        "role": "manager",
        "tenant_id": "northwind",
    })
    assert r_after.status_code == 200


def test_cloud_models_config_and_rate_guard(monkeypatch):
    from galent import config as cfg_mod, llm as llm_mod
    from galent.ledger import Ledger

    cfg_mod.clear_overrides()
    monkeypatch.setenv("GALENT_MODELS_CONFIG", "configs/models_cloud.yaml")
    loaded = cfg_mod.load("models")
    assert loaded["tiers"]["small"]["backend"] == "openai_compatible"

    p = factory.build_pipeline("ALL", "cloud-cap")
    assert p.L.max_hosted_calls == 50

    monkeypatch.setattr(llm_mod, "FAKE", None)
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")

    class FakeResp:
        def raise_for_status(self):
            return None

        def json(self):
            return {
                "choices": [{"message": {"content": "[ANSWER] 800 rupees [meals-001]."}}],
                "usage": {"prompt_tokens": 100, "completion_tokens": 15},
            }

    monkeypatch.setattr(llm_mod.requests, "post", lambda *a, **kw: FakeResp())
    L = Ledger("cloud-t", "ALL", max_hosted_calls=1)
    out = llm_mod.llm("sys", [{"role": "user", "content": "hi"}], "small", L)
    assert "800 rupees" in out
    with pytest.raises(RuntimeError, match="Hosted call cap reached"):
        llm_mod.llm("sys", [{"role": "user", "content": "hi"}], "small", L)
    cfg_mod.clear_overrides()



