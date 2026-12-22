"""Store ombra e scansione del workspace per i checkpoint (CKPT-01..03).

- `scan_workspace`: cammina la root del progetto senza seguire symlink,
  applica le esclusioni di default (`.git`, `.hg`, `.svn`, `.ssh`, `.aws`,
  `.gnupg`, `node_modules`, `.venv`, `venv`, `__pycache__`, cache, `dist`,
  `build`, `.env*`, `*.pem`, `*.key`, `*.p12`, `*.pfx`, `*.kdbx`, `*.token`,
  `id_rsa*`, `id_ed25519*`, `.netrc`, `.npmrc`, `.pypirc`, `.gitconfig`,
  `.git-credentials`, `credentials*`, symlink, file oltre `max_file_bytes`) e i
  limiti (`max_files`, `max_total_bytes`). Se `store` è fornito salva i blob
  (dedup per sha256); altrimenti calcola solo gli hash (per il diff dei rewind).
- `ShadowStore`: store content-addressed locale (`objects/<2 hex>/<sha256>`,
  0600) + manifest JSON (`manifests/<checkpoint_id>.json`, 0600); directory
  0700. Espone `put_blob`, `read_blob`, `write_manifest`, `delete_manifest`,
  `gc(referenced)`.
- `safe_restore_path`: valida un path relativo del manifest per il ripristino
  (niente assoluti/`..`/escape, nessun componente symlink, target non dir).
"""

from __future__ import annotations

import contextlib
import fnmatch
import hashlib
import os
import secrets
import stat
import tempfile
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

DEFAULT_EXCLUDED_DIRS = frozenset(
    {
        ".git",
        ".ssh",
        ".aws",
        ".gnupg",
        ".hg",
        ".svn",
        "node_modules",
        ".venv",
        "venv",
        "__pycache__",
        ".mypy_cache",
        ".pytest_cache",
        ".ruff_cache",
        "dist",
        "build",
    }
)
DEFAULT_EXCLUDED_PATTERNS = (
    ".env",
    ".env.*",
    "*.pem",
    "*.key",
    "*.p12",
    "*.pfx",
    "*.kdbx",
    "*.token",
    "id_rsa*",
    "id_ed25519*",
    ".netrc",
    ".npmrc",
    ".pypirc",
    ".gitconfig",
    ".git-credentials",
    "credentials",
    "credentials.*",
)


@dataclass(slots=True)
class ScannedFile:
    path: str
    sha256: str
    size: int
    mode: int


@dataclass(slots=True)
class ScanResult:
    files: list[ScannedFile] = field(default_factory=list)
    excluded: list[dict[str, str]] = field(default_factory=list)
    omitted: list[str] = field(default_factory=list)
    reasons: list[str] = field(default_factory=list)
    partial: bool = False

    def add_reason(self, reason: str) -> None:
        self.partial = True
        if reason not in self.reasons:
            self.reasons.append(reason)


def _pattern_excluded(name: str) -> bool:
    return any(fnmatch.fnmatch(name, pattern) for pattern in DEFAULT_EXCLUDED_PATTERNS)


def _read_file_bytes(path: Path) -> tuple[bytes, int]:
    """Legge un file senza seguire symlink (O_NOFOLLOW) e ne ritorna bytes e mode."""

    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
    fd = os.open(path, flags)
    try:
        info = os.fstat(fd)
        chunks: list[bytes] = []
        while True:
            chunk = os.read(fd, 1024 * 1024)
            if not chunk:
                break
            chunks.append(chunk)
        return b"".join(chunks), stat.S_IMODE(info.st_mode)
    finally:
        os.close(fd)


def scan_workspace(
    root: Path,
    *,
    store: Any | None = None,
    max_file_bytes: int,
    max_files: int,
    max_total_bytes: int,
) -> ScanResult:
    """Scansiona la root del progetto e (se `store`) salva i blob; non segue symlink."""

    result = ScanResult()
    base = root.resolve()
    if not base.is_dir():
        raise FileNotFoundError("root del progetto non disponibile")
    total_bytes = 0
    stack: list[tuple[Path, str]] = [(base, "")]
    while stack:
        directory, prefix = stack.pop()
        try:
            entries = sorted(os.scandir(directory), key=lambda entry: entry.name)
        except OSError:
            result.excluded.append({"path": prefix.rstrip("/") or ".", "reason": "unreadable_dir"})
            result.add_reason("unreadable_dir")
            continue
        for entry in entries:
            name = entry.name
            rel = f"{prefix}{name}"
            try:
                if entry.is_symlink():
                    result.excluded.append({"path": rel, "reason": "symlink"})
                    continue
                if entry.is_dir(follow_symlinks=False):
                    if name in DEFAULT_EXCLUDED_DIRS:
                        result.excluded.append({"path": rel, "reason": "excluded_dir"})
                    else:
                        stack.append((Path(entry.path), f"{rel}/"))
                    continue
                if not entry.is_file(follow_symlinks=False):
                    result.excluded.append({"path": rel, "reason": "special_file"})
                    continue
                if _pattern_excluded(name):
                    result.excluded.append({"path": rel, "reason": "excluded_pattern"})
                    continue
                info = entry.stat(follow_symlinks=False)
                size = int(info.st_size)
                if size > max_file_bytes:
                    result.excluded.append({"path": rel, "reason": "oversize"})
                    result.add_reason("file_oversize_excluded")
                    continue
                if len(result.files) >= max_files:
                    result.omitted.append(rel)
                    result.add_reason("max_files_exceeded")
                    continue
                if total_bytes + size > max_total_bytes:
                    result.omitted.append(rel)
                    result.add_reason("max_total_bytes_exceeded")
                    continue
                data, mode = _read_file_bytes(Path(entry.path))
                sha = hashlib.sha256(data).hexdigest()
                if store is not None:
                    store.put_blob(data, sha)
                result.files.append(ScannedFile(path=rel, sha256=sha, size=len(data), mode=mode))
                total_bytes += len(data)
            except OSError:
                result.excluded.append({"path": rel, "reason": "unreadable"})
                result.add_reason("unreadable_file")
    result.files.sort(key=lambda item: item.path)
    result.excluded.sort(key=lambda item: item["path"])
    result.omitted.sort()
    return result


def safe_restore_path(root: Path, rel: str) -> Path | None:
    """Ritorna il path di destinazione se sicuro; `None` se non ripristinabile."""

    if not isinstance(rel, str) or not rel or rel.startswith("/") or "\\" in rel:
        return None
    parts = [part for part in rel.split("/") if part not in ("", ".")]
    if not parts or any(part == ".." for part in parts):
        return None
    base = root.resolve()
    current = base
    for part in parts[:-1]:
        current = current / part
        if current.is_symlink():
            return None
        if current.exists() and not current.is_dir():
            return None
    target = current / parts[-1]
    if target.is_symlink() or target.is_dir():
        return None
    try:
        target.resolve().relative_to(base)
    except ValueError:
        return None
    return target


_O_DIRECTORY = getattr(os, "O_DIRECTORY", 0)
_O_NOFOLLOW = getattr(os, "O_NOFOLLOW", 0)


def _split_restore_rel(rel: str) -> list[str] | None:
    if not isinstance(rel, str) or not rel or rel.startswith("/") or "\\" in rel:
        return None
    parts = [part for part in rel.split("/") if part not in ("", ".")]
    if not parts or any(part == ".." for part in parts):
        return None
    return parts


def open_restore_parent(root: Path, rel: str, *, create_parents: bool) -> tuple[int, str] | None:
    """Apre la directory padre di `rel` con soli `dir_fd` + `O_NOFOLLOW` (F-09).

    Ogni componente è aperto relativamente al fd precedente con
    `O_DIRECTORY|O_NOFOLLOW`: un symlink (anche creato tra check e restore)
    non viene mai seguito e l'operazione fallisce. Ritorna `(parent_fd, name)`
    oppure `None`; il chiamante deve chiudere `parent_fd`.
    """

    parts = _split_restore_rel(rel)
    if parts is None:
        return None
    flags = os.O_RDONLY | _O_DIRECTORY | _O_NOFOLLOW
    try:
        fd = os.open(root, flags)
    except OSError:
        return None
    try:
        for part in parts[:-1]:
            try:
                nxt = os.open(part, flags, dir_fd=fd)
            except FileNotFoundError:
                if not create_parents:
                    raise
                os.mkdir(part, 0o755, dir_fd=fd)
                nxt = os.open(part, flags, dir_fd=fd)
            os.close(fd)
            fd = nxt
    except OSError:
        os.close(fd)
        return None
    return fd, parts[-1]


def write_restore_file(parent_fd: int, name: str, data: bytes, mode: int) -> bool:
    """Scrive `data` in `name` dentro `parent_fd` in modo atomico e senza seguire symlink."""

    try:
        info = os.stat(name, dir_fd=parent_fd, follow_symlinks=False)
    except FileNotFoundError:
        info = None
    except OSError:
        return False
    if info is not None and (stat.S_ISLNK(info.st_mode) or stat.S_ISDIR(info.st_mode)):
        return False
    tmp_name = f".ckpt-{secrets.token_hex(8)}"
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | _O_NOFOLLOW
    try:
        fd = os.open(tmp_name, flags, 0o600, dir_fd=parent_fd)
    except OSError:
        return False
    try:
        view = memoryview(data)
        while view:
            written = os.write(fd, view)
            if written <= 0:
                raise OSError("scrittura incompleta")
            view = view[written:]
        os.fsync(fd)
        os.fchmod(fd, mode & 0o777)
    except OSError:
        os.close(fd)
        with contextlib.suppress(OSError):
            os.unlink(tmp_name, dir_fd=parent_fd)
        return False
    os.close(fd)
    try:
        # `os.replace` opera dentro gli stessi dir_fd: anche se `name` fosse
        # diventato un symlink viene sostituito il link, mai il target.
        os.replace(tmp_name, name, src_dir_fd=parent_fd, dst_dir_fd=parent_fd)
    except OSError:
        with contextlib.suppress(OSError):
            os.unlink(tmp_name, dir_fd=parent_fd)
        return False
    return True


def unlink_restore_file(parent_fd: int, name: str) -> bool:
    """Rimuove un file regolare dentro `parent_fd` senza seguire symlink."""

    try:
        info = os.stat(name, dir_fd=parent_fd, follow_symlinks=False)
    except OSError:
        return False
    if not stat.S_ISREG(info.st_mode):
        return False
    try:
        os.unlink(name, dir_fd=parent_fd)
    except OSError:
        return False
    return True


class ShadowStore:
    """Store content-addressed locale dei checkpoint del workspace."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.objects_dir = root / "objects"
        self.manifests_dir = root / "manifests"

    def ensure(self) -> None:
        for directory in (self.root, self.objects_dir, self.manifests_dir):
            directory.mkdir(parents=True, exist_ok=True)
            with _suppress_oserror():
                os.chmod(directory, 0o700)

    def blob_path(self, sha256: str) -> Path:
        return self.objects_dir / sha256[:2] / sha256

    def has_blob(self, sha256: str) -> bool:
        return self.blob_path(sha256).is_file()

    def put_blob(self, data: bytes, sha256: str) -> str:
        self.ensure()
        target = self.blob_path(sha256)
        if target.is_file():
            return sha256
        target.parent.mkdir(parents=True, exist_ok=True)
        with _suppress_oserror():
            os.chmod(target.parent, 0o700)
        fd, tmp_name = tempfile.mkstemp(prefix=".tmp-", dir=target.parent)
        tmp = Path(tmp_name)
        try:
            with os.fdopen(fd, "wb") as handle:
                handle.write(data)
                handle.flush()
                os.fsync(handle.fileno())
            os.chmod(tmp, 0o600)
            os.replace(tmp, target)
        finally:
            if tmp.exists():
                with _suppress_oserror():
                    tmp.unlink()
        return sha256

    def read_blob(self, sha256: str) -> bytes:
        return self.blob_path(sha256).read_bytes()

    def write_manifest(self, checkpoint_id: str, manifest: dict[str, Any]) -> None:
        import json

        self.ensure()
        target = self.manifests_dir / f"{checkpoint_id}.json"
        fd, tmp_name = tempfile.mkstemp(prefix=".tmp-", dir=self.manifests_dir)
        tmp = Path(tmp_name)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write(json.dumps(manifest, ensure_ascii=False, separators=(",", ":")))
                handle.flush()
                os.fsync(handle.fileno())
            os.chmod(tmp, 0o600)
            os.replace(tmp, target)
        finally:
            if tmp.exists():
                with _suppress_oserror():
                    tmp.unlink()

    def delete_manifest(self, checkpoint_id: str) -> None:
        with _suppress_oserror():
            (self.manifests_dir / f"{checkpoint_id}.json").unlink()

    def iter_blob_hashes(self) -> Iterator[str]:
        if not self.objects_dir.is_dir():
            return
        for shard in self.objects_dir.iterdir():
            if not shard.is_dir():
                continue
            for blob in shard.iterdir():
                if blob.is_file():
                    yield blob.name

    def delete_blob(self, sha256: str) -> None:
        path = self.blob_path(sha256)
        with _suppress_oserror():
            path.unlink()
        with _suppress_oserror():
            path.parent.rmdir()

    def gc(self, referenced: set[str]) -> int:
        """Elimina i blob non referenziati da nessun manifest sopravvissuto."""

        removed = 0
        for sha in list(self.iter_blob_hashes()):
            if sha not in referenced:
                self.delete_blob(sha)
                removed += 1
        return removed


class _suppress_oserror:
    def __enter__(self) -> None:
        return None

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> bool:
        return isinstance(exc, OSError)


__all__ = [
    "DEFAULT_EXCLUDED_DIRS",
    "DEFAULT_EXCLUDED_PATTERNS",
    "ScanResult",
    "ScannedFile",
    "ShadowStore",
    "safe_restore_path",
    "scan_workspace",
]
