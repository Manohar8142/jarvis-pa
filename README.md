# Jarvis PA

Personal voice assistant: morning brief calls, talk-back reminders, call screening, research on WhatsApp.

## Run
```bash
cp .env.example .env   # fill keys
docker build -t jarvis-pa . && docker run --env-file .env -p 8000:8000 jarvis-pa
curl localhost:8000/health   # {"status":"ok"}
```

## Voice call (dev)
1. `ngrok http 8000`, put the URL in `PUBLIC_BASE_URL`.
2. Point your Twilio number's Voice webhook to `POST {PUBLIC_BASE_URL}/voice/incoming` (screening).
3. `curl -X POST "localhost:8000/voice/call-me?purpose=brief"` rings your phone.

Pipeline: Twilio Media Streams -> Silero VAD -> Deepgram STT -> Groq LLM -> ElevenLabs Flash TTS (Pipecat).

## Database (N2)
1. Create a free Neon project (region: AWS Asia Pacific, Singapore) and copy the pooled connection string into `.env` as `DATABASE_URL`.
2. `pip install -r requirements.txt`
3. `python scripts/migrate.py`  → prints the tables it created.
4. `python scripts/smoke_memory.py`  → stores one fact with a vector and reads it back.
5. `uvicorn app.main:app --reload`, open `/health` → `{"status":"ok","db":"ok"}`.

Tables: users, contacts, facts (pgvector 768, HNSW cosine), episodes, promises, routines, reminders, call_logs. Every table is per user, so it works for many customers.

## WhatsApp webhook (N3)

1. Run `python scripts/migrate.py` to apply `002_whatsapp.sql` (adds `users.wa_id` and `inbound_messages`).
2. In `.env` set `WHATSAPP_VERIFY_TOKEN` (any random string), `WHATSAPP_APP_SECRET`, `WHATSAPP_TOKEN`, `WHATSAPP_PHONE_NUMBER_ID` (Meta developer app > WhatsApp > API Setup).
3. Start the app and expose it: `uvicorn app.main:app --port 8000` and `ngrok http 8000`.
4. In Meta's WhatsApp > Configuration, set the callback URL to `https://<ngrok>/webhook/whatsapp`, paste the verify token, and subscribe to `messages`.
5. Local test without Meta (leave `WHATSAPP_APP_SECRET` empty):

```bash
curl -s localhost:8000/webhook/whatsapp -H 'Content-Type: application/json' -d '{"entry":[{"changes":[{"value":{"contacts":[{"wa_id":"918142353535","profile":{"name":"Manohar"}}],"messages":[{"from":"918142353535","id":"wamid.test1","type":"text","text":{"body":"hello"}}]}}]}]}'
```

Expect `{"status":"ok","handled":1}` and a new row in `users`. Sending the same id again returns `handled: 0` (Meta retries are deduped).
