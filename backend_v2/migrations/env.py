import os

from alembic import context
from sqlalchemy import create_engine
from sqlalchemy.pool import NullPool

from debrief_api.models import Base

config = context.config
target_metadata = Base.metadata
url = config.attributes.get("database_url") or os.environ.get("DATABASE_URL")
if not url:
    raise RuntimeError("Set DATABASE_URL before running Alembic")


def run_migrations_offline():
    context.configure(url=url, target_metadata=target_metadata, literal_binds=True, compare_type=True)
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online():
    engine = create_engine(url, poolclass=NullPool)
    try:
        with engine.connect() as connection:
            context.configure(connection=connection, target_metadata=target_metadata, compare_type=True)
            with context.begin_transaction():
                context.run_migrations()
    finally:
        engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
