"""Esecuzione programmatica delle migrazioni Alembic (B-02).

`upgrade_to_head` è idempotente: se lo schema è già alla revisione head non
cambia nulla. `current_revision`/`head_revision` servono a `doctor`, `/status`
e ai test di migrazione.
"""

from __future__ import annotations

import contextlib
from pathlib import Path

from alembic import command
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine

from myagentd.core.paths import ensure_private_file
from myagentd.db.engine import sqlite_url

MIGRATIONS_DIR = Path(__file__).resolve().parent / "migrations"


def _prepare_db_path(db_path: Path) -> Path:
    """Crea la directory del DB (0700) prima che Alembic apra SQLite."""

    path = Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with contextlib.suppress(OSError):
        path.parent.chmod(0o700)
    return path


def build_alembic_config(db_path: Path) -> Config:
    config = Config()
    config.set_main_option("script_location", str(MIGRATIONS_DIR))
    config.set_main_option("sqlalchemy.url", sqlite_url(Path(db_path)))
    config.set_main_option("prepend_sys_path", ".")
    config.set_main_option("path_separator", "os")
    return config


def upgrade_to_head(db_path: Path, revision: str = "head") -> None:
    """Applica tutte le migrazioni fino a `revision` (default head)."""

    path = _prepare_db_path(db_path)
    command.upgrade(build_alembic_config(path), revision)
    ensure_private_file(path)


def downgrade_to(db_path: Path, revision: str) -> None:
    path = _prepare_db_path(db_path)
    command.downgrade(build_alembic_config(path), revision)
    ensure_private_file(path)


def current_revision(db_path: Path) -> str | None:
    path = Path(db_path)
    if not path.exists():
        return None
    engine = create_engine(sqlite_url(path))
    try:
        with engine.connect() as connection:
            return MigrationContext.configure(connection).get_current_revision()
    finally:
        engine.dispose()


def head_revision() -> str | None:
    config = Config()
    config.set_main_option("script_location", str(MIGRATIONS_DIR))
    config.set_main_option("path_separator", "os")
    return ScriptDirectory.from_config(config).get_current_head()


__all__ = [
    "MIGRATIONS_DIR",
    "build_alembic_config",
    "current_revision",
    "downgrade_to",
    "head_revision",
    "upgrade_to_head",
]
