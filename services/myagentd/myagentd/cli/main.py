"""Entry point CLI: `myagentd serve`, `myagentd doctor`, `myagentd version`.

La passphrase del vault può arrivare da `MYAGENTD_VAULT_PASSPHRASE` o da
`--passphrase-file` (file con permessi non leggibili da altri: si avvisa se i
permessi sono troppo aperti). Non viene mai accettata come argomento della
riga di comando, dove sarebbe visibile in `ps`.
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

from myagentd.core.paths import AppPaths
from myagentd.core.settings import build_settings
from myagentd.core.version import API_VERSION, DAEMON_NAME, VERSION
from myagentd.db.migrate import current_revision, head_revision

EXIT_OK = 0
EXIT_ERROR = 1
EXIT_USAGE = 2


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
    "EXIT_ERROR",
    "EXIT_OK",
    "EXIT_USAGE",
    "build_parser",
    "cmd_admin_token",
    "cmd_bootstrap_token",
    "main",
    "read_passphrase_file",
]
