import hashlib
import hmac
import json

from fastapi.testclient import TestClient

from app import repo
from app.config import settings
from app.main import app
from app.whatsapp import client as wa_client


def _payload(msg_id="wamid.1", text="hello"):
    return {
        "object": "whatsapp_business_account",
        "entry": [{"changes": [{"field": "messages", "value": {
            "messaging_product": "whatsapp",
            "contacts": [{"wa_id": "918142353535", "profile": {"name": "Manohar R"}}],
            "messages": [{"from": "918142353535", "id": msg_id, "timestamp": "1764600000",
                          "type": "text", "text": {"body": text}}],
        }}]}],
    }


class FakeStore:
    def __init__(self):
        self.users, self.msgs, self.sent = {}, set(), []

    async def get_or_create_user(self, wa_id, name):
        created = wa_id not in self.users
        self.users.setdefault(wa_id, name)
        return repo.User(id=f"u-{wa_id}", phone="+" + wa_id, name=self.users[wa_id], created=created)

    async def record_inbound(self, msg_id, user_id, msg_type, body):
        if msg_id in self.msgs:
            return False
        self.msgs.add(msg_id)
        return True

    async def send_text(self, to, text):
        self.sent.append((to, text))


def _patch(monkeypatch):
    s = FakeStore()
    monkeypatch.setattr(repo, "get_or_create_user", s.get_or_create_user)
    monkeypatch.setattr(repo, "record_inbound", s.record_inbound)
    monkeypatch.setattr(wa_client, "send_text", s.send_text)
    return s


def test_verify_ok(monkeypatch):
    monkeypatch.setattr(settings, "whatsapp_verify_token", "secret-token")
    r = TestClient(app).get("/webhook/whatsapp", params={
        "hub.mode": "subscribe", "hub.verify_token": "secret-token", "hub.challenge": "12345"})
    assert r.status_code == 200 and r.text == "12345"


def test_verify_bad_token(monkeypatch):
    monkeypatch.setattr(settings, "whatsapp_verify_token", "secret-token")
    r = TestClient(app).get("/webhook/whatsapp", params={
        "hub.mode": "subscribe", "hub.verify_token": "wrong", "hub.challenge": "1"})
    assert r.status_code == 403


def test_new_user_then_dedupe(monkeypatch):
    s = _patch(monkeypatch)
    monkeypatch.setattr(settings, "whatsapp_app_secret", "")
    c = TestClient(app)
    r = c.post("/webhook/whatsapp", json=_payload())
    assert r.status_code == 200 and r.json()["handled"] == 1
    assert s.users == {"918142353535": "Manohar R"}
    assert s.sent[0][0] == "918142353535" and "Hi Manohar" in s.sent[0][1]
    # Meta retry of the same message id is ignored
    r = c.post("/webhook/whatsapp", json=_payload())
    assert r.json()["handled"] == 0 and len(s.sent) == 1
    # a new message from the same user gets a normal reply
    r = c.post("/webhook/whatsapp", json=_payload("wamid.2", "remind me at 9"))
    assert r.json()["handled"] == 1 and "remind me at 9" in s.sent[1][1]


def test_signature(monkeypatch):
    _patch(monkeypatch)
    monkeypatch.setattr(settings, "whatsapp_app_secret", "appsecret")
    body = json.dumps(_payload()).encode()
    c = TestClient(app)
    bad = c.post("/webhook/whatsapp", content=body, headers={"X-Hub-Signature-256": "sha256=00"})
    assert bad.status_code == 401
    sig = hmac.new(b"appsecret", body, hashlib.sha256).hexdigest()
    ok = c.post("/webhook/whatsapp", content=body,
                headers={"X-Hub-Signature-256": f"sha256={sig}", "Content-Type": "application/json"})
    assert ok.status_code == 200 and ok.json()["handled"] == 1
