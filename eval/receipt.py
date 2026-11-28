"""Writes runs/receipt.json: what code, configs, data and models produced the numbers.
Hashes show files did not change; they are not cryptographic proof of results.
Usage: python eval/receipt.py"""
import hashlib
import json
import os
import platform
import subprocess
import sys
import time
from pathlib import Path

import requests
import yaml

ROOT = Path(__file__).resolve().parents[1]


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()[:16]


def git_commit():
    try:
        return subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, cwd=ROOT).stdout.strip() or "no-git"
    except Exception:
        return "no-git"


def ollama_digest(tag):
    try:
        host = os.environ.get("OLLAMA_HOST", "http://localhost:11434")
        for m in requests.get(f"{host}/api/tags", timeout=5).json().get("models", []):
            if m.get("name") == tag or m.get("model") == tag:
                return m.get("digest", "unknown")
    except Exception:
        pass
    return "unknown"


models = yaml.safe_load((ROOT / "configs" / "models.yaml").read_text(encoding="utf-8"))
receipt = {
    "created": time.strftime("%Y-%m-%d %H:%M:%S"),
    "git_commit": git_commit(),
    "python": sys.version.split()[0], "platform": platform.platform(),
    "configs": {p.name: sha(p) for p in sorted((ROOT / "configs").glob("*.yaml"))},
    "policies": {p.name: sha(p) for p in sorted((ROOT / "data" / "policies").glob("*.md"))},
    "tests": sha(ROOT / "data" / "tests.jsonl"),
    "models": {"small": models["tiers"]["small"]["id"], "small_digest": ollama_digest(models["tiers"]["small"]["id"]),
               "large": models["tiers"]["large"]["id"], "embedder": models["embedder"]["name"],
               "reranker": models["reranker"]["name"]},
    "run_files": {p.name: sha(p) for p in sorted((ROOT / "runs").glob("*.csv"))},
}
(ROOT / "runs").mkdir(exist_ok=True)
(ROOT / "runs" / "receipt.json").write_text(json.dumps(receipt, indent=2), encoding="utf-8")
print(json.dumps(receipt, indent=2)[:600])
