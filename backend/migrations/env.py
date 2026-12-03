"""Alembic async environment for ACCESSGRID AI."""

from __future__ import annotations

import asyncio
from logging.config import fileConfig

from alembic import context
from sqlalchemy import pool
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import async_engine_from_config

from app.core.config import get_settings
from app.db.base import Base
import app.models  # noqa: F401  (register all metadata)

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def _database_url() -> str:
    x_args = context.get_x_argument(as_dictionary=True)
    import os

    settings = get_settings()
    explicit = x_args.get("db_url") or os.environ.get("ALEMBIC_DATABASE_URL")
    if explicit:
        if settings.test_mode:
            from sqlalchemy.engine import make_url
            if make_url(explicit) != make_url(settings.database_url):
                raise ValueError("ALEMBIC_DATABASE_URL must match the isolated test database")
        return explicit
    return settings.database_url


def run_migrations_offline() -> None:
    context.configure(
        url=_database_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def include_object(object, name, type_, reflected, compare_to):
    """Ignore PostGIS system tables (tiger, spatial_ref_sys, topology...)."""
    if type_ == "table":
        schema = getattr(object, "schema", None)
        if schema not in (None, "public"):
            return False
        if reflected and name not in target_metadata.tables:
            return False
    if type_ == "index" and reflected:
        table = getattr(object, "table", None)
        if table is not None and table.name not in target_metadata.tables:
            return False
    return True


def do_run_migrations(connection: Connection) -> None:
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        compare_type=True,
        include_schemas=False,
        include_object=include_object,
    )
    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    section = config.get_section(config.config_ini_section, {})
    section["sqlalchemy.url"] = _database_url()
    connectable = async_engine_from_config(
        section, prefix="sqlalchemy.", poolclass=pool.NullPool
    )
    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)
    await connectable.dispose()


def run_migrations_online() -> None:
    asyncio.run(run_async_migrations())


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
