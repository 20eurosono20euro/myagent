"""Lock single-writer del daemon `myagentd` (B-14, ADR-0002).

SQLite in WAL ha un solo writer e il daemon è l'unico writer della data
directory: due processi `myagentd serve` sulla stessa `data_dir` non devono mai
coesistere. Il lock è un `flock(LOCK_EX)` kernel-held sul file
`<data_dir>/myagentd.lock` (0600): il kernel lo rilascia alla morte del
processo, quindi un file rimasto dopo un crash è innocuo e non va rimosso a
mano. `lock_state()` permette a `myagentd status`/`start` di sapere se il lock
è tenuto senza disturbare un daemon attivo.
"""

from __future__ import annotations

import contextlib
import errno
import fcntl
import os
from pathlib import Path

LOCK_FILENAME = "myagentd.lock"


class DaemonLockError(RuntimeError):
    """Un'altra istanza del daemon tiene già il lock della data directory."""

    def __init__(self, path: Path, pid: int | None = None) -> None:
        self.path = path
        self.pid = pid
        suffix = f" (PID {pid})" if pid else ""
        super().__init__(
            f"un'altra istanza di myagentd è già in esecuzione sulla stessa data directory{suffix}; "
            f"lock: {path}"
        )


class DaemonLock:
    """Lock esclusivo non bloccante sul file di lock della data directory."""

    def __init__(self, data_dir: Path) -> None:
        self.path = data_dir / LOCK_FILENAME
        self._fd: int | None = None

    def acquire(self) -> DaemonLock:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with contextlib.suppress(OSError):
            os.chmod(self.path.parent, 0o700)
        flags = os.O_RDWR | os.O_CREAT | os.O_CLOEXEC
        if hasattr(os, "O_NOFOLLOW"):
            flags |= os.O_NOFOLLOW
        fd = os.open(self.path, flags, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            os.close(fd)
            if exc.errno in (errno.EACCES, errno.EAGAIN):
                raise DaemonLockError(self.path, _read_pid(self.path)) from exc
            raise
        with contextlib.suppress(OSError):
            os.fchmod(fd, 0o600)
        os.ftruncate(fd, 0)
        os.write(fd, f"{os.getpid()}\n".encode("ascii"))
        self._fd = fd
        return self

    def release(self) -> None:
        fd = self._fd
        self._fd = None
        if fd is None:
            return
        try:
            fcntl.flock(fd, fcntl.LOCK_UN)
        except OSError:
            pass
        finally:
            os.close(fd)

    def __enter__(self) -> DaemonLock:
        return self.acquire()

    def __exit__(self, *exc: object) -> None:
        self.release()

    @property
    def held(self) -> bool:
        return self._fd is not None


def _read_pid(path: Path) -> int | None:
    try:
        raw = path.read_text(encoding="utf-8").strip().splitlines()
        return int(raw[0]) if raw and raw[0].isdigit() else None
    except OSError:
        return None


def lock_state(data_dir: Path) -> dict[str, object]:
    """Stato del lock senza acquisirlo in modo persistente (`status`/`start`)."""

    path = data_dir / LOCK_FILENAME
    if not path.exists():
        return {"path": str(path), "held": False}
    try:
        fd = os.open(path, os.O_RDWR | getattr(os, "O_CLOEXEC", 0))
    except OSError:
        return {"path": str(path), "held": False}
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            if exc.errno in (errno.EACCES, errno.EAGAIN):
                return {"path": str(path), "held": True, "pid": _read_pid(path)}
            return {"path": str(path), "held": False}
        fcntl.flock(fd, fcntl.LOCK_UN)
        return {"path": str(path), "held": False}
    finally:
        os.close(fd)


__all__ = ["LOCK_FILENAME", "DaemonLock", "DaemonLockError", "lock_state"]
