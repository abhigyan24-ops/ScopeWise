"""One function for every model call. Logging happens here, so no call can escape the ledger."""
import os
import time
import requests
from . import config

FAKE = None  # tests set this to a callable(tier, system, messages) -> (text, in_tok, out_tok)
_bedrock_clients = {}


def _ollama(model_id, system, messages, max_tokens):
    host = os.environ.get("OLLAMA_HOST", "http://localhost:11434")
    msgs = [{"role": "system", "content": system}] + messages
    r = requests.post(f"{host}/api/chat", timeout=300, json={
        "model": model_id, "messages": msgs, "stream": False,
        "options": {"temperature": 0, "num_predict": max_tokens}})
    r.raise_for_status()
    j = r.json()
    return j["message"]["content"], j.get("prompt_eval_count", 0), j.get("eval_count", 0), ""


def _bedrock(model_id, region, system, messages, max_tokens):
    import boto3
    from botocore.exceptions import ClientError
    if region not in _bedrock_clients:
        _bedrock_clients[region] = boto3.client("bedrock-runtime", region_name=region)
    body = [{"role": m["role"], "content": [{"text": m["content"]}]} for m in messages]
    for attempt in range(6):
        try:
            r = _bedrock_clients[region].converse(
                modelId=model_id, system=[{"text": system}], messages=body,
                inferenceConfig={"maxTokens": max_tokens, "temperature": 0})
            usage = r["usage"]  # token counts come from the API, never from our own estimate
            note = f"retries={attempt}" if attempt else ""
            return r["output"]["message"]["content"][0]["text"], usage["inputTokens"], usage["outputTokens"], note
        except ClientError as e:
            if e.response["Error"]["Code"] in ("ThrottlingException", "ServiceUnavailableException") and attempt < 5:
                time.sleep(2 ** attempt)
                continue
            raise


def _openai_compatible(model_id, system, messages, max_tokens):
    base_url = os.environ.get("OPENAI_BASE_URL", "https://api.groq.com/openai/v1").rstrip("/")
    api_key = os.environ.get("OPENAI_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("OPENAI_API_KEY is not set for cloud openai_compatible backend.")
    msgs = [{"role": "system", "content": system}] + messages
    r = requests.post(
        f"{base_url}/chat/completions",
        timeout=120,
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        json={"model": model_id, "messages": msgs, "temperature": 0, "max_tokens": max_tokens},
    )
    r.raise_for_status()
    j = r.json()
    usage = j.get("usage", {})
    text = j["choices"][0]["message"]["content"]
    return text, usage.get("prompt_tokens", 0), usage.get("completion_tokens", 0), ""


def llm(system, messages, tier, ledger, stage="llm_generate"):
    """messages: [{'role': 'user'|'assistant', 'content': str}] ending with a user message."""
    cfg = config.load("models")["tiers"][tier]
    backend = config.require(cfg["backend"], f"models.yaml:tiers.{tier}.backend")
    model = config.require(cfg["id"], f"models.yaml:tiers.{tier}.id")
    t0, note = time.perf_counter(), ""
    if FAKE is not None:
        text, i, o = FAKE(tier, system, messages)
    elif backend == "ollama":
        text, i, o, note = _ollama(model, system, messages, cfg["max_tokens"])
    elif backend == "bedrock":
        ledger.check_cap()
        region = config.require(cfg["region"], f"models.yaml:tiers.{tier}.region")
        text, i, o, note = _bedrock(model, region, system, messages, cfg["max_tokens"])
    elif backend in ("openai", "openai_compatible"):
        ledger.check_cap()
        text, i, o, note = _openai_compatible(model, system, messages, cfg["max_tokens"])
    else:
        raise ValueError(f"Unknown backend {backend}")
    ledger.log(stage, backend, model, i, o, time.perf_counter() - t0, note=note, watts_key="gpu_watts")
    return text
