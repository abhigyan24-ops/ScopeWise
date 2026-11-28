"""Builds pipelines. Models and the index are created once and shared."""
from pathlib import Path
from . import config
from .embed import get_embedder, get_reranker
from .ingest import build_index
from .ledger import Ledger
from .pipeline import CONFIGS, Cfg, Pipeline

_INDEX = {}
POLICY_DIR = config.ROOT / "data" / "policies"


def get_index(policy_dir=POLICY_DIR):
    """Returns (store, version, ingest_ledger). Built once per process."""
    key = str(Path(policy_dir))
    if key not in _INDEX:
        L = Ledger("ingest", "ingest")
        store, version = build_index(policy_dir, get_embedder(), L)
        _INDEX[key] = (store, version, L)
    return _INDEX[key]


def build_pipeline(cfg, run_id, max_hosted_calls=None, policy_dir=POLICY_DIR):
    cfg = CONFIGS[cfg] if isinstance(cfg, str) else cfg
    store, version, _ = get_index(policy_dir)
    ledger = Ledger(run_id, cfg.name, max_hosted_calls)
    return Pipeline(cfg, store, version, get_embedder(), get_reranker(), ledger)
