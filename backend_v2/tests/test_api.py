from datetime import datetime, timedelta, timezone
from uuid import uuid4

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from debrief_api.config import Settings
from debrief_api.main import create_app
from debrief_api.models import User


def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}
    assert client.get("/ready").json() == {"status": "ready"}


def test_registration_normalizes_email_and_hashes_password(client, account):
    user, headers = account("ALICE@EXAMPLE.COM")
    assert user["email"] == "alice@example.com"
    assert "password" not in user and "password_hash" not in user
    assert client.get("/auth/me", headers=headers).json()["id"] == user["id"]
    with client.app.state.session_factory() as session:
        stored = session.scalar(select(User).where(User.email == user["email"]))
        assert stored.password_hash.startswith("$argon2id$")
        assert "a-long-example-password" not in stored.password_hash


def test_duplicate_email(client, account):
    account()
    result = client.post("/auth/register", json={"email": "ALICE@example.com", "password": "another-long-password"})
    assert result.status_code == 409


@pytest.mark.parametrize("email,password", [("not-an-email", "a-long-example-password"), ("a@example.com", "short")])
def test_registration_validation(client, email, password):
    assert client.post("/auth/register", json={"email": email, "password": password}).status_code == 422


def test_invalid_credentials(client, account):
    account()
    wrong = client.post("/auth/token", data={"username": "alice@example.com", "password": "incorrect"})
    missing = client.post("/auth/token", data={"username": "missing@example.com", "password": "incorrect"})
    assert wrong.status_code == missing.status_code == 401
    assert wrong.json() == missing.json()
    assert wrong.headers["www-authenticate"] == "Bearer"


def test_auth_required(client):
    for path in ["/auth/me", "/meetings"]:
        assert client.get(path).status_code == 401
    assert client.post("/meetings", json={"title": "Private"}).status_code == 401


def test_expired_or_bad_signature_rejected(client, account, settings):
    user, _ = account()
    now = datetime.now(timezone.utc)
    claims = {"sub": user["id"], "iat": now - timedelta(minutes=5), "exp": now - timedelta(minutes=1), "iss": settings.issuer, "aud": settings.audience}
    expired = jwt.encode(claims, settings.jwt_secret, algorithm="HS256")
    claims["exp"] = now + timedelta(minutes=5)
    wrong_signature = jwt.encode(claims, "wrong-signing-secret-that-is-long-enough", algorithm="HS256")
    for token in (expired, wrong_signature, "not-a-jwt"):
        assert client.get("/meetings", headers={"Authorization": f"Bearer {token}"}).status_code == 401


def test_unknown_user_and_wrong_audience_rejected(client, settings):
    now = datetime.now(timezone.utc)
    for audience in (settings.audience, "other-api"):
        token = jwt.encode({"sub": str(uuid4()), "iat": now, "exp": now + timedelta(minutes=5), "iss": settings.issuer, "aud": audience}, settings.jwt_secret, algorithm="HS256")
        assert client.get("/auth/me", headers={"Authorization": f"Bearer {token}"}).status_code == 401


def test_meeting_crud(client, account):
    _, headers = account()
    created = client.post("/meetings", headers=headers, json={"title": "  Planning  ", "transcript": "Agree on next steps."})
    assert created.status_code == 201, created.text
    meeting = created.json()
    assert meeting["title"] == "Planning"
    path = f"/meetings/{meeting['id']}"
    assert client.get(path, headers=headers).json()["transcript"] == "Agree on next steps."
    summary = client.get("/meetings", headers=headers).json()
    assert [item["id"] for item in summary] == [meeting["id"]]
    assert "transcript" not in summary[0]
    assert client.patch(path, headers=headers, json={"title": "Sprint planning"}).json()["transcript"] == "Agree on next steps."
    assert client.patch(path, headers=headers, json={"transcript": None}).json()["transcript"] is None
    assert client.delete(path, headers=headers).status_code == 204
    assert client.get(path, headers=headers).status_code == 404


def test_cross_user_access_blocked(client, account):
    _, alice = account()
    _, bob = account("bob@example.com")
    meeting_id = client.post("/meetings", headers=alice, json={"title": "Alice private meeting", "transcript": "Private text"}).json()["id"]
    path = f"/meetings/{meeting_id}"
    assert client.get("/meetings", headers=bob).json() == []
    assert client.get(path, headers=bob).status_code == 404
    assert client.patch(path, headers=bob, json={"title": "Changed"}).status_code == 404
    assert client.delete(path, headers=bob).status_code == 404
    assert client.get(path, headers=alice).json()["title"] == "Alice private meeting"


def test_list_pagination(client, account):
    _, headers = account()
    for title in ["One", "Two", "Three"]:
        assert client.post("/meetings", headers=headers, json={"title": title}).status_code == 201
    page1 = client.get("/meetings?limit=2", headers=headers).json()
    page2 = client.get("/meetings?limit=2&offset=2", headers=headers).json()
    assert len(page1) == 2 and len(page2) == 1
    assert len({item["id"] for item in page1 + page2}) == 3
    assert client.get("/meetings?limit=101", headers=headers).status_code == 422
    assert client.get("/meetings?offset=-1", headers=headers).status_code == 422


def test_invalid_meeting_requests(client, account):
    _, headers = account()
    assert client.post("/meetings", headers=headers, json={"title": "   "}).status_code == 422
    meeting_id = client.post("/meetings", headers=headers, json={"title": "Valid"}).json()["id"]
    for data in [{}, {"title": None}, {"title": " "}]:
        assert client.patch(f"/meetings/{meeting_id}", headers=headers, json=data).status_code == 422


def test_persistence_after_restart(settings):
    with TestClient(create_app(settings)) as first:
        assert first.post("/auth/register", json={"email": "persist@example.com", "password": "a-long-example-password"}).status_code == 201
        token = first.post("/auth/token", data={"username": "persist@example.com", "password": "a-long-example-password"}).json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}
        meeting = first.post("/meetings", headers=headers, json={"title": "Saved", "transcript": "Persisted"}).json()
    with TestClient(create_app(settings)) as restarted:
        assert restarted.get(f"/meetings/{meeting['id']}", headers=headers).json()["transcript"] == "Persisted"


def test_unmigrated_database_not_ready(tmp_path, settings):
    empty_settings = Settings(database_url=f"sqlite:///{tmp_path / 'empty.sqlite3'}", jwt_secret=settings.jwt_secret)
    with TestClient(create_app(empty_settings)) as empty:
        assert empty.get("/health").status_code == 200
        assert empty.get("/ready").status_code == 503


def test_token_response_not_cacheable(client, account):
    account()
    token = client.post("/auth/token", data={"username": "alice@example.com", "password": "a-long-example-password"})
    assert token.headers["cache-control"] == "no-store"
    assert token.headers["pragma"] == "no-cache"


def test_client_cannot_set_owner_id(client, account):
    user, headers = account()
    assert client.post("/meetings", headers=headers, json={"title": "No", "owner_id": user["id"]}).status_code == 422
    meeting_id = client.post("/meetings", headers=headers, json={"title": "Owned"}).json()["id"]
    assert client.patch(f"/meetings/{meeting_id}", headers=headers, json={"owner_id": str(uuid4())}).status_code == 422
