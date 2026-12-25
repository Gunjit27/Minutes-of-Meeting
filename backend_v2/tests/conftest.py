from pathlib import Path
import os
import secrets
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.schema import CreateSchema, DropSchema

from debrief_api.config import Settings
from debrief_api.main import create_app

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def database_url(tmp_path):
    """Default to SQLite; optionally exercise the same tests in a disposable PG schema."""
    postgres_url = os.getenv("DEBRIEF_TEST_POSTGRES_URL")
    if not postgres_url:
        yield f"sqlite:///{tmp_path / 'debrief.sqlite3'}"
        return

    url = make_url(postgres_url)
    if url.get_backend_name() != "postgresql" or not (url.database or "").endswith("_test"):
        raise ValueError("DEBRIEF_TEST_POSTGRES_URL must point to a dedicated PostgreSQL database ending in _test")
    schema = f"test_{uuid4().hex}"
    admin = create_engine(url)
    created = False
    try:
        with admin.begin() as connection:
            connection.execute(CreateSchema(schema))
        created = True
        isolated_url = url.update_query_dict({"options": f"-csearch_path={schema}"})
        yield isolated_url.render_as_string(hide_password=False)
    finally:
        try:
            if created:
                with admin.begin() as connection:
                    connection.execute(DropSchema(schema, cascade=True))
        finally:
            admin.dispose()


@pytest.fixture
def settings(database_url):
    config = Config(str(ROOT / "alembic.ini"))
    config.attributes["database_url"] = database_url
    command.upgrade(config, "head")
    return Settings(database_url=database_url, jwt_secret=secrets.token_hex(32))


@pytest.fixture
def client(settings):
    with TestClient(create_app(settings)) as c:
        yield c


@pytest.fixture
def account(client):
    def create(email="alice@example.com", password="a-long-example-password"):
        response = client.post("/auth/register", json={"email": email, "password": password})
        assert response.status_code == 201, response.text
        user = response.json()
        token = client.post("/auth/token", data={"username": email, "password": password})
        assert token.status_code == 200, token.text
        return user, {"Authorization": f"Bearer {token.json()['access_token']}"}
    return create
