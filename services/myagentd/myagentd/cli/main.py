"""Entry point CLI: `myagentd serve`, `doctor`, `version`, `backup`, `restore`.

La passphrase del vault può arrivare da `MYAGENTD_VAULT_PASSPHRASE` o da
`--passphrase-file` (file con permessi non leggibili da altri: si avvisa se i
permessi sono troppo aperti). Non viene mai accettata come argomento della
riga di comando, dove sarebbe visibile in `ps`.

`backup`/`restore` (B-11) funzionano anche senza daemon: la passphrase del
backup cifrato arriva da `--passphrase-file` o da `MYAGENTD_BACKUP_PASSPHRASE`
(mai in argv) e non viene mai stampata.
"""

from __future__ import annotations

import argparse
import json
import os
import stat
import sys
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from myagentd.cli import lifecycle
from myagentd.core.daemon_lock import DaemonLockError
from myagentd.core.paths import AppPaths
from myagentd.core.settings import build_settings
from myagentd.core.version import API_VERSION, DAEMON_NAME, VERSION
from myagentd.db.migrate import current_revision, head_revision

EXIT_OK = 0
EXIT_ERROR = 1
EXIT_USAGE = 2
EXIT_LOCKED = 3
BACKUP_PASSPHRASE_ENV = "MYAGENTD_BACKUP_PASSPHRASE"


def read_passphrase_file(path: Path) -> str:
    try:
        mode = stat.S_IMODE(path.stat().st_mode)
    except OSError as exc:
        raise ValueError(f"impossibile leggere il file passphrase: {exc}") from exc
    if mode & 0o077:
        print(
            f"attenzione: il file passphrase {path} è leggibile da altri (permessi {oct(mode)}); "
            "si consiglia 0600",
            file=sys.stderr,
        )
    try:
        content = path.read_text(encoding="utf-8").strip()
    except OSError as exc:
        raise ValueError(f"impossibile leggere il file passphrase: {exc}") from exc
    if not content:
        raise ValueError("il file passphrase è vuoto")
    return content


def _serve_overrides(args: argparse.Namespace) -> dict[str, Any]:
    mapping = {
        "operator_host": args.operator_host,
        "operator_port": args.operator_port,
        "admin_host": args.admin_host,
        "admin_port": args.admin_port,
        "data_dir": args.data_dir,
        "config_dir": args.config_dir,
        "runtime_dir": args.runtime_dir,
        "log_dir": args.log_dir,
        "db_path": args.db_path,
        "log_level": args.log_level,
        "vault_mode": args.vault_mode,
        "log_json": False if args.log_text else None,
        "admin_enabled": False if args.no_admin else None,
    }
    overrides = {key: value for key, value in mapping.items() if value is not None}
    if args.passphrase_file is not None:
        overrides["vault_passphrase"] = read_passphrase_file(Path(args.passphrase_file))
    return overrides


def cmd_serve(args: argparse.Namespace) -> int:
    try:
        overrides = _serve_overrides(args)
    except ValueError as exc:
        print(f"errore: {exc}", file=sys.stderr)
        return EXIT_USAGE
    try:
        settings = build_settings(**overrides)
    except ValidationError as exc:
        print(f"errore di configurazione: {_format_validation_error(exc)}", file=sys.stderr)
        return EXIT_USAGE

    from myagentd.api.serve import serve
    from myagentd.core.redaction import Redactor
    from myagentd.secrets.errors import VaultAuthError, VaultCorruptError, VaultError

    _ = Redactor  # import tenuto esplicito per chiarezza del flusso
    try:
        return serve(settings)
    except DaemonLockError as exc:
        print(
            f"errore: un'altra istanza di myagentd è già in esecuzione sulla stessa data directory ({exc}).",
            file=sys.stderr,
        )
        return EXIT_LOCKED
    except VaultAuthError:
        print("errore: passphrase del vault errata.", file=sys.stderr)
        return EXIT_ERROR
    except VaultCorruptError as exc:
        print(f"errore: metadati del vault non validi ({exc}).", file=sys.stderr)
        return EXIT_ERROR
    except VaultError as exc:
        print(f"errore del vault: {exc}", file=sys.stderr)
        return EXIT_ERROR


def _vault_summary(paths: AppPaths) -> dict[str, Any]:
    """Legge solo i metadati del vault (nessuna chiave, nessun segreto)."""

    if not paths.vault_file.exists():
        return {"initialized": False}
    try:
        data = json.loads(paths.vault_file.read_text(encoding="utf-8"))
        return {
            "initialized": True,
            "provider": data.get("provider"),
            "active_kek_id": data.get("active_kek_id"),
            "keys": len(data.get("keys", {})),
        }
    except (OSError, json.JSONDecodeError):
        return {"initialized": True, "error": "metadati non leggibili"}


def cmd_doctor(args: argparse.Namespace) -> int:
    overrides = {key: value for key, value in {"data_dir": args.data_dir}.items() if value is not None}
    try:
        settings = build_settings(**overrides)
    except ValidationError as exc:
        print(f"errore di configurazione: {_format_validation_error(exc)}", file=sys.stderr)
        return EXIT_USAGE
    paths = settings.resolve_paths()
    problems: list[str] = []

    db_info: dict[str, Any] = {"path": str(paths.db_path), "exists": paths.db_path.exists()}
    if paths.db_path.exists():
        db_info["size_bytes"] = paths.db_path.stat().st_size
        db_info["mode"] = oct(stat.S_IMODE(paths.db_path.stat().st_mode))
        try:
            db_info["revision"] = current_revision(paths.db_path)
            db_info["head"] = head_revision()
            if db_info["revision"] != db_info["head"]:
                problems.append("schema DB non alla revisione head")
        except Exception as exc:
            db_info["error"] = str(exc)
            problems.append("DB non leggibile")
    else:
        problems.append("DB non inizializzato: avvia `myagentd serve` o esegui le migrazioni")

    report: dict[str, Any] = {
        "daemon": DAEMON_NAME,
        "version": VERSION,
        "api_version": API_VERSION,
        "paths": {
            "data_dir": str(paths.data_dir),
            "config_dir": str(paths.config_dir),
            "runtime_dir": str(paths.runtime_dir),
            "log_dir": str(paths.log_dir),
        },
        "listeners": {
            "operator": f"{settings.operator_host}:{settings.operator_port}",
            "admin": f"{settings.admin_host}:{settings.admin_port}" if settings.admin_enabled else "disabled",
        },
        "vault": _vault_summary(paths),
        "database": db_info,
        "problems": problems,
        "ok": not problems,
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return EXIT_OK if not problems else EXIT_ERROR


def cmd_version(args: argparse.Namespace) -> int:
    _ = args
    print(f"{DAEMON_NAME} {VERSION} (API {API_VERSION})")
    return EXIT_OK


def cmd_admin_token(args: argparse.Namespace) -> int:
    """Em spa token monouso di step-up admin nel runtime dir (0600, TTL breve)."""

    overrides = {
        key: value
        for key, value in {"runtime_dir": args.runtime_dir, "data_dir": args.data_dir}.items()
        if value is not None
    }
    try:
        settings = build_settings(**overrides)
    except ValidationError as exc:
        print(f"errore di configurazione: {_format_validation_error(exc)}", file=sys.stderr)
        return EXIT_USAGE
    from myagentd.auth.service import AuthService

    paths = settings.resolve_paths()
    service = AuthService(settings=settings, paths=paths)
    token, expires_at = service.issue_admin_reauth_token()
    print(token)
    print(
        f"token monouso di step-up admin (myagentd admin-token) valido fino a {expires_at.isoformat()} "
        f"(file {service.admin_reauth_file}, 0600; non loggare il token)",
        file=sys.stderr,
    )
    return EXIT_OK


def cmd_bootstrap_token(args: argparse.Namespace) -> int:
    """Stampa il segreto di bootstrap monouso (solo per l'admin locale)."""

    overrides = {
        key: value
        for key, value in {"runtime_dir": args.runtime_dir, "data_dir": args.data_dir}.items()
        if value is not None
    }
    try:
        settings = build_settings(**overrides)
    except ValidationError as exc:
        print(f"errore di configurazione: {_format_validation_error(exc)}", file=sys.stderr)
        return EXIT_USAGE
    from myagentd.auth.service import AuthService

    paths = settings.resolve_paths()
    service = AuthService(settings=settings, paths=paths)
    current = service.bootstrap_token()
    if current is None:
        print(
            "nessun segreto di bootstrap attivo: il servizio non è stato ancora avviato, "
            "il segreto è scaduto o esistono già dispositivi registrati",
            file=sys.stderr,
        )
        return EXIT_ERROR
    secret, expires_at = current
    print(secret)
    print(f"scade il {expires_at.isoformat()}", file=sys.stderr)
    return EXIT_OK


def _path_overrides(args: argparse.Namespace) -> dict[str, Any]:
    mapping = {
        "data_dir": getattr(args, "data_dir", None),
        "config_dir": getattr(args, "config_dir", None),
        "runtime_dir": getattr(args, "runtime_dir", None),
        "log_dir": getattr(args, "log_dir", None),
        "db_path": getattr(args, "db_path", None),
    }
    return {key: value for key, value in mapping.items() if value is not None}


def _backup_passphrase(args: argparse.Namespace, *, required: bool) -> str | None:
    """Legge la passphrase write-only del backup (file 0600 oppure env)."""

    path = getattr(args, "passphrase_file", None)
    value: str | None
    if path is not None:
        value = read_passphrase_file(Path(path))
    else:
        raw = os.environ.get(BACKUP_PASSPHRASE_ENV)
        value = raw.strip() if raw and raw.strip() else None
    if required and not value:
        raise ValueError(
            "passphrase obbligatoria con --include-secrets: usa --passphrase-file "
            f"oppure la variabile {BACKUP_PASSPHRASE_ENV}"
        )
    return value


def cmd_backup(args: argparse.Namespace) -> int:
    """Crea un backup consistente (DB + config non segrete, cifrato se include segreti)."""

    try:
        settings = build_settings(**_path_overrides(args))
    except ValidationError as exc:
        print(f"errore di configurazione: {_format_validation_error(exc)}", file=sys.stderr)
        return EXIT_USAGE
    try:
        passphrase = _backup_passphrase(args, required=bool(args.include_secrets))
    except ValueError as exc:
        print(f"errore: {exc}", file=sys.stderr)
        return EXIT_USAGE
    if passphrase is not None and not args.include_secrets:
        print(
            "errore: la passphrase è ammessa solo con --include-secrets (backup cifrato).",
            file=sys.stderr,
        )
        return EXIT_USAGE
    paths = settings.resolve_paths()
    from myagentd.backup import BackupError, BackupService
    from myagentd.core.errors import AppError
    from myagentd.db.engine import Database

    db: Database | None = None
    if paths.db_path.exists():
        db = Database(
            paths.db_path,
            busy_timeout_ms=settings.db_busy_timeout_ms,
            synchronous=settings.db_synchronous,
        )
    service = BackupService(
        settings=settings, paths=paths, db=db, audit_actor_type="cli", audit_actor_id="local"
    )
    try:
        report = service.run_backup_sync(
            include_secrets=bool(args.include_secrets),
            passphrase=passphrase,
            label=args.label,
            output_dir=Path(args.output_dir) if args.output_dir else None,
        )
    except BackupError as exc:
        print(f"errore: {exc.message}", file=sys.stderr)
        return EXIT_ERROR
    except AppError as exc:
        print(f"errore: {exc.detail}", file=sys.stderr)
        return EXIT_USAGE
    finally:
        if db is not None:
            db.dispose()
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return EXIT_OK


def cmd_restore(args: argparse.Namespace) -> int:
    """Ripristina un backup (file o backup_id) in una directory pulita."""

    try:
        settings = build_settings(**_path_overrides(args))
    except ValidationError as exc:
        print(f"errore di configurazione: {_format_validation_error(exc)}", file=sys.stderr)
        return EXIT_USAGE
    try:
        passphrase = _backup_passphrase(args, required=False)
    except ValueError as exc:
        print(f"errore: {exc}", file=sys.stderr)
        return EXIT_USAGE
    paths = settings.resolve_paths()
    from myagentd.backup import BackupError, BackupService

    service = BackupService(
        settings=settings, paths=paths, db=None, audit_actor_type="cli", audit_actor_id="local"
    )
    target = Path(args.target) if args.target else paths.data_dir
    try:
        report = service.run_restore_sync(
            source=args.source,
            target=target,
            passphrase=passphrase,
            verify_integrity=not args.no_verify,
            overwrite=bool(args.force),
        )
    except BackupError as exc:
        print(f"errore: {exc.message}", file=sys.stderr)
        return EXIT_ERROR
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return EXIT_OK


def _lifecycle_overrides(args: argparse.Namespace) -> dict[str, Any]:
    """Override di configurazione per status/start/stop (stessi di serve)."""

    mapping = {
        "operator_host": getattr(args, "operator_host", None),
        "operator_port": getattr(args, "operator_port", None),
        "admin_host": getattr(args, "admin_host", None),
        "admin_port": getattr(args, "admin_port", None),
        "data_dir": getattr(args, "data_dir", None),
        "config_dir": getattr(args, "config_dir", None),
        "runtime_dir": getattr(args, "runtime_dir", None),
        "log_dir": getattr(args, "log_dir", None),
        "db_path": getattr(args, "db_path", None),
        "vault_mode": getattr(args, "vault_mode", None),
        "admin_enabled": False if getattr(args, "no_admin", False) else None,
    }
    overrides = {key: value for key, value in mapping.items() if value is not None}
    passphrase_file = getattr(args, "passphrase_file", None)
    if passphrase_file is not None:
        overrides["vault_passphrase"] = read_passphrase_file(Path(passphrase_file))
    return overrides


def _lifecycle_settings(args: argparse.Namespace) -> Any:
    overrides = _lifecycle_overrides(args)
    return build_settings(**overrides)


def cmd_status(args: argparse.Namespace) -> int:
    """Stato del daemon: servizio, salute, lock single-writer (nessun segreto)."""

    try:
        settings = _lifecycle_settings(args)
    except (ValueError, ValidationError) as exc:
        print(f"errore di configurazione: {exc}", file=sys.stderr)
        return EXIT_USAGE
    report = lifecycle.status_report(settings)
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(lifecycle.format_status(report))
    return EXIT_OK if report["running"] else lifecycle.EXIT_NOT_RUNNING


def cmd_start(args: argparse.Namespace) -> int:
    """Avvia il daemon (systemd --user se disponibile, altrimenti processo in background)."""

    try:
        settings = _lifecycle_settings(args)
    except (ValueError, ValidationError) as exc:
        print(f"errore di configurazione: {exc}", file=sys.stderr)
        return EXIT_USAGE
    code, message = lifecycle.start_daemon(
        settings, timeout=args.timeout, passphrase_file=args.passphrase_file
    )
    print(message, file=sys.stdout if code == 0 else sys.stderr)
    return code


def cmd_stop(args: argparse.Namespace) -> int:
    """Arresta il daemon (SIGTERM cooperativo; fallback SIGKILL dopo il timeout)."""

    try:
        settings = _lifecycle_settings(args)
    except (ValueError, ValidationError) as exc:
        print(f"errore di configurazione: {exc}", file=sys.stderr)
        return EXIT_USAGE
    code, message = lifecycle.stop_daemon(settings, timeout=args.timeout)
    print(message, file=sys.stdout if code == 0 else sys.stderr)
    return code


def _format_validation_error(exc: ValidationError) -> str:
    parts: list[str] = []
    for error in exc.errors():
        location = ".".join(str(item) for item in error.get("loc", ())) or "config"
        parts.append(f"{location}: {error.get('msg', 'valore non valido')} (env {location.upper()})")
    return "; ".join(parts)


def _add_path_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--data-dir", default=None, help="directory dati (default XDG_DATA_HOME/myagentd)")
    parser.add_argument("--config-dir", default=None, help="directory configurazione")
    parser.add_argument("--runtime-dir", default=None, help="directory runtime")
    parser.add_argument("--log-dir", default=None, help="directory log")
    parser.add_argument("--db-path", default=None, help="percorso del file SQLite")


def _add_lifecycle_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--operator-host", default=None, help="host listener operatore (solo loopback)")
    parser.add_argument("--operator-port", type=int, default=None)
    parser.add_argument("--admin-host", default=None, help="host listener admin (solo loopback)")
    parser.add_argument("--admin-port", type=int, default=None)
    parser.add_argument("--no-admin", action="store_true", help="non avviare il listener admin")
    parser.add_argument(
        "--vault-mode",
        choices=["auto", "keyring", "passphrase", "disabled"],
        default=None,
        help="modalità vault: auto (keyring, poi passphrase), keyring, passphrase, disabled",
    )
    parser.add_argument(
        "--passphrase-file",
        default=None,
        help="file con la passphrase del vault (meglio se 0600; alternativa: MYAGENTD_VAULT_PASSPHRASE)",
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog=DAEMON_NAME,
        description="mYagent local-first daemon (backend API e segreti).",
        allow_abbrev=False,
    )
    sub = parser.add_subparsers(dest="command", required=True, metavar="comando")

    serve = sub.add_parser(
        "serve", help="avvia i listener operatore (8765) e admin (8766)", allow_abbrev=False
    )
    _add_path_args(serve)
    serve.add_argument("--operator-host", default=None, help="host listener operatore (solo loopback)")
    serve.add_argument("--operator-port", type=int, default=None)
    serve.add_argument("--admin-host", default=None, help="host listener admin (solo loopback)")
    serve.add_argument("--admin-port", type=int, default=None)
    serve.add_argument("--no-admin", action="store_true", help="non avviare il listener admin")
    serve.add_argument("--log-level", choices=["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"], default=None)
    serve.add_argument("--log-text", action="store_true", help="log testuali (default JSON Lines)")
    serve.add_argument(
        "--vault-mode",
        choices=["auto", "keyring", "passphrase", "disabled"],
        default=None,
        help="modalità vault: auto (keyring, poi passphrase), keyring, passphrase, disabled",
    )
    serve.add_argument(
        "--passphrase-file",
        default=None,
        help="file contenente la passphrase del vault (meglio se 0600; alternativa: MYAGENTD_VAULT_PASSPHRASE)",
    )
    serve.set_defaults(func=cmd_serve)

    status = sub.add_parser(
        "status",
        help="mostra stato del daemon (servizio, salute, lock) senza segreti",
        allow_abbrev=False,
    )
    _add_path_args(status)
    _add_lifecycle_args(status)
    status.add_argument("--json", action="store_true", help="output JSON")
    status.set_defaults(func=cmd_status)

    start = sub.add_parser(
        "start",
        help="avvia il daemon (systemd --user myagentd.service se disponibile, altrimenti processo in background)",
        allow_abbrev=False,
    )
    _add_path_args(start)
    _add_lifecycle_args(start)
    start.add_argument(
        "--timeout", type=float, default=20.0, help="secondi di attesa per /health (default 20)"
    )
    start.set_defaults(func=cmd_start)

    stop = sub.add_parser(
        "stop",
        help="arresta il daemon (SIGTERM cooperativo, poi SIGKILL dopo il timeout)",
        allow_abbrev=False,
    )
    _add_path_args(stop)
    _add_lifecycle_args(stop)
    stop.add_argument(
        "--timeout", type=float, default=15.0, help="secondi di attesa dell'arresto (default 15)"
    )
    stop.set_defaults(func=cmd_stop)

    doctor = sub.add_parser(
        "doctor", help="diagnostica di installazione e stato (nessun segreto)", allow_abbrev=False
    )
    doctor.add_argument("--data-dir", default=None)
    doctor.set_defaults(func=cmd_doctor)

    version = sub.add_parser("version", help="mostra versione del daemon e dell'API")
    version.set_defaults(func=cmd_version)

    admin_tok = sub.add_parser(
        "admin-token",
        help="scrive un token monouso di step-up admin (runtime dir, 0600, TTL breve; niente token in argv)",
        allow_abbrev=False,
    )
    admin_tok.add_argument(
        "--runtime-dir", default=None, help="directory runtime (default XDG_RUNTIME_DIR/myagentd)"
    )
    admin_tok.add_argument("--data-dir", default=None, help="directory dati")
    admin_tok.set_defaults(func=cmd_admin_token)

    boot = sub.add_parser(
        "bootstrap-token",
        help="stampa il segreto di bootstrap monouso (solo admin locale; scade e vale una volta)",
        allow_abbrev=False,
    )
    boot.add_argument(
        "--runtime-dir", default=None, help="directory runtime (default XDG_RUNTIME_DIR/myagentd)"
    )
    boot.add_argument("--data-dir", default=None, help="directory dati")
    boot.set_defaults(func=cmd_bootstrap_token)

    backup = sub.add_parser(
        "backup",
        help="crea un backup consistente (DB SQLite online + config non segrete; segreti solo se cifrati)",
        allow_abbrev=False,
    )
    _add_path_args(backup)
    backup.add_argument(
        "--include-secrets",
        action="store_true",
        help="include i segreti in forma cifrata (richiede --passphrase-file o env)",
    )
    backup.add_argument(
        "--passphrase-file",
        default=None,
        help=(f"file con la passphrase del backup (meglio se 0600; alternativa: {BACKUP_PASSPHRASE_ENV})"),
    )
    backup.add_argument("--label", default=None, help="etichetta opzionale del backup")
    backup.add_argument(
        "--output-dir",
        default=None,
        help="copia l'artefatto anche in questa directory (0600) per backup esterni",
    )
    backup.set_defaults(func=cmd_backup)

    restore = sub.add_parser(
        "restore",
        help="ripristina un backup (file .myagentbackup o backup_id) in una directory pulita",
        allow_abbrev=False,
    )
    _add_path_args(restore)
    restore.add_argument("source", help="file .myagentbackup oppure backup_id nello store")
    restore.add_argument(
        "--target",
        default=None,
        help="directory di destinazione (default: directory dati del backend)",
    )
    restore.add_argument(
        "--passphrase-file",
        default=None,
        help=(
            "file con la passphrase del backup cifrato (meglio se 0600; alternativa: "
            f"{BACKUP_PASSPHRASE_ENV})"
        ),
    )
    restore.add_argument(
        "--no-verify",
        action="store_true",
        help="salta la verifica dei checksum (sconsigliato)",
    )
    restore.add_argument(
        "--force",
        action="store_true",
        help="sovrascrive i file del backup in un target non vuoto (daemon fermo)",
    )
    restore.set_defaults(func=cmd_restore)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    func: Any = getattr(args, "func", None)
    if func is None:  # pragma: no cover - argparse richiede un sottocomando
        parser.print_help()
        return EXIT_USAGE
    try:
        result: int = func(args)
    except KeyboardInterrupt:
        return 130
    return result


# Evita un warning lint per import usato solo in contesti di test/debug.
_ = os

__all__ = [
    "BACKUP_PASSPHRASE_ENV",
    "EXIT_ERROR",
    "EXIT_LOCKED",
    "EXIT_OK",
    "EXIT_USAGE",
    "build_parser",
    "cmd_admin_token",
    "cmd_backup",
    "cmd_bootstrap_token",
    "cmd_restore",
    "cmd_start",
    "cmd_status",
    "cmd_stop",
    "main",
    "read_passphrase_file",
]
