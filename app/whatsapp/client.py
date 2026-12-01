"""Outbound WhatsApp messages via the Cloud API."""
from __future__ import annotations

import logging

import httpx

from app.config import settings

log = logging.getLogger(__name__)


def configured() -> bool:
    return bool(settings.whatsapp_token and settings.whatsapp_phone_number_id)


async def send_text(to_wa_id: str, text: str) -> None:
    if not configured():
        log.info("WhatsApp not configured; would send to %s: %s", to_wa_id, text)
        return
    url = (
        f"https://graph.facebook.com/{settings.whatsapp_graph_version}/"
        f"{settings.whatsapp_phone_number_id}/messages"
    )
    payload = {
        "messaging_product": "whatsapp",
        "to": to_wa_id,
        "type": "text",
        "text": {"body": text},
    }
    async with httpx.AsyncClient(timeout=10) as client:
        r = await client.post(url, json=payload, headers={"Authorization": f"Bearer {settings.whatsapp_token}"})
    if r.status_code >= 400:
        log.error("WhatsApp send failed %s: %s", r.status_code, r.text[:300])
