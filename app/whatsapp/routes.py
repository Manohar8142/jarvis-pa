"""WhatsApp Cloud API webhook.

GET  /webhook/whatsapp  - Meta's verification handshake (hub.challenge)
POST /webhook/whatsapp  - inbound messages: find/create the user, dedupe, reply.

Always answer 200 quickly: Meta retries failed deliveries for up to 7 days,
so duplicates are dropped on the message id.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import logging

from fastapi import APIRouter, BackgroundTasks, HTTPException, Query, Request, Response

from app import repo
from app.config import settings
from app.whatsapp import client

log = logging.getLogger(__name__)
router = APIRouter(prefix="/webhook/whatsapp", tags=["whatsapp"])


@router.get("")
async def verify(
    mode: str = Query("", alias="hub.mode"),
    token: str = Query("", alias="hub.verify_token"),
    challenge: str = Query("", alias="hub.challenge"),
) -> Response:
    if mode == "subscribe" and settings.whatsapp_verify_token and hmac.compare_digest(
        token, settings.whatsapp_verify_token
    ):
        return Response(content=challenge, media_type="text/plain")
    raise HTTPException(status_code=403, detail="verification failed")


def _signature_ok(raw: bytes, header: str | None) -> bool:
    if not settings.whatsapp_app_secret:
        return True  # dev mode: no secret configured
    if not header or not header.startswith("sha256="):
        return False
    expected = hmac.new(settings.whatsapp_app_secret.encode(), raw, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, header.removeprefix("sha256="))


def _text_of(msg: dict) -> str | None:
    t = msg.get("type")
    if t == "text":
        return msg.get("text", {}).get("body")
    if t == "button":
        return msg.get("button", {}).get("text")
    if t == "interactive":
        i = msg.get("interactive", {})
        return (i.get("button_reply") or i.get("list_reply") or {}).get("title")
    return None


def _reply_for(user: repo.User, text: str | None) -> str:
    first = (user.name or "").split(" ")[0] or "there"
    if user.created:
        return (
            f"Hi {first}, I'm Jarvis, your personal assistant. "
            "Tell me what to remember, who to follow up with, or what to remind you about."
        )
    if text is None:
        return "Got it. I can only read text messages for now."
    return f"Noted: \"{text[:200]}\". I'll get smarter about this soon."


async def handle_payload(payload: dict, background: BackgroundTasks) -> int:
    """Process one webhook payload. Returns the number of new messages handled."""
    handled = 0
    for entry in payload.get("entry", []):
        for change in entry.get("changes", []):
            value = change.get("value", {})
            names = {
                c.get("wa_id"): c.get("profile", {}).get("name") for c in value.get("contacts", [])
            }
            for msg in value.get("messages", []):
                wa_id = msg.get("from")
                msg_id = msg.get("id")
                if not wa_id or not msg_id:
                    continue
                user = await repo.get_or_create_user(wa_id, names.get(wa_id))
                text = _text_of(msg)
                if not await repo.record_inbound(msg_id, user.id, msg.get("type", "unknown"), text):
                    continue  # duplicate delivery from Meta
                handled += 1
                background.add_task(client.send_text, wa_id, _reply_for(user, text))
            # value["statuses"] (sent/delivered/read receipts) are ignored for now.
    return handled


@router.post("")
async def receive(request: Request, background: BackgroundTasks) -> dict:
    raw = await request.body()
    if not _signature_ok(raw, request.headers.get("X-Hub-Signature-256")):
        raise HTTPException(status_code=401, detail="bad signature")
    try:
        payload = json.loads(raw or b"{}")
    except json.JSONDecodeError:
        return {"status": "ignored"}
    try:
        handled = await handle_payload(payload, background)
    except Exception:  # noqa: BLE001 - never make Meta retry because of our bug
        log.exception("whatsapp webhook failed")
        return {"status": "error"}
    return {"status": "ok", "handled": handled}
