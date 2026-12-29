from __future__ import annotations

import base64
import hashlib
import secrets
from datetime import UTC, datetime, timedelta
from typing import Annotated
from urllib.parse import urlencode
from uuid import uuid4

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from google.auth.exceptions import GoogleAuthError
from google.auth.transport.requests import Request as GoogleRequest
from google.oauth2 import id_token as google_id_token
from itsdangerous import BadSignature, URLSafeTimedSerializer
from sqlalchemy import text
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.config import settings
from app.database import get_session

router = APIRouter(prefix="/auth", tags=["authentication"])
SessionDep = Annotated[Session, Depends(get_session)]
COOKIE_NAME, STATE_COOKIE = "kf_session", "kf_oauth_state"


def _serializer():
    secret = settings.session_secret.get_secret_value()
    if len(secret) < 32:
        raise HTTPException(503, "Authentication is not configured")
    return URLSafeTimedSerializer(secret, salt="knowledgeforge-google-oauth")


def _hash(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def _set_cookie(response, name, value, age):
    response.set_cookie(
        name,
        value,
        max_age=age,
        httponly=True,
        secure=settings.session_cookie_secure,
        samesite="lax",
        path="/",
    )


@router.get("/google/start")
def google_start():
    if not settings.google_client_id or not settings.google_redirect_uri:
        raise HTTPException(503, "Google sign-in is not configured")
    state, nonce = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
    verifier = secrets.token_urlsafe(64)
    challenge = (
        base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    )
    params = {
        "client_id": settings.google_client_id,
        "redirect_uri": settings.google_redirect_uri,
        "response_type": "code",
        "scope": "openid email profile",
        "state": state,
        "nonce": nonce,
        "prompt": "select_account",
        "code_challenge": challenge,
        "code_challenge_method": "S256",
    }
    response = Response(
        status_code=302,
        headers={"Location": "https://accounts.google.com/o/oauth2/v2/auth?" + urlencode(params)},
    )
    _set_cookie(
        response,
        STATE_COOKIE,
        _serializer().dumps({"state": state, "nonce": nonce, "verifier": verifier}),
        600,
    )
    return response


@router.get("/google/callback")
async def google_callback(request: Request, session: SessionDep):
    code, state, signed = (
        request.query_params.get("code"),
        request.query_params.get("state"),
        request.cookies.get(STATE_COOKIE),
    )
    if request.query_params.get("error") or not code or not state or not signed:
        raise HTTPException(400, "Invalid or cancelled Google OAuth callback")
    try:
        expected = _serializer().loads(signed, max_age=600)
    except BadSignature as exc:
        raise HTTPException(400, "OAuth state expired or invalid") from exc
    if not secrets.compare_digest(state, expected["state"]):
        raise HTTPException(400, "OAuth state mismatch")
    secret = settings.google_client_secret.get_secret_value()
    if not secret:
        raise HTTPException(503, "Google sign-in is not configured")
    async with httpx.AsyncClient(timeout=15) as client:
        token = await client.post(
            "https://oauth2.googleapis.com/token",
            data={
                "code": code,
                "client_id": settings.google_client_id,
                "client_secret": secret,
                "redirect_uri": settings.google_redirect_uri,
                "grant_type": "authorization_code",
                "code_verifier": expected["verifier"],
            },
        )
        if token.status_code != 200 or not token.json().get("id_token"):
            raise HTTPException(401, "Google authorization failed")
        raw_id_token = token.json()["id_token"]
    try:
        identity = await run_in_threadpool(
            google_id_token.verify_oauth2_token,
            raw_id_token,
            GoogleRequest(),
            settings.google_client_id,
        )
    except (GoogleAuthError, ValueError) as exc:
        raise HTTPException(401, "Invalid Google identity token") from exc
    if identity.get("nonce") != expected["nonce"]:
        raise HTTPException(401, "Google identity nonce mismatch")
    if identity.get("email_verified") not in {"true", True}:
        raise HTTPException(403, "A verified Google email is required")
    subject, email = identity.get("sub"), identity.get("email", "").lower()
    if not subject or not email:
        raise HTTPException(401, "Incomplete Google identity")
    user_id = session.execute(
        text("SELECT id FROM users WHERE google_subject=:sub"), {"sub": subject}
    ).scalar_one_or_none()
    if user_id is None:
        if session.execute(
            text("SELECT id FROM users WHERE lower(email)=:email"), {"email": email}
        ).scalar_one_or_none():
            raise HTTPException(409, "Email already linked to another identity")
        user_id = uuid4()
        session.execute(
            text(
                "INSERT INTO users (id,google_subject,email,name,picture_url,email_verified) VALUES (:id,:sub,:email,:name,:picture,true)"
            ),
            {
                "id": user_id,
                "sub": subject,
                "email": email,
                "name": identity.get("name") or email,
                "picture": identity.get("picture"),
            },
        )
    else:
        session.execute(
            text(
                "UPDATE users SET email=:email,name=:name,picture_url=:picture,email_verified=true,updated_at=now() WHERE id=:id"
            ),
            {
                "id": user_id,
                "email": email,
                "name": identity.get("name") or email,
                "picture": identity.get("picture"),
            },
        )
    raw = secrets.token_urlsafe(48)
    expires = datetime.now(UTC) + timedelta(days=settings.session_ttl_days)
    session.execute(
        text(
            "INSERT INTO user_sessions (id,user_id,token_hash,expires_at) VALUES (:id,:uid,:hash,:expires)"
        ),
        {"id": uuid4(), "uid": user_id, "hash": _hash(raw), "expires": expires},
    )
    session.commit()
    response = Response(status_code=303, headers={"Location": settings.frontend_url or "/"})
    _set_cookie(response, COOKIE_NAME, raw, settings.session_ttl_days * 86400)
    response.delete_cookie(
        STATE_COOKIE, path="/", secure=settings.session_cookie_secure, httponly=True, samesite="lax"
    )
    return response


@router.get("/me")
def me(request: Request, session: SessionDep):
    user_id = getattr(request.state, "user_id", None)
    if user_id is None:
        raise HTTPException(401, "Authentication required")
    row = (
        session.execute(
            text("SELECT id,email,name,picture_url FROM users WHERE id=:id"), {"id": user_id}
        )
        .mappings()
        .one()
    )
    return dict(row)


@router.post("/logout", status_code=204)
def logout(request: Request, response: Response, session: SessionDep):
    raw = request.cookies.get(COOKIE_NAME)
    if raw:
        session.execute(
            text("DELETE FROM user_sessions WHERE token_hash=:hash"), {"hash": _hash(raw)}
        )
        session.commit()
    response.delete_cookie(
        COOKIE_NAME, path="/", secure=settings.session_cookie_secure, httponly=True, samesite="lax"
    )
    response.status_code = 204
    return response
