"""Unified ASGI gateway exposing Streamlit UI (/) and FastAPI (/api/*) on one port.

Designed so a single static ngrok domain can serve both the interactive
Streamlit WebSocket app and the CORS-enabled FastAPI REST endpoints safely.
"""
import asyncio
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect  # noqa: E402
from fastapi.responses import JSONResponse, Response  # noqa: E402
import httpx  # noqa: E402
import websockets  # noqa: E402

from galent.api import app as api_app  # noqa: E402

STREAMLIT_HOST = os.environ.get("GALENT_STREAMLIT_HOST", "127.0.0.1")
STREAMLIT_PORT = int(os.environ.get("GALENT_STREAMLIT_PORT", "8501"))
STREAMLIT_HTTP = f"http://{STREAMLIT_HOST}:{STREAMLIT_PORT}"
STREAMLIT_WS = f"ws://{STREAMLIT_HOST}:{STREAMLIT_PORT}"

_HOP_HEADERS = frozenset(
    {
        "host",
        "connection",
        "keep-alive",
        "proxy-authenticate",
        "proxy-authorization",
        "te",
        "trailers",
        "transfer-encoding",
        "upgrade",
        "content-encoding",
        "content-length",
        "accept-encoding",
    }
)
_HTTP_METHODS = ["GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"]

_http_client: httpx.AsyncClient | None = None


def _get_client() -> httpx.AsyncClient:
    global _http_client
    if _http_client is None or _http_client.is_closed:
        _http_client = httpx.AsyncClient(
            base_url=STREAMLIT_HTTP,
            follow_redirects=False,
            timeout=httpx.Timeout(120.0, connect=5.0),
        )
    return _http_client


app = FastAPI(title="ScopeWise Unified Gateway")
app.mount("/api", api_app)


def _upstream_headers(headers) -> dict[str, str]:
    out = {k: v for k, v in headers.items() if k.lower() not in _HOP_HEADERS}
    out["host"] = f"{STREAMLIT_HOST}:{STREAMLIT_PORT}"
    return out


def _downstream_headers(headers) -> dict[str, str]:
    return {k: v for k, v in headers.items() if k.lower() not in _HOP_HEADERS}


@app.websocket("/{path:path}")
async def proxy_websocket(ws_client: WebSocket, path: str):
    """Bidirectionally proxy Streamlit WebSocket streams."""
    query = ws_client.url.query
    target = f"{STREAMLIT_WS}/{path}" + (f"?{query}" if query else "")
    proto_hdr = ws_client.headers.get("sec-websocket-protocol", "")
    subprotocols = [p.strip() for p in proto_hdr.split(",") if p.strip()] or None
    extra_headers = {}
    if "cookie" in ws_client.headers:
        extra_headers["Cookie"] = ws_client.headers["cookie"]

    try:
        async with websockets.connect(
            target,
            subprotocols=subprotocols,
            additional_headers=extra_headers,
            origin=STREAMLIT_HTTP,
            max_size=None,
        ) as ws_up:
            await ws_client.accept(subprotocol=ws_up.subprotocol)

            async def client_to_up():
                try:
                    while True:
                        msg = await ws_client.receive()
                        if msg.get("type") == "websocket.disconnect":
                            break
                        if msg.get("text") is not None:
                            await ws_up.send(msg["text"])
                        elif msg.get("bytes") is not None:
                            await ws_up.send(msg["bytes"])
                except WebSocketDisconnect:
                    pass

            async def up_to_client():
                try:
                    async for payload in ws_up:
                        if isinstance(payload, bytes):
                            await ws_client.send_bytes(payload)
                        else:
                            await ws_client.send_text(payload)
                except websockets.ConnectionClosed:
                    pass

            done, pending = await asyncio.wait(
                [
                    asyncio.create_task(client_to_up()),
                    asyncio.create_task(up_to_client()),
                ],
                return_when=asyncio.FIRST_COMPLETED,
            )
            for t in pending:
                t.cancel()
            for t in done:
                t.exception()
    except Exception:
        try:
            await ws_client.close(code=1011)
        except Exception:
            pass


async def _proxy_http(request: Request, path: str) -> Response:
    target = f"/{path}" if path else "/"
    if request.url.query:
        target = f"{target}?{request.url.query}"
    body = await request.body()
    try:
        upstream = await _get_client().request(
            method=request.method,
            url=target,
            headers=_upstream_headers(request.headers),
            content=body,
        )
    except httpx.RequestError as exc:
        return JSONResponse(
            status_code=502,
            content={"detail": f"Streamlit upstream unreachable on {STREAMLIT_HTTP}: {exc}"},
        )
    return Response(
        content=upstream.content,
        status_code=upstream.status_code,
        headers=_downstream_headers(upstream.headers),
    )


@app.api_route("/", methods=_HTTP_METHODS, include_in_schema=False)
async def proxy_root(request: Request):
    """Forward root UI traffic to local Streamlit."""
    return await _proxy_http(request, "")


@app.api_route("/{path:path}", methods=_HTTP_METHODS, include_in_schema=False)
async def proxy_catchall(request: Request, path: str):
    """Forward non-/api HTTP paths to local Streamlit."""
    return await _proxy_http(request, path)
