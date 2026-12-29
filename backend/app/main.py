from contextlib import asynccontextmanager
from threading import Event, Thread

from fastapi import FastAPI, HTTPException
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.auth import router as auth_router
from app.config import settings
from app.database import engine
from app.routes import router
from app.security import authentication_and_ownership
from app.worker import run_worker


@asynccontextmanager
async def lifespan(_: FastAPI):
    stop_event = Event()
    worker = None
    if settings.ingestion_worker_enabled:
        worker = Thread(
            target=run_worker,
            args=(stop_event, settings.ingestion_poll_interval_seconds),
            name="knowledgeforge-ingestion",
            daemon=True,
        )
        worker.start()
    try:
        yield
    finally:
        stop_event.set()
        if worker is not None:
            worker.join(timeout=5)


app = FastAPI(title="KnowledgeForge API", version="0.1.0", lifespan=lifespan)
app.middleware("http")(authentication_and_ownership)
app.include_router(auth_router)
app.include_router(router)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/health/ready")
def readiness() -> dict[str, str]:
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    except SQLAlchemyError as exc:
        raise HTTPException(status_code=503, detail="Database unavailable") from exc
    return {"status": "ready", "database": "connected"}
