"""Data access for users and inbound messages."""
from __future__ import annotations

from dataclasses import dataclass

from app import db


@dataclass
class User:
    id: str
    phone: str
    name: str | None
    created: bool  # True when this call created the row


async def get_or_create_user(wa_id: str, name: str | None) -> User:
    """Find a user by WhatsApp id (or phone), creating the row on first contact."""
    phone = "+" + wa_id.lstrip("+")
    async with db.pool().connection() as conn:
        cur = await conn.execute(
            """
            INSERT INTO users (phone, wa_id, name)
            VALUES (%s, %s, %s)
            ON CONFLICT (phone) DO UPDATE
               SET wa_id = EXCLUDED.wa_id,
                   name  = COALESCE(users.name, EXCLUDED.name)
            RETURNING id::text, phone, name, (xmax = 0) AS created
            """,
            (phone, wa_id, name),
        )
        row = await cur.fetchone()
    return User(id=row[0], phone=row[1], name=row[2], created=bool(row[3]))


async def record_inbound(wa_message_id: str, user_id: str, msg_type: str, body: str | None) -> bool:
    """Store a message once. Returns False if Meta already delivered it (retry)."""
    async with db.pool().connection() as conn:
        cur = await conn.execute(
            """
            INSERT INTO inbound_messages (wa_message_id, user_id, msg_type, body)
            VALUES (%s, %s, %s, %s)
            ON CONFLICT (wa_message_id) DO NOTHING
            """,
            (wa_message_id, user_id, msg_type, body),
        )
        return cur.rowcount == 1
