"""Loads YAML configs. Any value still marked TODO raises a clear error when used."""
import os
import pathlib
import yaml

ROOT = pathlib.Path(__file__).resolve().parents[2]
_cache, _override = {}, {}


def override(name, data):
    """Used by tests to inject fixtures. Never use in real runs."""
    _override[name] = data
    _cache.pop(name, None)


def clear_overrides():
    _override.clear()
    _cache.clear()


def load(name):
    if name in _override:
        return _override[name]
    if name not in _cache:
        path = ROOT / "configs" / f"{name}.yaml"
        if name == "models":
            models_env = os.environ.get("GALENT_MODELS_CONFIG") or os.environ.get("GALENT_MODELS")
            if models_env:
                p = pathlib.Path(models_env)
                path = p if p.is_absolute() else (ROOT / p)
        if name == "assumptions" and os.environ.get("GALENT_ASSUMPTIONS"):
            path = pathlib.Path(os.environ["GALENT_ASSUMPTIONS"])  # per-machine dev-wiring file
        _cache[name] = yaml.safe_load(path.read_text(encoding="utf-8"))
    return _cache[name]


def require(value, where):
    """Fail loudly if a placeholder was never filled in."""
    if value is None or (isinstance(value, str) and value.strip().upper().startswith("TODO")):
        raise RuntimeError(f"Fill in {where} (still TODO) before running.")
    return value
