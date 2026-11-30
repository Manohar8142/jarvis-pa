"""N2 done-check: create a test user, store one fact with a vector, read it back by similarity.
Uses a fake embedding so no API key is needed.  Usage: python scripts/smoke_memory.py"""
import pathlib
import sys

import psycopg

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from app.config import settings  # noqa: E402


def vec(seed: float) -> str:
    return "[" + ",".join(f"{seed if i == 0 else 0.001:.3f}" for i in range(768)) + "]"


def main() -> None:
    with psycopg.connect(settings.database_url, autocommit=True) as conn:
        uid = conn.execute(
            "INSERT INTO users (phone, name) VALUES ('+910000000000', 'Smoke Test') "
            "ON CONFLICT (phone) DO UPDATE SET name = EXCLUDED.name RETURNING id").fetchone()[0]
        conn.execute(
            "INSERT INTO facts (user_id, content, category, embedding, source) VALUES (%s, %s, 'preference', %s::vector, 'manual')",
            (uid, "Prefers WhatsApp voice notes over calls in the morning", vec(1.0)))
        row = conn.execute(
            "SELECT content, 1 - (embedding <=> %s::vector) AS score FROM facts "
            "WHERE user_id = %s AND valid_to IS NULL ORDER BY embedding <=> %s::vector LIMIT 1",
            (vec(0.9), uid, vec(0.9))).fetchone()
        print("nearest fact:", row[0], f"(similarity {row[1]:.3f})")
        conn.execute("DELETE FROM users WHERE id = %s", (uid,))
        print("cleaned up test user. N2 memory check passed.")


if __name__ == "__main__":
    main()
