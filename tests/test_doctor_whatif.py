from pathlib import Path
import pytest

from galent.policy_doctor import find_gap_patterns, find_numeric_conflicts
from galent.whatif import project_monthly

ROOT = Path(__file__).resolve().parents[1]


def test_find_numeric_conflicts_catches_cross_file_and_ignores_unrelated(tmp_path):
    (tmp_path / "meals.md").write_text(
        "# Daily meal allowance\n"
        "Grade 3 in a Tier 1 city: ₹800 per day.\n"
        "Grade 3 in a Tier 2 city: ₹600 per day.\n",
        encoding="utf-8",
    )
    (tmp_path / "meals_override.md").write_text(
        "# Meal memo\n"
        "For Grade 3 in a Tier 1 city, daily meal allowance is ₹950.\n",
        encoding="utf-8",
    )
    (tmp_path / "lodging.md").write_text(
        "# Hotel and lodging\n"
        "Grade 3 in a Tier 1 city: 4500 rupees per night.\n",
        encoding="utf-8",
    )

    conflicts = find_numeric_conflicts(tmp_path)
    assert len(conflicts) == 1
    c = conflicts[0]
    assert c["kind"] == "cross_policy_conflict"
    assert c["topic"] == "meals"
    assert c["scope"] == "grade 3, tier-1"
    assert c["values"] == ["800", "950"]


def test_find_numeric_conflicts_mixed_grade_phrasings(tmp_path):
    (tmp_path / "meals.md").write_text(
        "# Meals\n"
        "Grade 1, 2 or 3 in a Tier 1 city: 800 rupees per day.\n"
        "Grade 4 or 5 in a Tier 2 city: 900 rupees per day.\n",
        encoding="utf-8",
    )
    (tmp_path / "meals_err.md").write_text(
        "# Meal addendum\n"
        "Grade 3 in a Tier 1 city: ₹950 per day.\n"
        "Grades 4 to 5 in a Tier 2 city: ₹1100 per day.\n",
        encoding="utf-8",
    )

    conflicts = find_numeric_conflicts(tmp_path)
    by_scope = {c["scope"]: c["values"] for c in conflicts}
    assert by_scope == {
        "grade 3, tier-1": ["800", "950"],
        "grades 4-5, tier-2": ["1100", "900"],
    }


def test_find_numeric_conflicts_clean_on_v2_and_v1():
    assert find_numeric_conflicts(ROOT / "data" / "policies_v2") == []
    assert find_numeric_conflicts(ROOT / "data" / "policies") == []


def test_find_gap_patterns_flags_missing_category_tier_and_tables(tmp_path):
    assert find_gap_patterns(ROOT / "data" / "policies_v2") == []
    assert find_gap_patterns(ROOT / "data" / "policies") == []

    (tmp_path / "lodging.md").write_text(
        "# Hotel and lodging\n"
        "Grade 1, 2 or 3 in a Tier 1 city: 4500 rupees per night.\n"
        "Grade 1, 2 or 3 in a Tier 2 city: 3500 rupees per night.\n"
        "| Grade | Tier 1 |\n|---|---|\n| 1-3 | 4500 |\n",
        encoding="utf-8",
    )
    gaps = find_gap_patterns(tmp_path)
    assert any(g["kind"] == "missing_category" and g["category"] == "meals" for g in gaps)
    assert any(g["kind"] == "missing_city_tiers" and g["category"] == "hotel lodging" for g in gaps)
    assert any(g["kind"] == "markdown_table_present" and g["file"] == "lodging.md" for g in gaps)
    assert any(g["kind"] == "missing_exclusions" for g in gaps)


def test_project_monthly_math_and_repeat_blending():
    res = project_monthly(
        baseline_cost_per_conv=0.000149,
        optimized_cost_per_conv=0.000116,
        employees=500,
        convs_per_employee_month=2,
        monthly_infra_usd=10.0,
        inr_per_usd=93.0,
        repeat_fraction=0.25,
        cache_hit_cost_per_conv=0.000016,
    )
    eff_opt = 0.75 * 0.000116 + 0.25 * 0.000016
    base_usd = 0.000149 * 1000 + 10.0
    opt_usd = eff_opt * 1000 + 10.0
    assert res["monthly_convs"] == pytest.approx(1000.0)
    assert res["baseline_monthly_usd"] == pytest.approx(base_usd)
    assert res["optimized_monthly_usd"] == pytest.approx(opt_usd)
    assert res["savings_usd"] == pytest.approx(base_usd - opt_usd)
    assert res["baseline_monthly_inr"] == pytest.approx(base_usd * 93.0)
    assert res["optimized_monthly_inr"] == pytest.approx(opt_usd * 93.0)
    assert res["savings_inr"] == pytest.approx((base_usd - opt_usd) * 93.0)
    assert res["savings_pct"] == pytest.approx(((base_usd - opt_usd) / base_usd) * 100.0)


def test_project_monthly_assumptions_defaults_guards_and_validation():
    from galent import config

    # Under tests/conftest.py autouse override (employees=100, convs=2, monthly_infra_usd=10)
    res_fixture = project_monthly(0.000149, 0.000116)
    assert res_fixture["employees"] == 100
    assert res_fixture["convs_per_employee_month"] == pytest.approx(2.0)
    assert res_fixture["monthly_convs"] == pytest.approx(200.0)
    assert res_fixture["baseline_monthly_usd"] == pytest.approx(0.000149 * 200.0 + 10.0)
    assert res_fixture["optimized_monthly_usd"] == pytest.approx(0.000116 * 200.0 + 10.0)

    # Against real configs/assumptions.yaml (employees=500, convs=2, monthly_infra_usd=0)
    config.clear_overrides()
    res_yaml = project_monthly(0.000149, 0.000116)
    assert res_yaml["employees"] == 500
    assert res_yaml["convs_per_employee_month"] == pytest.approx(2.0)
    assert res_yaml["monthly_convs"] == pytest.approx(1000.0)
    assert res_yaml["baseline_monthly_usd"] == pytest.approx(0.149)
    assert res_yaml["optimized_monthly_usd"] == pytest.approx(0.116)

    zero_emp = project_monthly(0.001, 0.0005, employees=0)
    assert zero_emp["savings_pct"] == 0.0
    zero_rate = project_monthly(0.001, 0.0005, convs_per_employee_month=0)
    assert zero_rate["savings_pct"] == 0.0

    base_kw = {"baseline_cost_per_conv": 0.1, "optimized_cost_per_conv": 0.05}
    for bad_kwargs in [
        {"repeat_fraction": 1.2},
        {"repeat_fraction": -0.1},
        {"employees": -1},
        {"employees": True},
        {"inr_per_usd": 0},
        {"inr_per_usd": float("nan")},
        {"baseline_cost_per_conv": float("inf")},
    ]:
        with pytest.raises(ValueError):
            project_monthly(**{**base_kw, **bad_kwargs})

    config.override("assumptions", {"employees": "TODO", "convs_per_employee_month": 2, "monthly_infra_usd": 0})
    with pytest.raises(RuntimeError):
        project_monthly(0.1, 0.05)


def test_policy_doctor_airport_transfer_classification_and_tests_v2_slots():
    import json
    from galent.memory import Conversation
    from galent.policy_doctor import _topic_hint

    assert _topic_hint("local_conveyance.md", "Airport transfers") == "taxi mileage toll"

    cases = [
        json.loads(line)
        for line in (ROOT / "data" / "tests_v2.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    assert len(cases) == 15
    for case in cases:
        conv = Conversation(case["id"])
        for turn in case["turns"]:
            conv.update_slots(turn["user"])
            beh = turn["expect"]["behavior"]
            if beh == "answer":
                assert conv.missing() == [], f"{case['id']} missing slots: {conv.missing()}"
            elif beh == "clarify":
                assert conv.missing(), f"{case['id']} expected missing slots for clarify"


def test_policies_v2_fact_sheet_and_scoped_clean():
    assert find_numeric_conflicts(ROOT / "data" / "policies_v2", ROOT / "data" / "fact_sheet_v2.yaml") == []
    assert find_gap_patterns(ROOT / "data" / "policies_v2") == []
    assert find_numeric_conflicts(ROOT / "data" / "policies_scoped") == []


def test_real_policies_scoped_pipeline_isolation():
    from galent.embed import get_embedder
    from galent.factory import build_pipeline
    from galent.memory import Conversation

    scoped_dir = ROOT / "data" / "policies_scoped"
    pipe = build_pipeline("ALL", "scoped-real", policy_dir=scoped_dir)
    emb = get_embedder()

    lounge_q = "Eligible managers executive airport lounge access per international trip"
    meal_q = "Acme Corp Grade 3 in a Tier 1 city daily meal allowance"

    # employee @ northwind: must retrieve neither manager_perks nor acme_meals
    r_emp_lounge = pipe.turn(Conversation("c1-l", role="employee", tenant_id="northwind"), lounge_q)
    r_emp_meal = pipe.turn(Conversation("c1-m", role="employee", tenant_id="northwind"), meal_q)
    assert r_emp_lounge.chunk_ids == []
    assert r_emp_meal.chunk_ids == []

    # manager @ northwind: retrieves manager_perks (2500 / 5000 / 4000), never acme_meals
    mgr_hits = [m for _, m in pipe.store.search(emb.encode([lounge_q])[0], 10, role="manager", tenant_id="northwind")]
    mgr_blob = " ".join(m["text"] for m in mgr_hits)
    assert any(val in mgr_blob for val in ("2500", "5000", "4000"))
    assert all(m["id"].startswith("manager_perks-") for m in mgr_hits)

    r_mgr_lounge = pipe.turn(Conversation("c2-l", role="manager", tenant_id="northwind"), lounge_q)
    r_mgr_meal = pipe.turn(Conversation("c2-m", role="manager", tenant_id="northwind"), meal_q)
    assert any(cid.startswith("manager_perks-") for cid in r_mgr_lounge.chunk_ids)
    assert not any(cid.startswith("acme_meals-") for cid in r_mgr_lounge.chunk_ids)
    assert "2500" in r_mgr_lounge.text
    assert not any(cid.startswith("acme_meals-") for cid in r_mgr_meal.chunk_ids)

    # employee @ acme: retrieves acme_meals (1500 / 1100 / 850), never manager_perks
    acme_hits = [m for _, m in pipe.store.search(emb.encode([meal_q])[0], 10, role="employee", tenant_id="acme")]
    acme_blob = " ".join(m["text"] for m in acme_hits)
    assert all(val in acme_blob for val in ("1500", "1100", "850"))
    assert all(m["id"].startswith("acme_meals-") for m in acme_hits)

    r_acme_meal = pipe.turn(Conversation("c3-m", role="employee", tenant_id="acme"), meal_q)
    r_acme_lounge = pipe.turn(Conversation("c3-l", role="employee", tenant_id="acme"), lounge_q)
    assert any(cid.startswith("acme_meals-") for cid in r_acme_meal.chunk_ids)
    assert not any(cid.startswith("manager_perks-") for cid in r_acme_meal.chunk_ids)
    assert not any(cid.startswith("manager_perks-") for cid in r_acme_lounge.chunk_ids)

    # Cache hit stays isolated to same (tenant_id, role)
    r_mgr_hit = pipe.turn(Conversation("c4-l", role="manager", tenant_id="northwind"), lounge_q)
    r_emp_after = pipe.turn(Conversation("c5-l", role="employee", tenant_id="northwind"), lounge_q)
    assert r_mgr_hit.cache_hit
    assert not r_emp_after.cache_hit


