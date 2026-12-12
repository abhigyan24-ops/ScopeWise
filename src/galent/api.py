"""FastAPI service exposing ScopeWise over HTTP: /health, /chat, /cost, /reset."""
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from .factory import build_pipeline
from .memory import Conversation

app = FastAPI(title="ScopeWise API")

_SESSIONS = {}
_PIPES = {}


def _get_pipe(config_name="ALL"):
    if config_name not in _PIPES:
        _PIPES[config_name] = build_pipeline(config_name, f"api-{config_name}")
    return _PIPES[config_name]


class ChatRequest(BaseModel):
    session_id: str
    message: str
    role: str | None = None
    tenant_id: str | None = None
    config: str = "ALL"


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/chat")
def chat(req: ChatRequest):
    pipe = _get_pipe(req.config)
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
        "slots": dict(sess["conv"].slots),
    }


@app.get("/cost/{session_id}")
def cost(session_id: str):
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
    existed = session_id in _SESSIONS
    _SESSIONS.pop(session_id, None)
    return {"session_id": session_id, "reset": existed}
