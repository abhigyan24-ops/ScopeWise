"""Cost Autopilot (stretch): find the cheapest settings that keep accuracy within a tolerance.
Tunes on DEV only, then validates the single winner once on HELD-OUT."""
import itertools
from dataclasses import replace
from .evalkit import run_experiment, summarize
from .pipeline import CONFIGS

GRID = {"cache_thr": [0.88, 0.92, 0.95], "sim_floor": [0.45, 0.55, 0.65], "margin_floor": [0.03, 0.06]}


def autopilot(tests_path, tol, confirm_heldout=False, outdir="runs"):
    """tol: allowed accuracy drop vs baseline, in absolute points (0.02 = 2 points). Fix it BEFORE running."""
    base = summarize(run_experiment("B0", tests_path, "dev", 1, outdir))
    floor = base["conv_acc"][0] - tol
    trials = []
    for combo in itertools.product(*GRID.values()):
        kw = dict(zip(GRID, combo))
        cfg = replace(CONFIGS["ALL"], name="AP_" + "_".join(str(v) for v in combo), **kw)
        s = summarize(run_experiment(cfg, tests_path, "dev", 1, outdir))
        trials.append(dict(kw, conv_acc=s["conv_acc"][0], cost=s["cost_per_conv"][0], cfg=cfg))
    ok = [t for t in trials if t["conv_acc"] >= floor]
    winner = min(ok, key=lambda t: t["cost"]) if ok else None
    result = dict(baseline_dev=base, floor=floor, trials=trials, winner=winner)
    if winner and confirm_heldout:       # the one and only held-out check
        result["heldout_B0"] = summarize(run_experiment("B0", tests_path, "heldout", 1, outdir))
        result["heldout_winner"] = summarize(run_experiment(winner["cfg"], tests_path, "heldout", 1, outdir))
    return result
