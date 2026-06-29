"""Alembic environment.

Pulls the database URL from the app Settings (so migrations and the app agree on
one source of truth) and targets the SQLAlchemy metadata for autogenerate. Runs
synchronously: an async DATABASE_URL is normalized to its sync driver here, which
keeps migrations simple and CI-friendly while the app itself stays fully async."""

from __future__ import annotations

from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, pool

from ai_company.config import get_settings
from ai_company.memory.models import Base

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def _sync_url() -> str:
    """Convert an async SQLAlchemy URL to its sync driver for migrations."""
    url = get_settings().database_url
    return (
        url.replace("+asyncpg", "+psycopg2")
        .replace("+aiosqlite", "")
    )


def run_migrations_offline() -> None:
    context.configure(
        url=_sync_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    section = config.get_section(config.config_ini_section, {})
    section["sqlalchemy.url"] = _sync_url()
    connectable = engine_from_config(section, prefix="sqlalchemy.", poolclass=pool.NullPool)
    with connectable.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
