"""Pre-flight readiness check for real runs and live Google Meet demos.

Checks:
- GALENT_PREVIEW and GALENT_ASSUMPTIONS are unset
- configs/assumptions.yaml has no TODO placeholders
- (Unless GALENT_FAKE_MODELS=1): Ollama reachable, required models pulled, warm-up call succeeds

Prints PASS/FAIL per check and 'READY FOR GOOGLE MEET' if all pass (exit 1 on any failure).

Usage:
  python eval/preflight.py
"""
import os
import sys
from pathlib import Path
import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from galent import config  # noqa: E402


def _check_env_unset(name):
    val = os.environ.get(name)
    return (not val), (f"{name} is unset" if not val else f"{name}={val!r} must be unset")


def _check_assumptions():
    a = config.load("assumptions")
    todos = [k for k, v in a.items() if isinstance(v, str) and "TODO" in v.upper()]
    if todos:
        return False, f"assumptions.yaml has TODO in: {', '.join(todos)}"
    return True, "configs/assumptions.yaml has no TODOs"


def _check_ollama():
    host = os.environ.get("OLLAMA_HOST", "http://localhost:11434").rstrip("/")
    r = requests.get(f"{host}/api/tags", timeout=5)
    r.raise_for_status()
    pulled = {m.get("name", "") for m in r.json().get("models", [])}

    models_cfg = config.load("models")["tiers"]
    required = [
        models_cfg[t]["id"]
        for t in ("small", "large")
        if models_cfg.get(t, {}).get("backend") == "ollama"
    ]
    missing = [m for m in required if m not in pulled]
    if missing:
        return False, f"missing Ollama models: {', '.join(missing)}"

    for m in required:
        wr = requests.post(
            f"{host}/api/chat",
            timeout=120,
            json={
                "model": m,
                "messages": [{"role": "user", "content": "ok"}],
                "stream": False,
                "options": {"temperature": 0, "num_predict": 5},
            },
        )
        wr.raise_for_status()
    return True, f"Ollama reachable; pulled and warmed: {', '.join(required)}"


def main():
    checks = []
    for env_var in ("GALENT_PREVIEW", "GALENT_ASSUMPTIONS"):
        ok, msg = _check_env_unset(env_var)
        checks.append((f"env:{env_var}", ok, msg))

    try:
        ok, msg = _check_assumptions()
    except Exception as e:
        ok, msg = False, f"assumptions.yaml error: {e}"
    checks.append(("assumptions", ok, msg))

    if os.environ.get("GALENT_FAKE_MODELS") == "1":
        checks.append(("ollama", True, "skipped (GALENT_FAKE_MODELS=1)"))
    else:
        try:
            ok, msg = _check_ollama()
        except Exception as e:
            ok, msg = False, f"Ollama check failed: {e}"
        checks.append(("ollama", ok, msg))

    all_ok = True
    for name, ok, msg in checks:
        status = "PASS" if ok else "FAIL"
        print(f"{status:4}  {name}: {msg}")
        if not ok:
            all_ok = False

    if not all_ok:
        return 1
    print("READY FOR GOOGLE MEET")
    return 0


if __name__ == "__main__":
    sys.exit(main())
