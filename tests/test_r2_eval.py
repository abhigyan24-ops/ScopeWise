import importlib.util
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
import pytest

ROOT = Path(__file__).resolve().parents[1]


def _load_eval(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "eval" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_bootstrap_ci_deterministic_and_bounds():
    sr = _load_eval("stats_report")
    vals = [1.0, 0.0, 1.0, 1.0, 0.0, 1.0]
    r1 = sr.bootstrap_ci(vals, n=400, seed=42)
    r2 = sr.bootstrap_ci(vals, n=400, seed=42)
    assert r1 == r2
    mean, lo, hi = r1
    assert lo <= mean <= hi
    assert mean == pytest.approx(4 / 6)


def test_p95_latency_and_handoff_extra_cost_exact():
    sr = _load_eval("stats_report")
    ha = _load_eval("handoff_analysis")
    # Hand-computed: [0, 1, ..., 100] (101 items) -> 95th percentile is exactly 95.0
    assert sr.p95_latency(list(range(101))) == pytest.approx(95.0)

    # Hand-computed: 2 handoff turns * $5.00 = $10.00 extra cost, handoff count = 2
    rows = [
        {"case": "c1", "behavior": "answer"},
        {"case": "c2", "behavior": "handoff"},
        {"case": "c3", "behavior": "handoff"},
    ]
    extra, cnt = ha.handoff_extra_cost(rows, 5.0)
    assert cnt == 2
    assert extra == pytest.approx(10.0)


def test_eval_clis_subprocess_fake_mode(tmp_path):
    # Synthetic Round 1 runs dir for stats_report & handoff_analysis
    rdir = tmp_path / "runs"
    rdir.mkdir()
    for cfg in ("B0", "ALL"):
        sample = [
            {"case": "c1", "turn": 0, "correct": True, "behavior": "answer", "cost_usd": 0.0002, "latency_s": 1.0},
            {"case": "c2", "turn": 0, "correct": cfg == "ALL", "behavior": "handoff", "cost_usd": 0.0001, "latency_s": 2.0},
        ]
        (rdir / f"{cfg}-heldout-r0.json").write_text(json.dumps(sample), encoding="utf-8")

    env = {**os.environ, "GALENT_FAKE_MODELS": "1"}
    env.pop("GALENT_PREVIEW", None)
    env.pop("GALENT_ASSUMPTIONS", None)

    stats_out = tmp_path / "out" / "stats.json"
    subprocess.run(
        [sys.executable, str(ROOT / "eval" / "stats_report.py"),
         "--runs-dir", str(rdir), "--split", "heldout", "--out", str(stats_out)],
        cwd=str(ROOT), env=env, check=True,
    )
    assert "paired_bootstrap" in json.loads(stats_out.read_text(encoding="utf-8"))

    hoff_out = tmp_path / "out" / "handoff.json"
    subprocess.run(
        [sys.executable, str(ROOT / "eval" / "handoff_analysis.py"),
         "--runs-dir", str(rdir), "--split", "heldout", "--out", str(hoff_out)],
        cwd=str(ROOT), env=env, check=True,
    )
    assert len(json.loads(hoff_out.read_text(encoding="utf-8"))["rows"]) == 4

    # run_autopilot refuses heldout without --confirm-heldout
    bad_ap = subprocess.run(
        [sys.executable, str(ROOT / "eval" / "run_autopilot.py"), "--split", "heldout"],
        cwd=str(ROOT), env=env, capture_output=True, text=True,
    )
    assert bad_ap.returncode != 0

    # run_policy_doctor with --planted-check
    doc_out = tmp_path / "out" / "doctor.json"
    subprocess.run(
        [sys.executable, str(ROOT / "eval" / "run_policy_doctor.py"),
         "--policy-dir", str(ROOT / "data" / "policies_v2"),
         "--runs-dir", str(rdir), "--planted-check", "--out", str(doc_out)],
        cwd=str(ROOT), env=env, check=True,
    )
    doc_data = json.loads(doc_out.read_text(encoding="utf-8"))
    assert doc_data["planted"]["injected"] == 3
    assert doc_data["planted"]["found"] >= 2

    # preflight in fake mode
    pf = subprocess.run(
        [sys.executable, str(ROOT / "eval" / "preflight.py")],
        cwd=str(ROOT), env=env, capture_output=True, text=True, check=True,
    )
    assert "READY FOR GOOGLE MEET" in pf.stdout


def test_repeat_bench_parses_expect_cache_hit_and_exclude(tmp_path):
    rb = _load_eval("run_repeat_bench")
    tests_file = tmp_path / "repeat.jsonl"
    cases = [
        # With explicit "kind"
        {"id": "s1", "kind": "seed", "expect_cache_hit": False,
         "turns": [{"user": "I am Grade 3 in Tier 1. Meal limit?", "expect": {"behavior": "answer", "include": ["800"]}}]},
        # Without "kind" -> inferred: seed (expect_cache_hit=False, no exclude), paraphrase (True), hard_negative (False + exclude)
        {"id": "s2", "expect_cache_hit": False,
         "turns": [{"user": "I am Grade 2 in Tier 1. Hotel limit?", "expect": {"behavior": "answer", "include": ["4500"]}}]},
        {"id": "p1", "expect_cache_hit": True,
         "turns": [{"user": "I am Grade 3 in Tier 1. Meal limit?", "expect": {"behavior": "answer", "include": ["800"]}}]},
        {"id": "n1", "expect_cache_hit": False, "exclude": ["800"],
         "turns": [{"user": "I am Grade 5 in Tier 1. Meal limit?", "expect": {"behavior": "answer", "include": ["1200"]}}]},
    ]
    tests_file.write_text("\n".join(json.dumps(c) for c in cases) + "\n", encoding="utf-8")
    out_file = tmp_path / "repeat_bench.json"
    payload, _ = rb.run_repeat_bench(str(tests_file), str(out_file), policy_dir=str(ROOT / "data" / "policies"))
    m_all = payload["configs"]["ALL"]
    assert payload["policy_dir"] == str(ROOT / "data" / "policies")
    assert m_all["seed_total"] == 2
    assert m_all["para_total"] == 1
    assert m_all["neg_total"] == 1
    assert m_all["paraphrase_hit_rate"] == pytest.approx(1.0)
    assert m_all["wrong_hit_rate"] == pytest.approx(0.0)
    assert m_all["avg_hit_cost_usd"] is not None
    assert m_all["avg_miss_cost_usd"] is not None
    assert "chunk_ids" in payload["cases"][0]


def test_export_results_preserves_r1_and_adds_v2(tmp_path):
    er = _load_eval("export_results")
    fake_root = tmp_path / "repo"
    (fake_root / "runs" / "v2").mkdir(parents=True)
    r1 = {
        "split": "heldout",
        "repeats": 3,
        "assumptions_file": "configs/assumptions.yaml",
        "configs": {"B0": {"conv_acc": [0.769, 0.0]}, "ALL": {"conv_acc": [0.846, 0.0]}},
    }
    (fake_root / "runs" / "summary_heldout.json").write_text(json.dumps(r1), encoding="utf-8")
    (fake_root / "runs" / "v2" / "stats_report.json").write_text(json.dumps({"n_conversations": 15}), encoding="utf-8")

    out = er.export_results(fake_root)
    res = json.loads(out.read_text(encoding="utf-8"))
    assert res["configs"] == r1["configs"]
    assert res["label"] == "held-out"
    assert res["v2"]["stats_report"] == {"n_conversations": 15}
    assert res["v2"]["repeat_bench"] == {"status": "pending"}


def test_receipt_stage_scale_and_doctor_fact_sheet(tmp_path):
    pol_dir = tmp_path / "pols"
    pol_dir.mkdir()
    (pol_dir / "meals.md").write_text("# Meals\n\nGrade 1, 2 or 3 in a Tier 1 city: 800 rupees per day.\n", encoding="utf-8")
    tests_file = tmp_path / "tests.jsonl"
    tests_file.write_text('{"id":"x1","split":"dev","turns":[]}\n', encoding="utf-8")
    rdir = tmp_path / "runs_custom"
    rdir.mkdir()
    ingest_csv = rdir / "ingest.csv"
    ingest_csv.write_text("conv_id,stage,cost_usd\ningest,embed_ingest,0.0001\n", encoding="utf-8")
    run_csv = rdir / "B0-heldout-r0.csv"
    run_csv.write_text("conv_id,stage,cost_usd\nc1,llm_generate,0.0002\n", encoding="utf-8")

    env = {**os.environ, "GALENT_FAKE_MODELS": "1"}
    rec_out = tmp_path / "out" / "receipt.json"
    subprocess.run(
        [sys.executable, str(ROOT / "eval" / "receipt.py"),
         "--policy-dir", str(pol_dir), "--tests", str(tests_file),
         "--runs-dir", str(rdir), "--out", str(rec_out)],
        cwd=str(ROOT), env=env, check=True,
    )
    rec = json.loads(rec_out.read_text(encoding="utf-8"))
    assert "small_digest" in rec["models"] and "large_digest" in rec["models"]
    assert "meals.md" in rec["policies"]
    assert "B0-heldout-r0.csv" in rec["run_files"]

    sb = subprocess.run(
        [sys.executable, str(ROOT / "eval" / "stage_breakdown.py"), str(run_csv)],
        cwd=str(ROOT), env=env, capture_output=True, text=True, check=True,
    )
    assert "B0-heldout-r0" in sb.stdout

    sc = subprocess.run(
        [sys.executable, str(ROOT / "eval" / "scale_curve.py"), str(run_csv)],
        cwd=str(ROOT), env=env, capture_output=True, text=True, check=True,
    )
    assert "B0-heldout-r0" in sc.stdout

    # Missing ingest.csv -> clean exit code 1
    ingest_csv.unlink()
    bad_sb = subprocess.run(
        [sys.executable, str(ROOT / "eval" / "stage_breakdown.py"), str(run_csv)],
        cwd=str(ROOT), env=env, capture_output=True, text=True,
    )
    assert bad_sb.returncode == 1 and "ingest file not found" in bad_sb.stderr

    # Policy doctor accepts --fact-sheet
    fs_file = tmp_path / "fact_sheet.yaml"
    fs_file.write_text("meals:\n  grade_1_3_tier_1: 800\n", encoding="utf-8")
    doc_out = tmp_path / "out" / "doc_fs.json"
    subprocess.run(
        [sys.executable, str(ROOT / "eval" / "run_policy_doctor.py"),
         "--policy-dir", str(pol_dir), "--runs-dir", str(rdir),
         "--fact-sheet", str(fs_file), "--out", str(doc_out)],
        cwd=str(ROOT), env=env, check=True,
    )
    assert json.loads(doc_out.read_text(encoding="utf-8"))["fact_sheet"] == str(fs_file)

