import hashlib
from urllib.parse import urlsplit
from uuid import UUID

from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.orm import Session
from starlette.requests import Request

from app.auth import COOKIE_NAME
from app.config import settings
from app.database import engine


async def authentication_and_ownership(request: Request, call_next):
    if not settings.auth_enabled:
        request.state.user_id = None
        return await call_next(request)
    path = request.url.path
    if path.startswith(("/health", "/auth/google/")):
        return await call_next(request)
    if request.method not in {"GET", "HEAD", "OPTIONS"}:
        parsed = urlsplit(settings.frontend_url)
        expected_origin = (
            f"{parsed.scheme}://{parsed.netloc}" if parsed.scheme and parsed.netloc else ""
        )
        if not expected_origin or request.headers.get("origin") != expected_origin:
            return JSONResponse({"detail": "Invalid request origin"}, status_code=403)
    raw = request.cookies.get(COOKIE_NAME)
    if not raw:
        return JSONResponse({"detail": "Authentication required"}, status_code=401)
    digest = hashlib.sha256(raw.encode()).hexdigest()
    with Session(engine) as session:
        row = session.execute(
            text(
                "SELECT u.id FROM user_sessions s JOIN users u ON u.id=s.user_id WHERE s.token_hash=:hash AND s.expires_at>now()"
            ),
            {"hash": digest},
        ).first()
        if row is None:
            return JSONResponse({"detail": "Session expired or revoked"}, status_code=401)
        user_id = row[0]
        request.state.user_id = user_id
        parts = path.strip("/").split("/")
        if len(parts) >= 2 and parts[0] == "workspaces":
            try:
                workspace_id = UUID(parts[1])
            except ValueError:
                return JSONResponse({"detail": "Workspace not found"}, status_code=404)
            owned = session.execute(
                text("SELECT 1 FROM workspaces WHERE id=:wid AND user_id=:uid"),
                {"wid": workspace_id, "uid": user_id},
            ).first()
            if owned is None:
                return JSONResponse({"detail": "Workspace not found"}, status_code=404)
    return await call_next(request)
