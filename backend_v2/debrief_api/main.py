from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from .auth import router as auth_router
from .config import Settings
from .db import make_engine, make_session_factory
from .meetings import router as meetings_router


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings.from_env()
    engine = make_engine(settings.database_url)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        try:
            yield
        finally:
            engine.dispose()

    app = FastAPI(title="Debrief Backend API", version="0.1.0", lifespan=lifespan)
    app.state.settings = settings
    app.state.session_factory = make_session_factory(engine)
    app.include_router(auth_router)
    app.include_router(meetings_router)

    @app.get("/health", tags=["Health"])
    def health():
        return {"status": "ok"}

    @app.get("/ready", tags=["Health"])
    def ready(request: Request):
        try:
            with request.app.state.session_factory() as session:
                session.execute(text("SELECT 1"))
                # Check that both required tables exist without reading any meeting data.
                session.execute(text("SELECT id FROM users WHERE 1 = 0"))
                session.execute(text("SELECT id FROM meetings WHERE 1 = 0"))
        except SQLAlchemyError:
            raise HTTPException(status_code=503, detail="Database not ready") from None
        return {"status": "ready"}

    return app
