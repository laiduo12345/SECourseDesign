from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy.engine import make_url

ROOT = Path(__file__).resolve().parents[3]


def dsn(url) -> str:
    return make_url(url).set(drivername="postgresql").render_as_string(hide_password=False)


def migration_config(url, monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("MIGRATION_DATABASE_URL", raising=False)
    config = Config(str(ROOT / "backend" / "alembic.ini"))
    # ConfigParser interpolation requires literal percent signs to be escaped.
    config.set_main_option("sqlalchemy.url", url.replace("%", "%%"))
    return config


def upgrade(url, monkeypatch, revision="head"):
    command.upgrade(migration_config(url, monkeypatch), revision)
