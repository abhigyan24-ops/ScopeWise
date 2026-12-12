"""FastAPI service exposing ScopeWise over HTTP: /health, /chat, /cost, /reset."""
from collections import defaultdict, deque
import os
import subprocess
import threading
import time
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from .embed import _detect_watts_key
from .factory import build_pipeline
from .memory import Conversation

app = FastAPI(title="ScopeWise API")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
)

_SESSIONS = {}
_PIPES = {}
_LOCK = threading.Lock()
_RATE_WINDOW: dict[str, deque[float]] = defaultdict(deque)
_GPU_NAME: str | None = None


def _detect_gpu_name() -> str:
    global _GPU_NAME
    if _GPU_NAME is not None:
        return _GPU_NAME
    try:
        r = subprocess.run(
            ["nvidia-smi", "--query-gpu=name", "--format=csv,noheader"],
            capture_output=True, text=True, timeout=2, check=False,
        )
        name = (r.stdout or "").strip().splitlines()[0].strip() if r.returncode == 0 and r.stdout.strip() else ""
        _GPU_NAME = name
    except Exception:
        _GPU_NAME = ""
    return _GPU_NAME


def _check_rate_limit(request: Request) -> None:
    limit = int(os.environ.get("GALENT_RATE_LIMIT_PER_MIN", "60") or "0")
    if limit <= 0:
        return
    client_ip = request.client.host if request.client else "unknown"
    now = time.monotonic()
    with _LOCK:
        bucket = _RATE_WINDOW[client_ip]
        while bucket and now - bucket[0] > 60.0:
            bucket.popleft()
        if len(bucket) >= limit:
            raise HTTPException(
                status_code=429,
                detail="rate limit exceeded; retry shortly",
            )
        bucket.append(now)


def _get_pipe(config_name="ALL"):
    with _LOCK:
        if config_name not in _PIPES:
            _PIPES[config_name] = build_pipeline(config_name, f"api-{config_name}")
        return _PIPES[config_name]


class ChatRequest(BaseModel):
    session_id: str = Field(..., min_length=1, max_length=64)
    message: str = Field(..., min_length=1, max_length=2000)
    role: str | None = Field(default=None, max_length=32)
    tenant_id: str | None = Field(default=None, max_length=32)
    config: str = Field(default="ALL", max_length=16)


@app.get("/health")
def health():
    embed_device = "cuda" if _detect_watts_key() == "gpu_watts" else "cpu"
    gpu_name = _detect_gpu_name()
    return {
        "status": "ok",
        "service": "scopewise-api",
        "device": gpu_name or embed_device,
        "embed_device": embed_device,
        "preview": os.environ.get("GALENT_PREVIEW") == "1",
    }


@app.post("/chat")
def chat(req: ChatRequest, request: Request):
    _check_rate_limit(request)
    if req.config not in ("B0", "C1", "C2", "C3", "C4", "ALL"):
        raise HTTPException(status_code=400, detail=f"unknown config: {req.config}")
    pipe = _get_pipe(req.config)
    with _LOCK:
        sess = _SESSIONS.get(req.session_id)
        if sess is None:
            conv = Conversation(req.session_id, role=req.role, tenant_id=req.tenant_id)
            sess = {"conv": conv, "config": req.config, "total_cost_usd": 0.0, "turns": 0}
            _SESSIONS[req.session_id] = sess
        else:
            existing_role = sess["conv"].role
            existing_tenant = sess["conv"].tenant_id
            if (req.role is not None and req.role != existing_role) or (
                req.tenant_id is not None and req.tenant_id != existing_tenant
            ):
                raise HTTPException(
                    status_code=400,
                    detail=(
                        f"session was created with role={existing_role} tenant={existing_tenant}; "
                        f"use POST /reset/{req.session_id} first"
                    ),
                )
        res = pipe.turn(sess["conv"], req.message)
        sess["total_cost_usd"] += float(res.cost_usd)
        sess["turns"] += 1
        slots = dict(sess["conv"].slots)
    return {
        "session_id": req.session_id,
        "behavior": res.behavior,
        "text": res.text,
        "tier": res.tier,
        "cache_hit": res.cache_hit,
        "cost_usd": res.cost_usd,
        "latency_s": res.latency_s,
        "citations": res.chunk_ids,
        "chunk_ids": res.chunk_ids,
        "slots": slots,
    }


@app.get("/cost/{session_id}")
def cost(session_id: str):
    with _LOCK:
        sess = _SESSIONS.get(session_id)
        if sess is None:
            raise HTTPException(status_code=404, detail="session not found")
        return {
            "session_id": session_id,
            "turns": sess["turns"],
            "total_cost_usd": sess["total_cost_usd"],
            "role": sess["conv"].role,
            "tenant_id": sess["conv"].tenant_id,
        }


@app.post("/reset/{session_id}")
def reset(session_id: str):
    with _LOCK:
        existed = session_id in _SESSIONS
        _SESSIONS.pop(session_id, None)
    return {"session_id": session_id, "reset": existed}
