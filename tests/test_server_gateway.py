import sys
from pathlib import Path
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def test_api_cors_and_validation_and_gateway_mount():
    from galent import api
    from server import gateway

    api._SESSIONS.clear()
    api._PIPES.clear()
    api._RATE_WINDOW.clear()

    client = TestClient(gateway.app)

    # Mounted /api/health returns 200 with CORS headers allowing ngrok header
    r_health = client.get(
        "/api/health",
        headers={"Origin": "https://scopewisee.netlify.app"},
    )
    assert r_health.status_code == 200
    assert r_health.json()["status"] == "ok"
    assert r_health.headers.get("access-control-allow-origin") == "*"

    # Preflight OPTIONS allows custom ngrok-skip-browser-warning header
    r_opt = client.options(
        "/api/chat",
        headers={
            "Origin": "https://scopewisee.netlify.app",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type,ngrok-skip-browser-warning",
        },
    )
    assert r_opt.status_code == 200

    # /api/chat and /api/docs work under unified mount
    r_docs = client.get("/api/docs")
    assert r_docs.status_code == 200
    assert "/api/openapi.json" in r_docs.text

    r_chat = client.post(
        "/api/chat",
        json={
            "session_id": "gw-test-1",
            "message": "I am Grade 3 in Tier 1. How much can I claim for food per day?",
            "role": "employee",
            "tenant_id": "northwind",
            "config": "ALL",
        },
    )
    assert r_chat.status_code == 200
    assert r_chat.json()["behavior"] == "answer"

    # Unknown config cleanly rejected with HTTP 400
    r_bad = client.post(
        "/api/chat",
        json={"session_id": "gw-bad", "message": "Hi", "config": "NOPE"},
    )
    assert r_bad.status_code == 400
