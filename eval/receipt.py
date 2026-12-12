"""Writes receipt JSON: what code, configs, data and models produced the numbers.
Hashes show files did not change; they are not cryptographic proof of results.
Usage:
  python eval/receipt.py
  python eval/receipt.py --policy-dir data/policies_v2 --tests data/tests_v2.jsonl --runs-dir runs/v2 --out runs/v2/receipt.json
"""
import argparse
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
    if os.environ.get("GALENT_FAKE_MODELS") == "1":
        return "unavailable (GALENT_FAKE_MODELS=1)"
    try:
        host = os.environ.get("OLLAMA_HOST", "http://localhost:11434")
        resp = requests.get(f"{host}/api/tags", timeout=5)
        resp.raise_for_status()
        for m in resp.json().get("models", []):
            if m.get("name") == tag or m.get("model") == tag:
                return m.get("digest", "unavailable (no digest field)")
        return f"unavailable (model {tag} not found in Ollama)"
    except Exception as e:
        return f"unavailable ({e})"


def _resolve(p):
    path = Path(p)
    return path if path.is_absolute() else (ROOT / path)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Write provenance receipt JSON.")
    ap.add_argument("--policy-dir", default="data/policies")
    ap.add_argument("--tests", default="data/tests.jsonl")
    ap.add_argument("--runs-dir", default="runs")
    ap.add_argument("--out", default="runs/receipt.json")
    args = ap.parse_args(argv)

    pdir = _resolve(args.policy_dir)
    tests_path = _resolve(args.tests)
    rdir = _resolve(args.runs_dir)
    out_path = _resolve(args.out)

    models = yaml.safe_load((ROOT / "configs" / "models.yaml").read_text(encoding="utf-8"))
    small_id = models["tiers"]["small"]["id"]
    large_id = models["tiers"]["large"]["id"]
    receipt = {
        "created": time.strftime("%Y-%m-%d %H:%M:%S"),
        "git_commit": git_commit(),
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        "policy_dir": str(args.policy_dir),
        "tests_file": str(args.tests),
        "runs_dir": str(args.runs_dir),
        "configs": {p.name: sha(p) for p in sorted((ROOT / "configs").glob("*.yaml"))},
        "policies": {p.name: sha(p) for p in sorted(pdir.glob("*.md"))},
        "tests": sha(tests_path) if tests_path.exists() else "missing",
        "models": {
            "small": small_id,
            "small_digest": ollama_digest(small_id),
            "large": large_id,
            "large_digest": ollama_digest(large_id),
            "embedder": models["embedder"]["name"],
            "reranker": models["reranker"]["name"],
        },
        "run_files": {p.name: sha(p) for p in sorted(rdir.glob("*.csv"))} if rdir.exists() else {},
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(receipt, indent=2), encoding="utf-8")
    print(json.dumps(receipt, indent=2)[:600])
    return 0


if __name__ == "__main__":
    sys.exit(main())
