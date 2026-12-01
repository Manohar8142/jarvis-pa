"""Jarvis PA - FastAPI gateway."""
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app import db
from app.voice.twilio_routes import router as voice_router
from app.whatsapp.routes import router as whatsapp_router


@asynccontextmanager
async def lifespan(_: FastAPI):
    await db.open_pool()
    yield
    await db.close_pool()


app = FastAPI(title="Jarvis PA", version="0.3.0", lifespan=lifespan)
app.include_router(voice_router)
app.include_router(whatsapp_router)


@app.get("/health")
async def health() -> dict:
    return {"status": "ok", "db": await db.ping()}
