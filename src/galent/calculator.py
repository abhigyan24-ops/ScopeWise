"""Pure cost what-if and scale-ladder projections seeded from a measured summary dict."""

DEFAULT_INR_PER_USD = 93.236


def _extract_cost(summary, config_name):
    val = summary["configs"][config_name]["cost_per_conv"]
    return float(val[0] if isinstance(val, (list, tuple)) else val)


def compute_what_if(
    summary,
    employees=500,
    convs_per_employee_month=2.0,
    monthly_infra_usd=0.0,
    repeat_fraction=0.0,
    cache_hit_cost_per_conv=0.0,
    inr_per_usd=DEFAULT_INR_PER_USD,
):
    """Compute monthly USD/INR totals and savings % from measured B0/ALL cost_per_conv."""
    b0_cost = _extract_cost(summary, "B0")
    all_cost = _extract_cost(summary, "ALL")
    monthly_convs = float(employees) * float(convs_per_employee_month)
    eff_all = (1.0 - float(repeat_fraction)) * all_cost + float(repeat_fraction) * float(cache_hit_cost_per_conv)

    b0_usd = b0_cost * monthly_convs + float(monthly_infra_usd)
    all_usd = eff_all * monthly_convs + float(monthly_infra_usd)
    savings_usd = b0_usd - all_usd
    savings_pct = (savings_usd / b0_usd * 100.0) if b0_usd > 0 else 0.0

    return {
        "employees": int(employees),
        "convs_per_employee_month": float(convs_per_employee_month),
        "monthly_convs": monthly_convs,
        "repeat_fraction": float(repeat_fraction),
        "inr_per_usd": float(inr_per_usd),
        "b0_monthly_usd": b0_usd,
        "all_monthly_usd": all_usd,
        "savings_usd": savings_usd,
        "b0_monthly_inr": b0_usd * float(inr_per_usd),
        "all_monthly_inr": all_usd * float(inr_per_usd),
        "savings_inr": savings_usd * float(inr_per_usd),
        "savings_pct": savings_pct,
    }


def scale_ladder(
    summary,
    volumes=(1_000, 10_000, 100_000, 1_000_000),
    monthly_infra_usd=0.0,
    repeat_fraction=0.0,
    cache_hit_cost_per_conv=0.0,
    inr_per_usd=DEFAULT_INR_PER_USD,
):
    """Project B0 vs ALL monthly costs across a ladder of conversation volumes."""
    rows = []
    for vol in volumes:
        res = compute_what_if(
            summary,
            employees=int(vol),
            convs_per_employee_month=1.0,
            monthly_infra_usd=monthly_infra_usd,
            repeat_fraction=repeat_fraction,
            cache_hit_cost_per_conv=cache_hit_cost_per_conv,
            inr_per_usd=inr_per_usd,
        )
        rows.append({
            "monthly_convs": int(vol),
            "b0_monthly_usd": res["b0_monthly_usd"],
            "all_monthly_usd": res["all_monthly_usd"],
            "savings_usd": res["savings_usd"],
            "b0_monthly_inr": res["b0_monthly_inr"],
            "all_monthly_inr": res["all_monthly_inr"],
            "savings_inr": res["savings_inr"],
            "savings_pct": res["savings_pct"],
        })
    return rows
