"""Provision the restricted application role after migrations have run.

The migration role owns the schema.  The application role receives DML rights
only; audit_logs remains append-only for it.  This function is idempotent and is
invoked by Alembic only when DATABASE_URL is present in the environment.
"""

from __future__ import annotations

import psycopg
from psycopg import sql
from sqlalchemy.engine import make_url


def _dsn(url: str) -> str:
    parsed = make_url(url)
    if parsed.drivername not in {"postgresql+psycopg", "postgresql", "postgres"}:
        raise ValueError("Expected a PostgreSQL SQLAlchemy URL")
    return parsed.set(drivername="postgresql").render_as_string(hide_password=False)


def provision_app_role(migration_url: str, app_url: str) -> None:
    migration = make_url(migration_url)
    app = make_url(app_url)
    if app.drivername not in {"postgresql+psycopg", "postgresql", "postgres"}:
        raise ValueError("DATABASE_URL must use PostgreSQL")
    role = app.username
    password = app.password
    if not role:
        raise ValueError("DATABASE_URL must include an application role name")
    if role == migration.username:
        # The deployment deliberately reuses the migration role; no second role
        # needs to be created.
        return

    try:
        with psycopg.connect(_dsn(migration_url), autocommit=True) as admin:
            # Older databases without an alembic history may call this during a
            # read-only command before the baseline exists; only provision once
            # the baseline tables are present.
            if admin.execute("SELECT to_regclass('public.audit_logs')").fetchone()[0] is None:
                return
            current_user = admin.execute("SELECT current_user").fetchone()[0]
            database = admin.execute("SELECT current_database()").fetchone()[0]

            exists = admin.execute(
                "SELECT 1 FROM pg_roles WHERE rolname = %s", (role,)
            ).fetchone()
            if not exists:
                admin.execute(
                    sql.SQL("CREATE ROLE {} LOGIN").format(sql.Identifier(role))
                )
            if password is not None:
                admin.execute(
                    sql.SQL("ALTER ROLE {} WITH LOGIN PASSWORD {}").format(
                        sql.Identifier(role), sql.Literal(password)
                    )
                )

            admin.execute(
                sql.SQL("GRANT CONNECT ON DATABASE {} TO {}").format(
                    sql.Identifier(database), sql.Identifier(role)
                )
            )
            admin.execute(
                sql.SQL("GRANT USAGE ON SCHEMA public TO {}").format(
                    sql.Identifier(role)
                )
            )
            admin.execute(
                sql.SQL(
                    "GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES "
                    "IN SCHEMA public TO {}"
                ).format(sql.Identifier(role))
            )
            admin.execute(
                sql.SQL("GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO {}").format(
                    sql.Identifier(role)
                )
            )
            # Audit records are append-only for the application role.
            admin.execute(
                sql.SQL("REVOKE UPDATE, DELETE, TRUNCATE ON audit_logs FROM {}").format(
                    sql.Identifier(role)
                )
            )
            admin.execute(
                sql.SQL(
                    "REVOKE INSERT, UPDATE, DELETE, TRUNCATE ON alembic_version FROM {}"
                ).format(sql.Identifier(role))
            )
            # Future migrations run as the same migration role; make new tables
            # and sequences usable without a second manual GRANT step.
            admin.execute(
                sql.SQL(
                    "ALTER DEFAULT PRIVILEGES FOR ROLE {} IN SCHEMA public "
                    "GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO {}"
                ).format(sql.Identifier(current_user), sql.Identifier(role))
            )
            admin.execute(
                sql.SQL(
                    "ALTER DEFAULT PRIVILEGES FOR ROLE {} IN SCHEMA public "
                    "GRANT USAGE, SELECT ON SEQUENCES TO {}"
                ).format(sql.Identifier(current_user), sql.Identifier(role))
            )
    except psycopg.errors.InsufficientPrivilege as exc:
        raise RuntimeError(
            "The migration role needs CREATEROLE/administrative privileges to "
            "provision the restricted DATABASE_URL role; alternatively use an "
            "existing app role managed by the database administrator."
        ) from exc
