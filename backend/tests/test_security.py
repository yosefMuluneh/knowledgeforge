import asyncio
from typing import ClassVar
from uuid import uuid4

from starlette.requests import Request

from app import security
from app.config import settings


class Result:
    def __init__(self, row):
        self.row = row

    def first(self):
        return self.row


class FakeSession:
    rows: ClassVar[list] = []

    def __init__(self, _engine):
        self.results = iter(self.rows)

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return None

    def execute(self, *_args, **_kwargs):
        return Result(next(self.results))


def make_request(path, cookie=None, method="GET", origin=None):
    headers = []
    if cookie:
        headers.append((b"cookie", f"kf_session={cookie}".encode()))
    if origin:
        headers.append((b"origin", origin.encode()))
    return Request(
        {
            "type": "http",
            "method": method,
            "path": path,
            "headers": headers,
            "scheme": "https",
            "server": ("test", 443),
        }
    )


def test_missing_session_is_rejected(monkeypatch):
    monkeypatch.setattr(settings, "auth_enabled", True)
    called = False

    async def next_handler(_request):
        nonlocal called
        called = True

    response = asyncio.run(
        security.authentication_and_ownership(make_request("/workspaces"), next_handler)
    )
    assert response.status_code == 401
    assert not called


def test_workspace_owner_is_checked_before_route(monkeypatch):
    monkeypatch.setattr(settings, "auth_enabled", True)
    user_id, workspace_id = uuid4(), uuid4()
    FakeSession.rows = [(user_id,), (1,)]
    monkeypatch.setattr(security, "Session", FakeSession)
    called = False

    async def next_handler(request):
        nonlocal called
        called = True
        assert request.state.user_id == user_id

    response = asyncio.run(
        security.authentication_and_ownership(
            make_request(f"/workspaces/{workspace_id}/documents", "secret"), next_handler
        )
    )
    assert response is None
    assert called
    assert FakeSession.rows[0][0] == user_id


def test_foreign_workspace_is_hidden_as_not_found(monkeypatch):
    monkeypatch.setattr(settings, "auth_enabled", True)
    FakeSession.rows = [(uuid4(),), None]
    monkeypatch.setattr(security, "Session", FakeSession)
    called = False

    async def next_handler(_request):
        nonlocal called
        called = True

    response = asyncio.run(
        security.authentication_and_ownership(
            make_request(f"/workspaces/{uuid4()}/documents", "secret"), next_handler
        )
    )
    assert response.status_code == 404
    assert not called


def test_mutating_request_rejects_missing_or_foreign_origin(monkeypatch):
    monkeypatch.setattr(settings, "auth_enabled", True)
    monkeypatch.setattr(settings, "frontend_url", "https://knowledgeforge.example")
    called = False

    async def next_handler(_request):
        nonlocal called
        called = True

    response = asyncio.run(
        security.authentication_and_ownership(
            make_request(
                "/auth/logout", "secret", method="POST", origin="https://attacker.example"
            ),
            next_handler,
        )
    )
    assert response.status_code == 403
    assert not called
