"""Formato dell'artefatto di backup, snapshot SQLite online e verifica di integrità (B-11).

Contenitore (file singolo, 0600):

    MAGIC | len(header) 4B big-endian | header JSON | payload

- `payload` è un tar con `manifest.json`, `db/<nome-db>`, `config/<rel>` e,
  solo se il backup include i segreti, `vault.json` e `server_identity.key`;
- con `include_secrets=true` l'intero payload è cifrato AES-256-GCM con chiave
  derivata dalla passphrase write-only tramite Argon2id (salt casuale); il tag
  GCM, il nonce e i parametri KDF stanno nell'header, la passphrase mai;
- l'header contiene `payload_sha256` (sha256 dei byte di payload) e i membri del
  manifest hanno a loro volta `sha256`/`size`: la verifica controlla artefatto,
  payload, manifest e ogni file, poi `PRAGMA integrity_check` sul DB;
- un backup non cifrato non contiene mai segreti: il DB viene sanificato
  (nessuna riga in `credential_secrets`, `idempotency_keys`, `pairing_requests`)
  e `vault.json`/`server_identity.key` non vengono inclusi.

L'estrazione è fail-closed: nomi dei membri allowlist, niente path assoluti,
`..`, symlink o hardlink, limiti di dimensione, directory di staging 0700 e file
0600. Non vengono mai seguiti symlink né letti file speciali dai percorsi
sorgente.

Il ripristino è applicato in modo atomico: target nuovo/vuoto con un singolo
`os.replace` dello staging; con `overwrite` (CLI `--force`) i file extra del
target vengono hardlinkati/copiati nello staging senza seguire symlink, i file
del backup vincono e la directory viene scambiata con rollback in caso di errore.
"""

from __future__ import annotations

import base64
import contextlib
import fnmatch
import hashlib
import io
import json
import os
import shutil
import sqlite3
import stat
import struct
import tarfile
import tempfile
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

from myagentd.secrets.crypto import derive_kek_argon2id, random_bytes
from myagentd.secrets.vault import Argon2Params

MAGIC = b"MYAGENTBACKUP1\n"
FORMAT_VERSION = 1
AAD_PREFIX = b"myagentd:backup:v1|"
_CHUNK = 1024 * 1024
_MAX_HEADER_BYTES = 64 * 1024
_MAX_MANIFEST_BYTES = 512 * 1024
_NONCE_BYTES = 12
_TAG_BYTES = 16
_SALT_BYTES = 16
_HEADER_HASH_PLACEHOLDER = "0" * 64
_TAG_PLACEHOLDER = base64.b64encode(b"\x00" * _TAG_BYTES).decode("ascii")

# Limiti pragmatici (nessuna configurazione dedicata in Settings in questa fetta).
MAX_DB_BYTES = 256 * 1024 * 1024
MAX_ARTIFACT_BYTES = 320 * 1024 * 1024
MAX_CONFIG_FILE_BYTES = 1024 * 1024
MAX_CONFIG_FILES = 200
MAX_CONFIG_TOTAL_BYTES = 8 * 1024 * 1024
MAX_SECRET_FILE_BYTES = 1024 * 1024
MAX_PATH_LENGTH = 240

ARTIFACT_SUFFIX = ".myagentbackup"
DB_MEMBER_PREFIX = "db/"
CONFIG_MEMBER_PREFIX = "config/"
SECRET_MEMBER_NAMES: tuple[str, ...] = ("vault.json", "server_identity.key")

# Esclusioni per i file di configurazione: nomi tipici di segreti non devono
# finire in un backup non cifrato (docs/03-security.md §12, §20).
_CONFIG_EXCLUDED_PATTERNS: tuple[str, ...] = (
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
    "vault.json",
    "server_identity.key",
)

# Tabelle con materiale segreto/chiavi escluse dal backup non cifrato.
_SANITIZED_TABLES: tuple[str, ...] = ("credential_secrets", "idempotency_keys", "pairing_requests")


class BackupError(Exception):
    """Errore di backup/ripristino con messaggio sicuro (nessun segreto/path host)."""

    def __init__(self, message: str, *, code: str = "backup_failed") -> None:
        self.code = code
        self.message = message
        super().__init__(message)


@dataclass(frozen=True, slots=True)
class ArtifactWriteResult:
    sha256: str
    size_bytes: int
    manifest: dict[str, Any]


@dataclass(frozen=True, slots=True)
class OpenedArtifact:
    tar_path: Path
    header: dict[str, Any]


def _b64(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


def _unb64(text: str) -> bytes:
    try:
        return base64.b64decode(text.encode("ascii"), validate=True)
    except Exception as exc:
        raise BackupError("header del backup non valido") from exc


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while True:
            chunk = handle.read(_CHUNK)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def _read_limited(path: Path, limit: int, what: str) -> bytes:
    try:
        info = path.lstat()
    except OSError as exc:
        raise BackupError(f"{what} non leggibile") from exc
    if not stat.S_ISREG(info.st_mode):
        raise BackupError(f"{what} non è un file regolare")
    if info.st_size > limit:
        raise BackupError(f"{what} troppo grande (limite {limit} byte)")
    try:
        data = path.read_bytes()
    except OSError as exc:
        raise BackupError(f"{what} non leggibile") from exc
    if len(data) > limit:
        raise BackupError(f"{what} troppo grande (limite {limit} byte)")
    return data


def _safe_db_name(name: str) -> str:
    if (
        not name
        or len(name) > MAX_PATH_LENGTH
        or name in (".", "..")
        or "/" in name
        or "\\" in name
        or "\x00" in name
    ):
        raise BackupError("nome del database non valido nel backup")
    return name


def _safe_rel_path(raw: str) -> PurePosixPath:
    """Valida un path relativo (config) senza assoluti, `..`, backslash o NUL."""

    if not raw or len(raw) > MAX_PATH_LENGTH or "\x00" in raw or "\\" in raw or raw.startswith("/"):
        raise BackupError("percorso non valido nel backup")
    pure = PurePosixPath(raw)
    if pure.is_absolute() or any(part in ("", ".", "..") for part in pure.parts):
        raise BackupError("percorso non valido nel backup")
    if pure.as_posix() != raw:
        raise BackupError("percorso non valido nel backup")
    return pure


def _safe_member_name(name: str, db_name: str) -> None:
    if name == "manifest.json":
        return
    if name == f"{DB_MEMBER_PREFIX}{db_name}":
        return
    if name in SECRET_MEMBER_NAMES:
        return
    if name.startswith(CONFIG_MEMBER_PREFIX):
        _safe_rel_path(name[len(CONFIG_MEMBER_PREFIX) :])
        return
    raise BackupError("membro non ammesso nel backup")


def _is_excluded_config_name(name: str) -> bool:
    lowered = name.lower()
    return any(fnmatch.fnmatch(lowered, pattern) for pattern in _CONFIG_EXCLUDED_PATTERNS)


# =========================================================================
# Snapshot SQLite online (WAL-safe) e raccolta configurazione
# =========================================================================
def snapshot_sqlite(db_path: Path, dest_path: Path, *, include_secrets: bool) -> None:
    """Copia consistente del DB con l'API di backup SQLite (WAL inclusa).

    Usa `sqlite3.Connection.backup`, che legge lo stato consistente anche con
    connessioni attive in WAL. In modalità non segreta rimuove le tabelle con
    materiale segreto e compatta il file; il risultato è 0600.
    """

    if not db_path.exists():
        raise BackupError("database del backend non trovato")
    try:
        size = db_path.stat().st_size
    except OSError as exc:
        raise BackupError("database del backend non leggibile") from exc
    # Il file principale può essere più piccolo del contenuto WAL: il limite
    # viene ricontrollato dopo lo snapshot.
    if size > MAX_DB_BYTES * 2:
        raise BackupError("database del backend troppo grande per il backup")
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    with contextlib.suppress(OSError):
        dest_path.parent.chmod(0o700)
    if dest_path.exists():
        dest_path.unlink()
    src: sqlite3.Connection | None = None
    dst: sqlite3.Connection | None = None
    try:
        src = sqlite3.connect(str(db_path), timeout=5.0)
        dst = sqlite3.connect(str(dest_path), timeout=5.0)
        src.backup(dst, pages=_CHUNK // 1024, sleep=0.01)
        dst.commit()
        if not include_secrets:
            existing = {
                row[0] for row in dst.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
            }
            for table in _SANITIZED_TABLES:
                if table in existing:
                    dst.execute(f"DELETE FROM {table}")
            dst.commit()
            dst.execute("VACUUM")
            dst.commit()
    except sqlite3.Error as exc:
        raise BackupError("snapshot del database non riuscito") from exc
    finally:
        if dst is not None:
            dst.close()
        if src is not None:
            src.close()
    for sidecar in (Path(f"{dest_path}-wal"), Path(f"{dest_path}-shm"), Path(f"{dest_path}-journal")):
        if sidecar.exists():
            with contextlib.suppress(OSError):
                sidecar.unlink()
    try:
        dest_path.chmod(0o600)
        snapshot_size = dest_path.stat().st_size
    except OSError as exc:
        raise BackupError("snapshot del database non riuscito") from exc
    if snapshot_size > MAX_DB_BYTES:
        raise BackupError(f"database troppo grande per il backup (limite {MAX_DB_BYTES} byte)")


def collect_config_files(config_dir: Path) -> list[tuple[str, Path]]:
    """Elenca i file di configurazione non segreti (rel path POSIX, path reale).

    Non segue symlink, ignora file speciali e nomi tipici di segreti; applica i
    limiti di numero/dimensione per file e totali.
    """

    if not config_dir.exists():
        return []
    if config_dir.is_symlink() or not config_dir.is_dir():
        raise BackupError("directory di configurazione non valida")
    collected: list[tuple[str, Path]] = []
    total = 0

    def _walk(directory: Path, prefix: PurePosixPath) -> None:
        nonlocal total
        try:
            entries = sorted(directory.iterdir(), key=lambda item: item.name)
        except OSError as exc:
            raise BackupError("directory di configurazione non leggibile") from exc
        for entry in entries:
            try:
                info = entry.lstat()
            except OSError as exc:
                raise BackupError("file di configurazione non leggibile") from exc
            if stat.S_ISLNK(info.st_mode):
                continue
            if stat.S_ISDIR(info.st_mode):
                _walk(entry, prefix / entry.name)
                continue
            if not stat.S_ISREG(info.st_mode):
                continue
            if _is_excluded_config_name(entry.name):
                continue
            if info.st_size > MAX_CONFIG_FILE_BYTES:
                raise BackupError("file di configurazione troppo grande per il backup")
            rel = (prefix / entry.name).as_posix()
            _safe_rel_path(rel)
            if len(collected) >= MAX_CONFIG_FILES:
                raise BackupError("troppi file di configurazione per il backup")
            total += info.st_size
            if total > MAX_CONFIG_TOTAL_BYTES:
                raise BackupError("configurazione troppo grande per il backup")
            collected.append((rel, entry))

    _walk(config_dir, PurePosixPath())
    return collected


# =========================================================================
# Scrittura artefatto
# =========================================================================
def _write_tar(
    tar_path: Path,
    *,
    manifest: dict[str, Any],
    db_path: Path,
    db_name: str,
    config_files: list[tuple[str, bytes]],
    secret_files: list[tuple[str, bytes]],
) -> None:
    manifest_bytes = json.dumps(manifest, sort_keys=True, separators=(",", ":")).encode("utf-8")

    def _add_bytes(tar: tarfile.TarFile, name: str, data: bytes) -> None:
        info = tarfile.TarInfo(name)
        info.size = len(data)
        info.mode = 0o600
        info.mtime = 0
        info.uid = 0
        info.gid = 0
        info.uname = ""
        info.gname = ""
        tar.addfile(info, io.BytesIO(data))

    def _add_file(tar: tarfile.TarFile, name: str, path: Path, size: int) -> None:
        info = tarfile.TarInfo(name)
        info.size = size
        info.mode = 0o600
        info.mtime = 0
        info.uid = 0
        info.gid = 0
        info.uname = ""
        info.gname = ""
        with path.open("rb") as handle:
            tar.addfile(info, handle)

    with tarfile.open(tar_path, mode="w", format=tarfile.PAX_FORMAT) as tar:
        _add_bytes(tar, "manifest.json", manifest_bytes)
        _add_file(tar, f"{DB_MEMBER_PREFIX}{db_name}", db_path, db_path.stat().st_size)
        for rel, data in config_files:
            _add_bytes(tar, f"{CONFIG_MEMBER_PREFIX}{rel}", data)
        for name, data in secret_files:
            _add_bytes(tar, name, data)


def write_artifact(
    artifact_path: Path,
    *,
    backup_id: str,
    include_secrets: bool,
    passphrase: str | None,
    db_snapshot: Path,
    db_name: str,
    config_files: list[tuple[str, Path]],
    secret_files: list[tuple[str, Path]],
    argon2: Argon2Params,
    app_version: str,
) -> ArtifactWriteResult:
    """Costruisce l'artefatto (cifrato se `passphrase` è presente) in modo atomico."""

    db_name = _safe_db_name(db_name)
    encrypted = passphrase is not None
    if include_secrets and not encrypted:
        raise BackupError("un backup con segreti richiede una passphrase")
    if not include_secrets and secret_files:
        raise BackupError("segreti non ammessi in un backup non cifrato")
    artifact_path.parent.mkdir(parents=True, exist_ok=True)
    with contextlib.suppress(OSError):
        artifact_path.parent.chmod(0o700)
    tar_path = artifact_path.parent / f".tar-{backup_id}.tmp"
    artifact_tmp = artifact_path.parent / f".artifact-{backup_id}.tmp"
    try:
        # Legge una sola volta i file piccoli (config/segreti) e ne calcola gli hash.
        manifest_members: list[dict[str, Any]] = []
        config_blobs: list[tuple[str, bytes]] = []
        secret_blobs: list[tuple[str, bytes]] = []
        total_config = 0
        try:
            db_info = db_snapshot.stat()
        except OSError as exc:
            raise BackupError("snapshot del database non trovato") from exc
        if not stat.S_ISREG(db_info.st_mode):
            raise BackupError("snapshot del database non valido")
        if db_info.st_size > MAX_DB_BYTES:
            raise BackupError("database troppo grande per il backup")
        manifest_members.append(
            {
                "name": f"{DB_MEMBER_PREFIX}{db_name}",
                "size": db_info.st_size,
                "sha256": _sha256_file(db_snapshot),
            }
        )
        for rel, path in config_files:
            _safe_rel_path(rel)
            data = _read_limited(path, MAX_CONFIG_FILE_BYTES, "file di configurazione")
            total_config += len(data)
            if total_config > MAX_CONFIG_TOTAL_BYTES:
                raise BackupError("configurazione troppo grande per il backup")
            config_blobs.append((rel, data))
            manifest_members.append(
                {
                    "name": f"{CONFIG_MEMBER_PREFIX}{rel}",
                    "size": len(data),
                    "sha256": hashlib.sha256(data).hexdigest(),
                }
            )
        if len(config_blobs) > MAX_CONFIG_FILES:
            raise BackupError("troppi file di configurazione per il backup")
        for name, path in secret_files:
            if name not in SECRET_MEMBER_NAMES:
                raise BackupError("file segreto non ammesso nel backup")
            data = _read_limited(path, MAX_SECRET_FILE_BYTES, "file segreto")
            secret_blobs.append((name, data))
            manifest_members.append(
                {"name": name, "size": len(data), "sha256": hashlib.sha256(data).hexdigest()}
            )
        manifest: dict[str, Any] = {
            "format": FORMAT_VERSION,
            "id": backup_id,
            "include_secrets": include_secrets,
            "encrypted": encrypted,
            "app_version": app_version,
            "db_name": db_name,
            "members": manifest_members,
        }
        _write_tar(
            tar_path,
            manifest=manifest,
            db_path=db_snapshot,
            db_name=db_name,
            config_files=config_blobs,
            secret_files=secret_blobs,
        )
        with contextlib.suppress(OSError):
            tar_path.chmod(0o600)

        nonce = random_bytes(_NONCE_BYTES) if encrypted else None
        salt = random_bytes(_SALT_BYTES) if encrypted else None
        key: bytes | None = None
        header: dict[str, Any] = {
            "format": FORMAT_VERSION,
            "id": backup_id,
            "encrypted": encrypted,
            "include_secrets": include_secrets,
            "algorithm": "aes-256-gcm" if encrypted else None,
            "kdf": None,
            "nonce": None,
            "tag": _TAG_PLACEHOLDER if encrypted else None,
            "payload_sha256": _HEADER_HASH_PLACEHOLDER,
            "payload_format": "tar",
        }
        if encrypted:
            assert salt is not None and nonce is not None and passphrase is not None
            header["kdf"] = {
                "algo": "argon2id",
                "salt": _b64(salt),
                "time_cost": argon2.time_cost,
                "memory_cost_kib": argon2.memory_cost_kib,
                "parallelism": argon2.parallelism,
            }
            header["nonce"] = _b64(nonce)
            key = derive_kek_argon2id(
                passphrase,
                salt,
                time_cost=argon2.time_cost,
                memory_cost_kib=argon2.memory_cost_kib,
                parallelism=argon2.parallelism,
            )
        header_bytes = json.dumps(header, sort_keys=True, separators=(",", ":")).encode("utf-8")
        if len(header_bytes) > _MAX_HEADER_BYTES:
            raise BackupError("header del backup troppo grande")

        payload_hash = hashlib.sha256()
        wrote = len(MAGIC) + 4 + len(header_bytes)
        tag: bytes | None = None
        with artifact_tmp.open("wb") as out:
            out.write(MAGIC)
            out.write(struct.pack(">I", len(header_bytes)))
            out.write(header_bytes)
            with tar_path.open("rb") as source:
                if encrypted:
                    assert key is not None and nonce is not None
                    encryptor = Cipher(algorithms.AES(key), modes.GCM(nonce)).encryptor()
                    encryptor.authenticate_additional_data(AAD_PREFIX + backup_id.encode("utf-8"))
                    while True:
                        chunk = source.read(_CHUNK)
                        if not chunk:
                            break
                        cipher_chunk = encryptor.update(chunk)
                        if cipher_chunk:
                            out.write(cipher_chunk)
                            payload_hash.update(cipher_chunk)
                            wrote += len(cipher_chunk)
                        if wrote > MAX_ARTIFACT_BYTES:
                            raise BackupError("backup troppo grande (limite superato)")
                    final_chunk = encryptor.finalize()
                    if final_chunk:
                        out.write(final_chunk)
                        payload_hash.update(final_chunk)
                        wrote += len(final_chunk)
                    tag = encryptor.tag
                else:
                    while True:
                        chunk = source.read(_CHUNK)
                        if not chunk:
                            break
                        out.write(chunk)
                        payload_hash.update(chunk)
                        wrote += len(chunk)
                        if wrote > MAX_ARTIFACT_BYTES:
                            raise BackupError("backup troppo grande (limite superato)")
            out.flush()
            os.fsync(out.fileno())
        if wrote > MAX_ARTIFACT_BYTES:
            raise BackupError("backup troppo grande (limite superato)")

        # Riscrive l'header (stessa lunghezza: hash e tag hanno dimensione fissa).
        header["payload_sha256"] = payload_hash.hexdigest()
        if encrypted:
            assert tag is not None
            header["tag"] = _b64(tag)
        final_header = json.dumps(header, sort_keys=True, separators=(",", ":")).encode("utf-8")
        if len(final_header) != len(header_bytes):
            raise BackupError("header del backup non aggiornabile")
        with artifact_tmp.open("r+b") as artifact:
            artifact.seek(len(MAGIC) + 4)
            artifact.write(final_header)
            artifact.flush()
            os.fsync(artifact.fileno())
        with contextlib.suppress(OSError):
            artifact_tmp.chmod(0o600)
        os.replace(artifact_tmp, artifact_path)
        with contextlib.suppress(OSError):
            artifact_path.chmod(0o600)
        artifact_sha = _sha256_file(artifact_path)
        size_bytes = artifact_path.stat().st_size
        return ArtifactWriteResult(sha256=artifact_sha, size_bytes=size_bytes, manifest=manifest)
    except OSError as exc:
        raise BackupError("scrittura dell'artefatto di backup non riuscita") from exc
    finally:
        for leftover in (tar_path, artifact_tmp):
            if leftover.exists():
                with contextlib.suppress(OSError):
                    leftover.unlink()


# =========================================================================
# Lettura/verifica artefatto
# =========================================================================
def _read_header(handle: io.BufferedReader) -> dict[str, Any]:
    magic = handle.read(len(MAGIC))
    if magic != MAGIC:
        raise BackupError("file di backup non riconosciuto")
    raw_len = handle.read(4)
    if len(raw_len) != 4:
        raise BackupError("header del backup troncato")
    length = struct.unpack(">I", raw_len)[0]
    if length <= 0 or length > _MAX_HEADER_BYTES:
        raise BackupError("header del backup non valido")
    raw = handle.read(length)
    if len(raw) != length:
        raise BackupError("header del backup troncato")
    try:
        header = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise BackupError("header del backup non valido") from exc
    if not isinstance(header, dict) or header.get("format") != FORMAT_VERSION:
        raise BackupError("versione del backup non supportata")
    if not isinstance(header.get("id"), str) or not header["id"]:
        raise BackupError("header del backup non valido")
    if not isinstance(header.get("encrypted"), bool) or not isinstance(header.get("include_secrets"), bool):
        raise BackupError("header del backup non valido")
    if header["include_secrets"] and not header["encrypted"]:
        raise BackupError("backup con segreti non cifrato: rifiutato")
    return header


def _derive_from_header(header: dict[str, Any], passphrase: str) -> tuple[bytes, bytes, bytes]:
    kdf = header.get("kdf")
    nonce_raw = header.get("nonce")
    tag_raw = header.get("tag")
    if not isinstance(kdf, dict) or not isinstance(nonce_raw, str) or not isinstance(tag_raw, str):
        raise BackupError("parametri di cifratura del backup mancanti")
    if kdf.get("algo") != "argon2id":
        raise BackupError("algoritmo KDF del backup non supportato")
    try:
        salt = _unb64(str(kdf["salt"]))
        nonce = _unb64(nonce_raw)
        tag = _unb64(tag_raw)
        time_cost = int(kdf["time_cost"])
        memory_cost = int(kdf["memory_cost_kib"])
        parallelism = int(kdf["parallelism"])
    except (KeyError, TypeError, ValueError) as exc:
        raise BackupError("parametri di cifratura del backup non validi") from exc
    if (
        len(salt) != _SALT_BYTES
        or len(nonce) != _NONCE_BYTES
        or len(tag) != _TAG_BYTES
        or not (1 <= time_cost <= 20)
        or not (8192 <= memory_cost <= 1_048_576)
        or not (1 <= parallelism <= 16)
    ):
        raise BackupError("parametri di cifratura del backup non validi")
    key = derive_kek_argon2id(
        passphrase,
        salt,
        time_cost=time_cost,
        memory_cost_kib=memory_cost,
        parallelism=parallelism,
    )
    return key, nonce, tag


@contextlib.contextmanager
def open_artifact(
    artifact_path: Path,
    *,
    passphrase: str | None,
    verify_integrity: bool,
    expected_sha256: str | None,
    backup_id: str | None,
    work_dir: Path,
    max_bytes: int = MAX_ARTIFACT_BYTES,
) -> Iterator[OpenedArtifact]:
    """Valida header/checksum e (se cifrato) decifra il payload in un tar temporaneo."""

    try:
        info = artifact_path.lstat()
    except OSError as exc:
        raise BackupError("artefatto di backup non trovato") from exc
    if not stat.S_ISREG(info.st_mode):
        raise BackupError("artefatto di backup non valido")
    if info.st_size > max_bytes:
        raise BackupError("artefatto di backup troppo grande")
    if info.st_size < len(MAGIC) + 4:
        raise BackupError("artefatto di backup troncato")
    work_dir.mkdir(parents=True, exist_ok=True)
    with contextlib.suppress(OSError):
        work_dir.chmod(0o700)
    temp_dir = Path(tempfile.mkdtemp(prefix=".open-", dir=str(work_dir)))
    tar_path = temp_dir / "payload.tar"
    try:
        with artifact_path.open("rb") as handle, tar_path.open("wb") as tar_out:
            file_hash = hashlib.sha256()
            header = _read_header(handle)
            # Rilegge l'header per l'hash dell'intero file (dimensione nota).
            handle.seek(0)
            prefix = handle.read(len(MAGIC) + 4)
            header_len = struct.unpack(">I", prefix[len(MAGIC) :])[0]
            header_raw = handle.read(header_len)
            file_hash.update(prefix)
            file_hash.update(header_raw)
            if backup_id is not None and header["id"] != backup_id:
                raise BackupError("l'artefatto non corrisponde al backup richiesto")
            encrypted = bool(header["encrypted"])
            if header["include_secrets"] and not encrypted:
                raise BackupError("backup con segreti non cifrato: rifiutato")
            payload_hash = hashlib.sha256()
            if encrypted:
                if not passphrase:
                    raise BackupError(
                        "passphrase richiesta per un backup cifrato",
                        code="restore_failed",
                    )
                key, nonce, tag = _derive_from_header(header, passphrase)
                decryptor = Cipher(algorithms.AES(key), modes.GCM(nonce, tag=tag)).decryptor()
                decryptor.authenticate_additional_data(AAD_PREFIX + header["id"].encode("utf-8"))
                try:
                    while True:
                        chunk = handle.read(_CHUNK)
                        if not chunk:
                            break
                        file_hash.update(chunk)
                        payload_hash.update(chunk)
                        plain = decryptor.update(chunk)
                        if plain:
                            tar_out.write(plain)
                    final = decryptor.finalize()
                    if final:
                        tar_out.write(final)
                except InvalidTag as exc:
                    raise BackupError(
                        "passphrase errata o payload del backup corrotto",
                        code="restore_failed",
                    ) from exc
            else:
                while True:
                    chunk = handle.read(_CHUNK)
                    if not chunk:
                        break
                    file_hash.update(chunk)
                    payload_hash.update(chunk)
                    tar_out.write(chunk)
            if verify_integrity:
                if expected_sha256 is not None and file_hash.hexdigest() != expected_sha256:
                    raise BackupError(
                        "checksum dell'artefatto di backup non corrispondente",
                        code="restore_failed",
                    )
                if payload_hash.hexdigest() != header.get("payload_sha256"):
                    raise BackupError(
                        "checksum del contenuto del backup non corrispondente",
                        code="restore_failed",
                    )
        with contextlib.suppress(OSError):
            tar_path.chmod(0o600)
        yield OpenedArtifact(tar_path=tar_path, header=header)
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)


def _parse_manifest(tar_path: Path, header: dict[str, Any]) -> dict[str, Any]:
    try:
        with tarfile.open(tar_path, mode="r:") as tar:
            tar_members = tar.getmembers()
            by_name: dict[str, tarfile.TarInfo] = {}
            for member in tar_members:
                if member.name in by_name:
                    raise BackupError("membri duplicati nel backup")
                by_name[member.name] = member
            manifest_member = by_name.get("manifest.json")
            if manifest_member is None or not manifest_member.isfile():
                raise BackupError("manifest del backup mancante")
            if manifest_member.size > _MAX_MANIFEST_BYTES:
                raise BackupError("manifest del backup troppo grande")
            extracted = tar.extractfile(manifest_member)
            if extracted is None:
                raise BackupError("manifest del backup illeggibile")
            with extracted:
                raw = extracted.read(_MAX_MANIFEST_BYTES + 1)
    except (tarfile.TarError, OSError) as exc:
        raise BackupError("artefatto del backup non leggibile") from exc
    if len(raw) > _MAX_MANIFEST_BYTES:
        raise BackupError("manifest del backup troppo grande")
    try:
        manifest = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise BackupError("manifest del backup non valido") from exc
    if not isinstance(manifest, dict) or manifest.get("format") != FORMAT_VERSION:
        raise BackupError("manifest del backup non valido")
    if manifest.get("id") != header["id"]:
        raise BackupError("identità del backup incoerente")
    if manifest.get("include_secrets") != header["include_secrets"]:
        raise BackupError("flag segreti incoerente nel backup")
    if manifest.get("encrypted") != header["encrypted"]:
        raise BackupError("flag cifratura incoerente nel backup")
    db_name = manifest.get("db_name")
    if not isinstance(db_name, str):
        raise BackupError("manifest del backup non valido")
    _safe_db_name(db_name)
    raw_members = manifest.get("members")
    if not isinstance(raw_members, list):
        raise BackupError("manifest del backup non valido")
    members: list[dict[str, Any]] = []
    seen: set[str] = set()
    for item in raw_members:
        if not isinstance(item, dict):
            raise BackupError("manifest del backup non valido")
        name = item.get("name")
        size = item.get("size")
        sha256 = item.get("sha256")
        if not isinstance(name, str) or not isinstance(size, int) or not isinstance(sha256, str):
            raise BackupError("manifest del backup non valido")
        if isinstance(size, bool) or size < 0 or len(sha256) != 64:
            raise BackupError("manifest del backup non valido")
        try:
            int(sha256, 16)
        except ValueError as exc:
            raise BackupError("manifest del backup non valido") from exc
        _safe_member_name(name, db_name)
        if name == "manifest.json" or name in seen:
            raise BackupError("manifest del backup non valido")
        if name in SECRET_MEMBER_NAMES and not manifest["include_secrets"]:
            raise BackupError("segreti non ammessi in un backup non cifrato")
        seen.add(name)
        members.append({"name": name, "size": size, "sha256": sha256.lower()})
    if f"{DB_MEMBER_PREFIX}{db_name}" not in seen:
        raise BackupError("database mancante nel backup")
    manifest["members"] = members
    return manifest


def validate_artifact(opened: OpenedArtifact, *, verify_integrity: bool) -> dict[str, Any]:
    """Valida struttura tar, manifest e (se richiesto) checksum di ogni membro."""

    manifest = _parse_manifest(opened.tar_path, opened.header)
    db_name = str(manifest["db_name"])
    expected = {item["name"]: item for item in manifest["members"]}
    try:
        with tarfile.open(opened.tar_path, mode="r:") as tar:
            members = tar.getmembers()
            names = {member.name for member in members}
            if names != {"manifest.json"} | set(expected):
                raise BackupError("contenuto del backup incoerente con il manifest")
            total = 0
            for member in members:
                if member.name == "manifest.json":
                    continue
                if not member.isfile() or member.issym() or member.islnk():
                    raise BackupError("tipo di membro non ammesso nel backup")
                _safe_member_name(member.name, db_name)
                entry = expected[member.name]
                if member.size != entry["size"]:
                    raise BackupError("dimensione di un file del backup non corrispondente")
                total += member.size
                if total > MAX_ARTIFACT_BYTES:
                    raise BackupError("contenuto del backup troppo grande")
                if not verify_integrity:
                    continue
                extracted = tar.extractfile(member)
                if extracted is None:
                    raise BackupError("contenuto del backup non leggibile")
                digest = hashlib.sha256()
                size = 0
                with extracted:
                    while True:
                        chunk = extracted.read(_CHUNK)
                        if not chunk:
                            break
                        size += len(chunk)
                        digest.update(chunk)
                if size != entry["size"] or digest.hexdigest() != entry["sha256"]:
                    raise BackupError(
                        "checksum di un file del backup non corrispondente",
                        code="restore_failed",
                    )
    except (tarfile.TarError, OSError) as exc:
        raise BackupError("artefatto del backup non leggibile") from exc
    return manifest


def precheck_artifact(
    artifact_path: Path,
    *,
    backup_id: str | None,
    passphrase: str | None,
    verify_integrity: bool,
    expected_sha256: str | None,
    work_dir: Path,
) -> dict[str, Any]:
    """Verifica sincrona prima di accodare un ripristino; ritorna il manifest."""

    with open_artifact(
        artifact_path,
        passphrase=passphrase,
        verify_integrity=verify_integrity,
        expected_sha256=expected_sha256,
        backup_id=backup_id,
        work_dir=work_dir,
    ) as opened:
        return validate_artifact(opened, verify_integrity=verify_integrity)


# =========================================================================
# Estrazione e ripristino
# =========================================================================
def _member_dest(name: str, db_name: str, staging: Path) -> Path:
    if name == f"{DB_MEMBER_PREFIX}{db_name}":
        return staging / db_name
    if name in SECRET_MEMBER_NAMES:
        return staging / name
    if name.startswith(CONFIG_MEMBER_PREFIX):
        rel = _safe_rel_path(name[len(CONFIG_MEMBER_PREFIX) :])
        return staging.joinpath("config", *rel.parts)
    raise BackupError("membro non ammesso nel backup")


def _check_sqlite(path: Path) -> None:
    if not path.exists() or not path.is_file():
        raise BackupError("database mancante nel backup")
    try:
        # `as_uri()` codifica spazi/`?`/`#` nel percorso: senza encoding SQLite
        # interpreterebbe quei caratteri come query della URI e aprirebbe un
        # file diverso (o nessun file) quando il target contiene tali caratteri.
        connection = sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True)
        try:
            rows = [tuple(row) for row in connection.execute("PRAGMA integrity_check").fetchall()]
            tables = {
                str(row[0])
                for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
            }
        finally:
            connection.close()
    except sqlite3.Error as exc:
        raise BackupError("database del backup non leggibile", code="restore_failed") from exc
    if rows != [("ok",)]:
        raise BackupError("database del backup corrotto", code="restore_failed")
    if not {"alembic_version", "workspaces"} <= tables:
        raise BackupError("database del backup non valido", code="restore_failed")


def _extract_to_staging(
    tar_path: Path, manifest: dict[str, Any], staging: Path, *, verify_integrity: bool
) -> list[str]:
    db_name = str(manifest["db_name"])
    expected = {item["name"]: item for item in manifest["members"]}
    written: list[str] = []
    try:
        with tarfile.open(tar_path, mode="r:") as tar:
            for member in tar.getmembers():
                if member.name == "manifest.json":
                    continue
                if not member.isfile() or member.issym() or member.islnk():
                    raise BackupError("tipo di membro non ammesso nel backup")
                _safe_member_name(member.name, db_name)
                entry = expected.get(member.name)
                if entry is None:
                    raise BackupError("contenuto del backup incoerente con il manifest")
                dest = _member_dest(member.name, db_name, staging)
                dest.parent.mkdir(parents=True, exist_ok=True)
                with contextlib.suppress(OSError):
                    dest.parent.chmod(0o700)
                digest = hashlib.sha256()
                size = 0
                source = tar.extractfile(member)
                if source is None:
                    raise BackupError("contenuto del backup non leggibile")
                with source, dest.open("xb") as out:
                    while True:
                        chunk = source.read(_CHUNK)
                        if not chunk:
                            break
                        size += len(chunk)
                        if size > entry["size"]:
                            raise BackupError("dimensione di un file del backup non corrispondente")
                        digest.update(chunk)
                        out.write(chunk)
                with contextlib.suppress(OSError):
                    dest.chmod(0o600)
                if size != entry["size"]:
                    raise BackupError("dimensione di un file del backup non corrispondente")
                if verify_integrity and digest.hexdigest() != entry["sha256"]:
                    raise BackupError(
                        "checksum di un file del backup non corrispondente",
                        code="restore_failed",
                    )
                written.append(member.name)
    except (tarfile.TarError, OSError) as exc:
        raise BackupError("estrazione del backup non riuscita", code="restore_failed") from exc
    if set(written) != set(expected):
        raise BackupError("contenuto del backup incoerente con il manifest")
    return written


def _ensure_dir(path: Path, mode: int = 0o700) -> None:
    path.mkdir(parents=True, exist_ok=True)
    with contextlib.suppress(OSError):
        path.chmod(mode)


def _staging_dest(staging: Path, rel: Path) -> Path | None:
    """Ritorna `staging/rel` se nessun antenato in staging è symlink/file; None altrimenti."""

    current = staging
    for part in rel.parts[:-1]:
        current = current / part
        if current.is_symlink() or (current.exists() and not current.is_dir()):
            return None
    return staging / rel


def _merge_existing_into(staging: Path, target: Path, db_name: str) -> None:
    """Copia il contenuto extra del target esistente in staging, senza seguire symlink.

    I file già presenti in staging (quelli del backup) vincono; i file extra del
    target vengono preservati con hardlink (fallback: copia). I sidecar
    WAL/SHM/journal del vecchio DB non vengono mai propagati al nuovo DB.
    """

    stale_sidecars = {
        f"{db_name}-wal",
        f"{db_name}-shm",
        f"{db_name}-journal",
    }

    def _merge(source_dir: Path, rel_dir: Path) -> None:
        try:
            entries = sorted(source_dir.iterdir(), key=lambda item: item.name)
        except OSError as exc:
            raise BackupError("target del ripristino non leggibile", code="restore_failed") from exc
        for entry in entries:
            rel = rel_dir / entry.name
            if rel.parts == (entry.name,) and entry.name in stale_sidecars:
                continue
            try:
                info = entry.lstat()
            except OSError as exc:
                raise BackupError("target del ripristino non leggibile", code="restore_failed") from exc
            dest = _staging_dest(staging, rel)
            if dest is None:
                # Un antenato in staging è un file/symlink del backup: vince il backup.
                continue
            if stat.S_ISLNK(info.st_mode):
                if not dest.exists() and not dest.is_symlink():
                    try:
                        os.symlink(os.readlink(entry), dest)
                    except OSError as exc:
                        raise BackupError(
                            "copia del contenuto del target non riuscita", code="restore_failed"
                        ) from exc
                continue
            if stat.S_ISDIR(info.st_mode):
                if dest.is_symlink() or (dest.exists() and not dest.is_dir()):
                    # Il backup ha un file in questo percorso: vince il backup.
                    continue
                _ensure_dir(dest)
                _merge(entry, rel)
                continue
            if stat.S_ISREG(info.st_mode):
                if dest.exists() or dest.is_symlink():
                    # Percorso già ripristinato dal backup: vince il backup.
                    continue
                _ensure_dir(dest.parent)
                try:
                    os.link(entry, dest, follow_symlinks=False)
                except OSError:
                    try:
                        shutil.copyfile(entry, dest)
                    except OSError as exc:
                        raise BackupError(
                            "copia del contenuto del target non riuscita", code="restore_failed"
                        ) from exc
                    with contextlib.suppress(OSError):
                        dest.chmod(0o600)
                continue
            # File speciali del target (socket, fifo, device): non propagati.

    _merge(target, Path())


def _apply_staged(staging: Path, target: Path, db_name: str, *, overwrite: bool) -> None:
    """Applica staging a target in modo atomico per quanto possibile.

    - target nuovo o directory vuota: una sola `os.replace(staging, target)`
      (POSIX sostituisce atomicamente una directory vuota); in caso di errore il
      target resta vuoto/assente e lo staging viene rimosso dal chiamante;
    - target esistente non vuoto con `overwrite=True`: staging viene completato
      con i file extra del target (senza seguire symlink, i file del backup
      vincono) e poi si scambia la directory: `target -> .previous`,
      `staging -> target`, con rollback se il secondo rename fallisce. In caso
      di errore il target originale resta intatto e non rimangono directory
      temporanee.
    """

    if target.is_symlink() or (target.exists() and not target.is_dir()):
        raise BackupError("target del ripristino non valido", code="restore_failed")
    non_empty = False
    if target.exists():
        try:
            contents = list(target.iterdir())
        except OSError as exc:
            raise BackupError("target del ripristino non accessibile", code="restore_failed") from exc
        non_empty = bool(contents)
        if non_empty and not overwrite:
            raise BackupError("target del ripristino non vuoto", code="restore_failed")
    if non_empty:
        _merge_existing_into(staging, target, db_name)
        previous = Path(tempfile.mkdtemp(prefix=".myagentd-previous-", dir=str(target.parent)))
        with contextlib.suppress(OSError):
            previous.rmdir()
        try:
            os.replace(target, previous)
        except OSError as exc:
            with contextlib.suppress(OSError):
                previous.rmdir()
            raise BackupError(
                "ripristino nella directory target non riuscito", code="restore_failed"
            ) from exc
        try:
            os.replace(staging, target)
        except OSError as exc:
            with contextlib.suppress(OSError):
                os.replace(previous, target)
            raise BackupError(
                "ripristino nella directory target non riuscito", code="restore_failed"
            ) from exc
        shutil.rmtree(previous, ignore_errors=True)
        with contextlib.suppress(OSError):
            target.chmod(0o700)
        return
    # Target assente o vuoto: sostituzione atomica (rename di directory).
    parent = target.parent
    if not parent.exists():
        _ensure_dir(parent)
    try:
        os.replace(staging, target)
    except OSError as exc:
        raise BackupError("ripristino nella directory target non riuscito", code="restore_failed") from exc
    with contextlib.suppress(OSError):
        target.chmod(0o700)


def restore_from_artifact(
    artifact_path: Path,
    *,
    target: Path,
    backup_id: str | None,
    passphrase: str | None,
    verify_integrity: bool,
    expected_sha256: str | None,
    overwrite: bool = False,
) -> dict[str, Any]:
    """Ripristina un artefatto in `target` (directory pulita o, con overwrite, esistente).

    Ritorna un sommario senza segreti: `db_name`, `files`, `config_files`,
    `secrets_included`, `integrity_verified`.
    """

    target = Path(target)
    if target.is_symlink() or (target.exists() and not target.is_dir()):
        raise BackupError("target del ripristino non valido", code="restore_failed")
    _ensure_dir(target.parent)
    staging_dir: Path | None = None
    try:
        with open_artifact(
            artifact_path,
            passphrase=passphrase,
            verify_integrity=verify_integrity,
            expected_sha256=expected_sha256,
            backup_id=backup_id,
            work_dir=target.parent,
        ) as opened:
            manifest = validate_artifact(opened, verify_integrity=verify_integrity)
            staging_dir = Path(tempfile.mkdtemp(prefix=".myagentd-restore-", dir=str(target.parent)))
            with contextlib.suppress(OSError):
                staging_dir.chmod(0o700)
            written = _extract_to_staging(
                opened.tar_path, manifest, staging_dir, verify_integrity=verify_integrity
            )
            db_name = str(manifest["db_name"])
            _check_sqlite(staging_dir / db_name)
            _apply_staged(staging_dir, target, db_name, overwrite=overwrite)
            staging_dir = None
            return {
                "backup_id": str(manifest["id"]),
                "db_name": db_name,
                "files": len(written),
                "config_files": sum(1 for name in written if name.startswith(CONFIG_MEMBER_PREFIX)),
                "secrets_included": bool(manifest["include_secrets"]),
                "integrity_verified": bool(verify_integrity),
            }
    except OSError as exc:
        raise BackupError("ripristino non riuscito", code="restore_failed") from exc
    finally:
        if staging_dir is not None and staging_dir.exists():
            shutil.rmtree(staging_dir, ignore_errors=True)


__all__ = [
    "ARTIFACT_SUFFIX",
    "MAGIC",
    "MAX_ARTIFACT_BYTES",
    "MAX_CONFIG_FILES",
    "MAX_CONFIG_FILE_BYTES",
    "MAX_CONFIG_TOTAL_BYTES",
    "MAX_DB_BYTES",
    "MAX_SECRET_FILE_BYTES",
    "ArtifactWriteResult",
    "BackupError",
    "OpenedArtifact",
    "collect_config_files",
    "open_artifact",
    "precheck_artifact",
    "restore_from_artifact",
    "snapshot_sqlite",
    "validate_artifact",
    "write_artifact",
]
