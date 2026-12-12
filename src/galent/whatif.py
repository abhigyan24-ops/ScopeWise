"""Monthly cost and savings projection utilities for ScopeWise what-if analysis."""

import math

from . import config


def _finite_number(value, name: str, *, allow_zero: bool = True) -> float:
    """Validate that value is a real finite non-negative (or strictly positive) number."""
    if isinstance(value, bool):
        raise ValueError(f"{name} must be numeric, not bool.")
    num = float(value)
    if not math.isfinite(num):
        raise ValueError(f"{name} must be finite.")
    if num < 0 or (not allow_zero and num == 0):
        op = "> 0" if not allow_zero else ">= 0"
        raise ValueError(f"{name} must be {op}.")
    return num


def project_monthly(
    baseline_cost_per_conv: float,
    optimized_cost_per_conv: float,
    employees: int | None = None,
    convs_per_employee_month: float | None = None,
    monthly_infra_usd: float | None = None,
    inr_per_usd: float = 93.0,
    repeat_fraction: float = 0.0,
    cache_hit_cost_per_conv: float = 0.0,
) -> dict:
    """Project monthly USD/INR totals and savings percentage for a workload."""
    assumptions = config.load("assumptions")
    emp_raw = (
        config.require(assumptions["employees"], "assumptions.yaml:employees")
        if employees is None
        else employees
    )
    convs_raw = (
        config.require(assumptions["convs_per_employee_month"], "assumptions.yaml:convs_per_employee_month")
        if convs_per_employee_month is None
        else convs_per_employee_month
    )
    infra_raw = (
        config.require(assumptions["monthly_infra_usd"], "assumptions.yaml:monthly_infra_usd")
        if monthly_infra_usd is None
        else monthly_infra_usd
    )

    emp = int(_finite_number(emp_raw, "employees"))
    if _finite_number(emp_raw, "employees") != emp:
        raise ValueError("employees must be an integer.")
    convs_per_emp = _finite_number(convs_raw, "convs_per_employee_month")
    infra_usd = _finite_number(infra_raw, "monthly_infra_usd")
    fx_rate = _finite_number(inr_per_usd, "inr_per_usd", allow_zero=False)
    rep = _finite_number(repeat_fraction, "repeat_fraction")
    if rep > 1.0:
        raise ValueError("repeat_fraction must be between 0.0 and 1.0.")

    base_cost = _finite_number(baseline_cost_per_conv, "baseline_cost_per_conv")
    opt_cost = _finite_number(optimized_cost_per_conv, "optimized_cost_per_conv")
    cache_cost = _finite_number(cache_hit_cost_per_conv, "cache_hit_cost_per_conv")

    monthly_convs = emp * convs_per_emp
    effective_opt = (1.0 - rep) * opt_cost + rep * cache_cost
    baseline_monthly_usd = base_cost * monthly_convs + infra_usd
    optimized_monthly_usd = effective_opt * monthly_convs + infra_usd
    savings_usd = baseline_monthly_usd - optimized_monthly_usd
    savings_pct = (savings_usd / baseline_monthly_usd * 100.0) if baseline_monthly_usd > 0 else 0.0

    return {
        "employees": emp,
        "convs_per_employee_month": convs_per_emp,
        "monthly_convs": monthly_convs,
        "repeat_fraction": rep,
        "inr_per_usd": fx_rate,
        "baseline_monthly_usd": baseline_monthly_usd,
        "optimized_monthly_usd": optimized_monthly_usd,
        "savings_usd": savings_usd,
        "baseline_monthly_inr": baseline_monthly_usd * fx_rate,
        "optimized_monthly_inr": optimized_monthly_usd * fx_rate,
        "savings_inr": savings_usd * fx_rate,
        "savings_pct": savings_pct,
    }
