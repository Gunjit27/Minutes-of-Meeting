# Debrief backend foundation

This subproject adds a separate authenticated FastAPI service for persistent meeting records. It is the first step toward replacing the original single-meeting, process-global state with owner-scoped database records. The original `main.py`, Streamlit interface, audio pipeline, retrieval implementation and benchmark data are unchanged.

## Implemented in this milestone

- PostgreSQL-compatible SQLAlchemy 2 models for users and meetings, with UUID identifiers, a foreign key, a unique email constraint and an owner-scoped listing index.
- An Alembic migration supporting upgrade and downgrade.
- Registration, password hashing with Argon2id, JWT access tokens and authenticated account lookup.
- Owner-scoped create, list, retrieve, update and delete endpoints for meetings and their transcripts. The owner is always obtained from the authenticated identity, never supplied by the caller.
- Request validation, pagination, transaction boundaries, health/readiness endpoints, and a repository layer.
- Local-development Docker Compose configuration for the API and PostgreSQL, plus integration tests and a GitHub Actions test workflow.

This is not yet the complete multi-user meeting application. Audio ingestion, Q&A, minutes, presentations and the existing Streamlit frontend are not wired to the new endpoints. A transcript can be supplied as text through the new API. The existing application still uses global state; keep it local and do not expose it as a multi-user service.

## Architecture

```text
Client / Swagger UI
        |
        v
FastAPI (port 8001)
        |
        +-- auth: Argon2id password hashing + JWT verification
        |
        +-- meetings: validation + owner-scoped operations
                     |
                     v
               Repository layer
                     |
                     v
                SQLAlchemy
                     |
                     v
                PostgreSQL
              (Alembic schema)
```

The new service is isolated from the existing backend on port 8000. It has a small dependency set and can be tested without downloading speech or retrieval models. The existing root dependency lockfile is not modified.

## Run with Docker Compose

Requires Docker with the Compose plugin. From the repository root:

```bash
cd backend_v2
cp .env.example .env
```

Generate two different random hex strings using:

```bash
python -c "import secrets; print(secrets.token_hex(32))"
```

Set `POSTGRES_PASSWORD` and `JWT_SECRET` in `.env` to the generated values. Also replace the password placeholder in `DATABASE_URL` with the same database password if you plan to run the API directly on the host. Do not commit `.env`. Use hex passwords to avoid URL escaping issues in the provided Compose configuration.

```bash
docker compose up --build -d
docker compose ps
```

The API runs the initial migration on startup. Open <http://127.0.0.1:8001/docs> for Swagger UI. Both published ports are bound to loopback for local development. `GET /ready` checks database connectivity and the presence of required tables.

Stop the services without deleting data:

```bash
docker compose down
```

Do not use `docker compose down -v` unless you intend to delete the database volume.

## Run the API on the host with uv

The backend subproject supports Python 3.13 and 3.14. It is independent of the original project's dependency environment. From `backend_v2`, with `.env` configured as above:

```bash
docker compose up -d db
uv sync --python 3.13
uv run --env-file .env alembic upgrade head
uv run --env-file .env uvicorn debrief_api.main:create_app --factory --port 8001 --reload
```

If you already have PostgreSQL running, set `DATABASE_URL` to the correct `postgresql+psycopg://` URL and omit the database container. For a quick single-machine test, `DATABASE_URL=sqlite:///./local.db` also works. Use PostgreSQL for the intended deployment architecture.

## API usage

All `/meetings` operations require a valid bearer token.

| Method | Path | Purpose |
|---|---|---|
| POST | `/auth/register` | Register using an email and password (12–128 characters) |
| POST | `/auth/token` | Obtain an access token using form-encoded `username` (email) and `password` |
| GET | `/auth/me` | Return the authenticated account |
| POST | `/meetings` | Create an owner-scoped meeting, optionally with transcript text |
| GET | `/meetings?limit=20&offset=0` | List the caller's meetings, without loading transcript text |
| GET | `/meetings/{id}` | Read a meeting and its transcript |
| PATCH | `/meetings/{id}` | Change title or transcript; `null` explicitly clears the transcript |
| DELETE | `/meetings/{id}` | Delete a meeting |
| GET | `/health` | Liveness |
| GET | `/ready` | Database readiness |

Try the flow in Swagger UI:

1. Register an account using `POST /auth/register` with a test email and a strong test password.
2. Select **Authorize**, enter the same email in the username field and your password, then submit.
3. Create a meeting with `POST /meetings`, for example `{"title":"Sprint planning","transcript":"Agree on the release date."}`.
4. Copy its returned ID and retrieve or edit the record. A different account cannot retrieve, modify or delete it; those operations return 404.

JWT tokens expire after 30 minutes by default. To change the token lifetime, set `TOKEN_TTL_MINUTES`. This implementation uses first-party password login, not an external identity provider or a third-party OAuth authorization server.

## Tests

```bash
cd backend_v2
uv sync --python 3.13
uv run python -m pytest -q
```

The default test suite uses real temporary SQLite databases, applies the migration and exercises the FastAPI routes with `TestClient`. It covers registration, password hashing, duplicate accounts, invalid and expired tokens, authorization, cross-user isolation, pagination, validation, persistent storage across app restarts, readiness, non-cacheable token responses, and migration upgrade/downgrade.

For a PostgreSQL integration run, create a **dedicated disposable database** named `debrief_test`, using a role allowed to create and drop schemas in that database. Then set:

```bash
export DEBRIEF_TEST_POSTGRES_URL='postgresql+psycopg://debrief:YOUR_TEST_PASSWORD@127.0.0.1:5432/debrief_test'
uv run python -m pytest -q
```

The fixture requires a database name ending in `_test` and creates a randomly named schema per test. It drops only the schema it created. Never point tests at production data. The GitHub Actions workflow runs the suite against both SQLite and a dedicated PostgreSQL service.

## Current verification

- 18 tests passed locally against SQLite using Python 3.13.
- PostgreSQL migration SQL was generated successfully in offline mode.
- Live PostgreSQL integration and Docker image builds were not run locally; the included workflow and Compose configuration still need execution in an environment with those services available.
- The original audio, retrieval and frontend workflows were not changed or rerun in this milestone.

## Security and deployment boundaries

This foundation is intended for local development. Before public deployment, add TLS, trusted-origin configuration, request size and rate limits (including login protection), secret rotation, appropriate account lifecycle and token revocation, backups and retention/deletion policies. Do not use a shared default JWT secret. The current meeting transcripts are ordinary database text, not application-level encrypted fields. Do not log passwords, JWTs or transcript contents. The legacy application remains unsuitable for shared access.

## Next integration steps

1. Refactor transcription and retrieval functions to accept explicit meeting input and return results without modifying the existing global state. Persist results to the authenticated meeting record, and ensure every retrieval index is isolated by meeting and owner.
2. Introduce Redis and Celery workers with bounded file uploads, durable job status, retries, failure handling and safe cleanup. Ensure workers receive IDs rather than secrets or large transcript payloads.
3. Connect the Streamlit UI to registration/login, meeting selection, protected upload and status polling. Preserve the existing retrieval evaluation and verify it against the refactored pipeline.
4. Add owner-aware caching and invalidation, rate limiting, operational monitoring, and load tests with synthetic meeting data. Record measured performance only after executing the tests.

The existing app and this service can be run separately until the integration is ready; do not advertise completed multi-user transcription or background processing before those stages are implemented and tested.
