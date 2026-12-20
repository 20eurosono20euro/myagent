"""Percorsi applicativi portabili (XDG su Linux; override espliciti).

I dati non vivono nella directory dell'app: configurazione, dati, stato,
runtime e log stanno nelle directory standard dell'utente (docs/02-architecture.md
§3, §11). Tutte le directory sono create con permessi `0700`; il file DB e i
file sensibili con `0600`.

Variabili d'ambiente rispettate: `XDG_DATA_HOME`, `XDG_CONFIG_HOME`,
`XDG_STATE_HOME`, `XDG_RUNTIME_DIR`. Ogni percorso può essere sovrascritto da
`Settings` (env `MYAGENTD_*_DIR`, flag CLI).
"""

from __future__ import annotations

import os
import stat
from dataclasses import dataclass
from pathlib import Path

APP_SLUG = "myagentd"

_DIR_MODE = 0o700
_FILE_MODE = 0o600


@dataclass(frozen=True)
class AppPaths:
    data_dir: Path
    config_dir: Path
    runtime_dir: Path
    state_dir: Path
    log_dir: Path
    db_path: Path
    vault_file: Path


def _env_path(name: str) -> Path | None:
    raw = os.environ.get(name)
    if not raw:
        return None
    return Path(raw).expanduser()


def resolve_paths(
    *,
    data_dir: str | Path | None = None,
    config_dir: str | Path | None = None,
    runtime_dir: str | Path | None = None,
    log_dir: str | Path | None = None,
    db_path: str | Path | None = None,
    app_slug: str = APP_SLUG,
) -> AppPaths:
    """Risolve i percorsi senza crearli (vedi `ensure_directories`)."""

    home = Path.home()
    xdg_data = _env_path("XDG_DATA_HOME") or (home / ".local" / "share")
    xdg_config = _env_path("XDG_CONFIG_HOME") or (home / ".config")
    xdg_state = _env_path("XDG_STATE_HOME") or (home / ".local" / "state")
    xdg_runtime = _env_path("XDG_RUNTIME_DIR")

    data = Path(data_dir).expanduser() if data_dir is not None else xdg_data / app_slug
    config = Path(config_dir).expanduser() if config_dir is not None else xdg_config / app_slug
    runtime = (
        Path(runtime_dir).expanduser()
        if runtime_dir is not None
        else (xdg_runtime / app_slug if xdg_runtime is not None else home / ".run" / app_slug)
    )
    state = xdg_state / app_slug
    logs = Path(log_dir).expanduser() if log_dir is not None else state / "logs"
    db = Path(db_path).expanduser() if db_path is not None else data / f"{app_slug}.sqlite3"
    vault = data / "vault.json"
    return AppPaths(
        data_dir=data,
        config_dir=config,
        runtime_dir=runtime,
        state_dir=state,
        log_dir=logs,
        db_path=db,
        vault_file=vault,
    )


def _ensure_dir(path: Path, *, mode: int = _DIR_MODE) -> None:
    path.mkdir(parents=True, exist_ok=True)
    try:
        current = stat.S_IMODE(path.stat().st_mode)
        if current != mode:
            path.chmod(mode)
    except OSError:
        # Permessi non modificabili (es. filesystem senza POSIX): il chiamante
        # deciderà se è un errore fatale; qui non nascondiamo la directory.
        pass


def ensure_directories(paths: AppPaths) -> AppPaths:
    """Crea (0700) le directory di dati, config, runtime, stato e log."""

    for directory in (
        paths.data_dir,
        paths.config_dir,
        paths.runtime_dir,
        paths.state_dir,
        paths.log_dir,
    ):
        _ensure_dir(directory)
    return paths


def ensure_private_file(path: Path, *, mode: int = _FILE_MODE) -> None:
    """Imposta `0600` sul file indicato (se esiste)."""

    try:
        if path.exists():
            path.chmod(mode)
    except OSError:
        pass


__all__ = [
    "APP_SLUG",
    "AppPaths",
    "ensure_directories",
    "ensure_private_file",
    "resolve_paths",
]
