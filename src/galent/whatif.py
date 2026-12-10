"""Monthly cost and savings projection utilities for ScopeWise what-if analysis."""

from . import config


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
    emp = int(assumptions["employees"] if employees is None else employees)
    convs_per_emp = float(
        assumptions["convs_per_employee_month"]
        if convs_per_employee_month is None
        else convs_per_employee_month
    )
    infra_usd = float(
        assumptions["monthly_infra_usd"]
        if monthly_infra_usd is None
        else monthly_infra_usd
    )

    if emp < 0 or convs_per_emp < 0 or infra_usd < 0 or inr_per_usd <= 0:
        raise ValueError("Employees, conversation rate, infra cost, and FX rate must be valid positive/non-negative numbers.")
    if not 0.0 <= repeat_fraction <= 1.0:
        raise ValueError("repeat_fraction must be between 0.0 and 1.0.")
    if baseline_cost_per_conv < 0 or optimized_cost_per_conv < 0 or cache_hit_cost_per_conv < 0:
        raise ValueError("Per-conversation costs must be non-negative.")

    monthly_convs = emp * convs_per_emp
    effective_opt = (
        (1.0 - repeat_fraction) * optimized_cost_per_conv
        + repeat_fraction * cache_hit_cost_per_conv
    )
    baseline_monthly_usd = baseline_cost_per_conv * monthly_convs + infra_usd
    optimized_monthly_usd = effective_opt * monthly_convs + infra_usd
    savings_usd = baseline_monthly_usd - optimized_monthly_usd
    savings_pct = (savings_usd / baseline_monthly_usd * 100.0) if baseline_monthly_usd > 0 else 0.0

    return {
        "employees": emp,
        "convs_per_employee_month": convs_per_emp,
        "monthly_convs": monthly_convs,
        "repeat_fraction": repeat_fraction,
        "inr_per_usd": float(inr_per_usd),
        "baseline_monthly_usd": baseline_monthly_usd,
        "optimized_monthly_usd": optimized_monthly_usd,
        "savings_usd": savings_usd,
        "baseline_monthly_inr": baseline_monthly_usd * inr_per_usd,
        "optimized_monthly_inr": optimized_monthly_usd * inr_per_usd,
        "savings_inr": savings_usd * inr_per_usd,
        "savings_pct": savings_pct,
    }
