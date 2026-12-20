"""Engine SQLite WAL e sessione transazionale (docs/02-architecture.md §5.2).

PRAGMA applicati a ogni connessione: `foreign_keys=ON`, `busy_timeout`,
`journal_mode=WAL`, `synchronous` configurabile (`NORMAL` default, `FULL` per
scritture critiche). Il file DB e i sidecar `-wal`/`-shm` sono forzati a `0600`.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager, suppress
from pathlib import Path

from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from myagentd.core.paths import ensure_private_file
from myagentd.core.settings import Settings, SyncMode


def sqlite_url(db_path: Path) -> str:
    return f"sqlite:///{Path(db_path).as_posix()}"


def _secure_sidecars(db_path: Path) -> None:
    for candidate in (db_path, Path(f"{db_path}-wal"), Path(f"{db_path}-shm")):
        if candidate.exists():
            ensure_private_file(candidate)


def create_db_engine(
    db_path: Path,
    *,
    busy_timeout_ms: int = 5000,
    synchronous: SyncMode = "NORMAL",
) -> Engine:
    """Crea l'engine SQLite con PRAGMA di sicurezza applicati al connect."""

    path = Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with suppress(OSError):
        path.parent.chmod(0o700)

    engine = create_engine(
        sqlite_url(path),
        connect_args={
            "check_same_thread": False,
            "timeout": max(busy_timeout_ms, 1000) / 1000.0,
        },
        pool_pre_ping=True,
    )

    @event.listens_for(engine, "connect")
    def _apply_pragmas(dbapi_connection: object, connection_record: object) -> None:
        cursor = dbapi_connection.cursor()  # type: ignore[attr-defined]
        try:
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.execute(f"PRAGMA busy_timeout={int(busy_timeout_ms)}")
            cursor.execute("PRAGMA journal_mode=WAL")
            cursor.execute(f"PRAGMA synchronous={synchronous}")
        finally:
            cursor.close()

    return engine


class Database:
    """Wrapper di engine + session factory con sessione a scope transazionale."""

    def __init__(
        self,
        db_path: Path,
        *,
        busy_timeout_ms: int = 5000,
        synchronous: SyncMode = "NORMAL",
    ) -> None:
        self.db_path = Path(db_path)
        self.engine: Engine = create_db_engine(
            self.db_path, busy_timeout_ms=busy_timeout_ms, synchronous=synchronous
        )
        self._session_factory = sessionmaker(bind=self.engine, autoflush=False, expire_on_commit=False)
        # Apri una connessione una volta: crea il file (e applica i PRAGMA),
        # poi stringi i permessi a 0600 prima di qualunque dato applicativo.
        with self.engine.connect():
            pass
        _secure_sidecars(self.db_path)

    @classmethod
    def from_settings(cls, settings: Settings) -> Database:
        return cls(
            settings.resolve_paths().db_path,
            busy_timeout_ms=settings.db_busy_timeout_ms,
            synchronous=settings.db_synchronous,
        )

    @contextmanager
    def session(self) -> Iterator[Session]:
        """Sessione con commit su successo, rollback su eccezione, close sempre."""

        session = self._session_factory()
        try:
            yield session
            session.commit()
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()
            _secure_sidecars(self.db_path)

    def ping(self) -> bool:
        try:
            with self.engine.connect() as connection:
                connection.execute(text("SELECT 1"))
            return True
        except Exception:
            return False

    def dispose(self) -> None:
        self.engine.dispose()


__all__ = ["Database", "create_db_engine", "sqlite_url"]
