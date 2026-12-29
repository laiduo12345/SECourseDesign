"""Alembic environment for the DevForum PostgreSQL schema.

Migrations connect with MIGRATION_DATABASE_URL (the administrative/migration
role).  When DATABASE_URL is also present, the same command provisions that
restricted application role after the schema migration has committed.  Tests may
replace the URL with ``sqlalchemy.url`` through an Alembic Config object.
"""

from __future__ import annotations

import os
import sys
from logging.config import fileConfig
from pathlib import Path

from alembic import context
from sqlalchemy import engine_from_config, pool

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from roles import provision_app_role  # noqa: E402

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = None


def _migration_url() -> str:
    configured = (config.get_main_option("sqlalchemy.url") or "").strip()
    if configured:
        return configured
    url = os.environ.get("MIGRATION_DATABASE_URL", "").strip()
    if not url:
        raise RuntimeError(
            "Set MIGRATION_DATABASE_URL to a PostgreSQL administrative/migration connection"
        )
    return url


def run_migrations_offline() -> None:
    context.configure(
        url=_migration_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    migration_url = _migration_url()
    configuration = config.get_section(config.config_ini_section, {}) or {}
    configuration["sqlalchemy.url"] = migration_url
    connectable = engine_from_config(
        configuration,
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    with connectable.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()

    app_url = os.environ.get("DATABASE_URL", "").strip()
    if app_url:
        provision_app_role(migration_url, app_url)


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
