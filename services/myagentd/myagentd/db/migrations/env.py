"""Ambiente Alembic per myagentd (sync, SQLite batch mode)."""

from __future__ import annotations

from typing import Any, Literal

from alembic import context
from alembic.autogenerate.api import AutogenContext
from myagentd.db import models as _models  # noqa: F401 - registra i modelli su Base.metadata
from myagentd.db.base import Base, UTCDateTime
from sqlalchemy import engine_from_config, pool

config = context.config
target_metadata = Base.metadata


def include_object(object_: Any, name: str | None, type_: str, reflected: bool, compare_to: Any) -> bool:
    """Ignora le tabelle virtuali FTS5 (create a mano nella migrazione, non nei modelli)."""

    _ = (object_, reflected, compare_to)
    # Tabella virtuale FTS5 + tabelle shadow (conversation_fts_data/_idx/...).
    return not (
        type_ == "table"
        and name is not None
        and (name == "conversation_fts" or name.startswith("conversation_fts_"))
    )


def render_item(type_: str, obj: Any, autogen_context: AutogenContext) -> str | Literal[False]:
    """Rende `UTCDateTime` come `sa.DateTime()` nelle migrazioni generate.

    Evita che i file di migrazione dipendano da classi Python del modello: lo
    schema SQL resta `DATETIME` e la conversione UTC avviene nel TypeDecorator.
    """

    _ = autogen_context
    if type_ == "type" and isinstance(obj, UTCDateTime):
        return "sa.DateTime()"
    return False


def run_migrations_offline() -> None:
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        render_as_batch=True,
        compare_type=True,
        render_item=render_item,
        include_object=include_object,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    section = config.get_section(config.config_ini_section, {}) or {}
    connectable = engine_from_config(section, prefix="sqlalchemy.", poolclass=pool.NullPool)
    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            render_as_batch=True,
            compare_type=True,
            render_item=render_item,
            include_object=include_object,
        )
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
