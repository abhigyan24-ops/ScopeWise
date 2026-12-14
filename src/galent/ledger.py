"""Cost ledger: the single source of truth. Every number in a report is a sum of these rows."""
import csv
import time
from contextlib import contextmanager
from . import config

FIELDS = ["run_id", "config", "conv_id", "turn_id", "stage", "backend", "model",
          "in_tokens", "out_tokens", "seconds", "cost_usd", "cost_method", "cache_hit", "note"]


class Ledger:
    def __init__(self, run_id, cfg_name, max_hosted_calls=None):
        self.run_id, self.cfg_name = run_id, cfg_name
        self.rows = []
        self.ctx = {"conv_id": "", "turn_id": 0}
        self.max_hosted_calls, self.hosted_calls = max_hosted_calls, 0

    def set_ctx(self, conv_id, turn_id):
        self.ctx = {"conv_id": conv_id, "turn_id": turn_id}

    # ---- cost methods -------------------------------------------------
    @staticmethod
    def local_cost(seconds, watts_key="gpu_watts"):
        """Method A: electricity + hardware amortization for locally run stages."""
        a = config.load("assumptions")
        watts = config.require(a[watts_key], f"assumptions.yaml:{watts_key}")
        kwh = config.require(a["kwh_price_usd"], "assumptions.yaml:kwh_price_usd")
        hw = config.require(a["hw_price_usd"], "assumptions.yaml:hw_price_usd")
        life = config.require(a["hw_life_hours"], "assumptions.yaml:hw_life_hours")
        util = config.require(a["utilization"], "assumptions.yaml:utilization")
        return watts * seconds / 3.6e6 * kwh + hw / (life * 3600 * util) * seconds

    @staticmethod
    def hosted_cost(model, in_tok, out_tok):
        """Tokens returned by the API x official on-demand list price."""
        p = config.load("pricing")["hosted"].get(model)
        if p is None:
            raise RuntimeError(f"No price for {model} in pricing.yaml")
        pin = config.require(p["in"], f"pricing.yaml:{model}.in")
        pout = config.require(p["out"], f"pricing.yaml:{model}.out")
        return (in_tok * pin + out_tok * pout) / 1e6

    def check_cap(self):
        """Call before every hosted request so a runaway loop cannot drain credits."""
        if self.max_hosted_calls is not None and self.hosted_calls >= self.max_hosted_calls:
            raise RuntimeError(f"Hosted call cap reached ({self.max_hosted_calls}). Raise it on purpose.")
        self.hosted_calls += 1

    # ---- logging ------------------------------------------------------
    def log(self, stage, backend, model="", in_tok=0, out_tok=0, seconds=0.0,
            cache_hit=False, note="", watts_key="gpu_watts"):
        if backend == "bedrock":
            cost, method = self.hosted_cost(model, in_tok, out_tok), "list_price"
        elif backend in ("openai", "openai_compatible"):
            hosted_prices = config.load("pricing").get("hosted", {})
            if model in hosted_prices:
                cost, method = self.hosted_cost(model, in_tok, out_tok), "list_price"
            else:
                cost, method = 0.0, "api_unlisted"
        else:
            cost, method = self.local_cost(seconds, watts_key), "local_amortized"
        self.rows.append(dict(run_id=self.run_id, config=self.cfg_name, **self.ctx, stage=stage,
                              backend=backend, model=model, in_tokens=in_tok, out_tokens=out_tok,
                              seconds=round(seconds, 5), cost_usd=cost, cost_method=method,
                              cache_hit=cache_hit, note=note))

    @contextmanager
    def timed(self, stage, backend="local", model="", watts_key="gpu_watts", **kw):
        """Time a block and log it. The block may fill `box` (e.g. box['cache_hit'] = True)."""
        t, box = time.perf_counter(), {}
        yield box
        self.log(stage, backend, model, seconds=time.perf_counter() - t,
                 watts_key=watts_key, **{**kw, **box})

    def total(self, since=0):
        return sum(r["cost_usd"] for r in self.rows[since:])

    def save(self, path):
        with open(path, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=FIELDS)
            w.writeheader()
            w.writerows(self.rows)
