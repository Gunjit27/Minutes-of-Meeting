from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect


def test_upgrade_downgrade_upgrade(database_url):
    url = database_url
    config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    config.attributes["database_url"] = url
    engine = create_engine(url)
    try:
        command.upgrade(config, "head")
        assert {"users", "meetings"}.issubset(inspect(engine).get_table_names())
        command.check(config)
        command.downgrade(config, "base")
        assert "meetings" not in inspect(engine).get_table_names()
        assert "users" not in inspect(engine).get_table_names()
        command.upgrade(config, "head")
        assert "meetings" in inspect(engine).get_table_names()
    finally:
        engine.dispose()
