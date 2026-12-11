import importlib.util
import json
import sys
from pathlib import Path
import pytest

ROOT = Path(__file__).resolve().parents[1]


def _load_eval_mod(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "eval" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_bootstrap_ci_bounds():
    sr = _load_eval_mod("stats_report")
    mean, lo, hi = sr.bootstrap_ci([1.0, 0.0, 1.0, 1.0, 0.0, 1.0], n_boot=500, seed=7)
    assert lo <= mean <= hi
    assert mean == pytest.approx(4 / 6)

    c_mean, c_lo, c_hi = sr.bootstrap_ci([0.5, 0.5, 0.5], n_boot=200, seed=7)
    assert c_lo == c_mean == c_hi == pytest.approx(0.5)


def test_p95_latency_and_handoff_extra_cost_exact():
    sr = _load_eval_mod("stats_report")
    # 0..100 inclusive (101 points) -> exact 95th percentile is 95.0
    assert sr.p95_latency(list(range(101))) == pytest.approx(95.0)
    assert sr.p95_latency([]) == 0.0

    rows = [
        {"case": "c1", "behavior": "answer"},
        {"case": "c2", "behavior": "handoff"},
        {"case": "c3", "behavior": "answer"},
        {"case": "c4", "behavior": "handoff"},
    ]
    # 2 handoffs across 4 conversations * $2.50 = $1.25 per conversation
    assert sr.handoff_extra_cost(rows, 2.50) == pytest.approx(1.25)
    assert sr.handoff_extra_cost(rows, 0.0) == pytest.approx(0.0)


def test_repeat_tests_dataset_structure():
    lines = [json.loads(l) for l in (ROOT / "data" / "repeat_tests.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    assert len(lines) == 12
    kinds = [c["kind"] for c in lines]
    assert kinds.count("base") == 4
    assert kinds.count("paraphrase") == 4
    assert kinds.count("hard_negative") == 4


def test_repeat_test_and_autopilot_fake_models(tmp_path):
    rt = _load_eval_mod("repeat_test")
    rc = rt.main(["--config", "ALL", "--tests", str(ROOT / "data" / "repeat_tests.jsonl"), "--outdir", str(tmp_path / "rt")])
    assert rc == 0
    rt_out = json.loads((tmp_path / "rt" / "repeat_test.json").read_text(encoding="utf-8"))
    assert rt_out["summary"]["n_cases"] == 12
    assert rt_out["summary"]["hard_neg_wrong_hits"] == 0

    ap_mod = _load_eval_mod("run_autopilot")
    tiny_tests = tmp_path / "tiny.jsonl"
    tiny_tests.write_text(
        json.dumps({"id": "t1", "split": "dev", "turns": [{"user": "I am Grade 3 in a Tier 1 city. How much can I claim for food per day?", "expect": {"behavior": "answer", "include": ["800"]}}]}) + "\n",
        encoding="utf-8",
    )
    rc2 = ap_mod.main(["--tests", str(tiny_tests), "--tol", "0.05", "--outdir", str(tmp_path / "ap")])
    assert rc2 == 0
    ap_out = json.loads((tmp_path / "ap" / "autopilot_dev.json").read_text(encoding="utf-8"))
    assert len(ap_out["trials"]) == 18
    assert "baseline_dev" in ap_out
