from fastapi.testclient import TestClient

from app.main import app


def test_health():
    with TestClient(app) as c:
        r = c.get("/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert body["db"] in {"ok", "not_configured"} or body["db"].startswith("error")


def test_incoming_twiml():
    r = TestClient(app).post("/voice/incoming")
    assert r.status_code == 200
    assert "<Stream" in r.text and 'value="screen"' in r.text
