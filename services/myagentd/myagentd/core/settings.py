"""Impostazioni tipizzate di `myagentd` (B-01).

Precedenza: argomenti espliciti (`Settings(...)`) > variabili d'ambiente
`MYAGENTD_*` > default. Il file `.env` non è letto di proposito: i segreti del
vault arrivano dal keyring o da una passphrase fornita all'avvio, non da file
di configurazione in chiaro (docs/03-security.md §5.1).

Vincoli di sicurezza validati qui:

- entrambi i listener devono ascoltare su loopback (`127.0.0.1`, `localhost`,
  `::1`); l'accesso remoto passa da Tailscale Serve / reverse proxy TLS davanti
  al listener operatore (ADR-0012, docs/03-security.md §3.2.1);
- i due listener non possono condividere la porta;
- l'admin listener non è mai esposto su rete non loopback.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Literal

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from myagentd.core.http import is_loopback_host
from myagentd.core.paths import AppPaths, resolve_paths
from myagentd.core.version import VERSION

LogLevel = Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]
VaultMode = Literal["auto", "keyring", "passphrase", "disabled"]
SyncMode = Literal["NORMAL", "FULL"]
PermissionModeSetting = Literal["read-only", "workspace-write", "danger-full-access", "auto-review"]

# Origini dei client Tauri (webview) ammesse di default; in sviluppo si possono
# aggiungere le origini Vite via `MYAGENTD_CORS_ALLOW_ORIGINS`.
DEFAULT_TAURI_ORIGINS: tuple[str, ...] = (
    "tauri://localhost",
    "http://tauri.localhost",
    "https://tauri.localhost",
)


def _default_trusted_hosts() -> list[str]:
    return ["127.0.0.1", "localhost", "[::1]"]


def _default_cors_origins() -> list[str]:
    return list(DEFAULT_TAURI_ORIGINS)


class Settings(BaseSettings):
    """Configurazione del daemon; campi sovrascrivibili via env `MYAGENTD_*`."""

    model_config = SettingsConfigDict(
        env_prefix="MYAGENTD_",
        env_file=None,
        extra="ignore",
        case_sensitive=False,
        validate_default=True,
    )

    # Identità
    app_name: str = "mYagent"
    version: str = VERSION

    # Percorsi (None → XDG; vedi core.paths.resolve_paths)
    data_dir: Path | None = None
    config_dir: Path | None = None
    runtime_dir: Path | None = None
    log_dir: Path | None = None
    db_path: Path | None = None

    # Listener: operatore (8765) e admin (8766), entrambi solo loopback
    operator_host: str = "127.0.0.1"
    operator_port: int = Field(default=8765, ge=1, le=65535)
    admin_host: str = "127.0.0.1"
    admin_port: int = Field(default=8766, ge=1, le=65535)
    admin_enabled: bool = True

    # HTTP: Host/Origin allowlist
    trusted_hosts: list[str] = Field(default_factory=_default_trusted_hosts)
    cors_allow_origins: list[str] = Field(default_factory=_default_cors_origins)

    # OpenAPI: il contratto lo vuole autenticato e disattivabile via config
    # (docs/api/contract.md §2). Esposto solo con auth; `false` risponde 404.
    openapi_enabled: bool = True

    # Limite del corpo delle richieste HTTP (anti-DoS autenticato). Non riguarda
    # le risposte in streaming SSE: il middleware conta solo il body in ingresso.
    max_body_bytes: int = Field(default=1024 * 1024, ge=1024, le=64 * 1024 * 1024)

    # Logging
    log_level: LogLevel = "INFO"
    log_json: bool = True
    log_rotate_bytes: int = Field(default=5 * 1024 * 1024, ge=1024)
    log_backup_count: int = Field(default=5, ge=0)

    # Database
    db_synchronous: SyncMode = "NORMAL"
    db_busy_timeout_ms: int = Field(default=5000, ge=0, le=60_000)

    # Auth, sessioni, pairing (B-04)
    bootstrap_ttl_seconds: int = Field(default=600, ge=60, le=86400)
    access_token_ttl_seconds: int = Field(default=900, ge=60, le=86400)
    refresh_token_ttl_seconds: int = Field(default=2_592_000, ge=300, le=31_536_000)
    admin_recent_seconds: int = Field(default=1800, ge=60, le=86400)
    admin_reauth_ttl_seconds: int = Field(default=120, ge=30, le=900)
    server_public_url: str = "http://127.0.0.1:8765"
    rate_limit_auth_per_minute: int = Field(default=60, ge=1, le=10_000)
    rate_limit_pairing_start_per_minute: int = Field(default=10, ge=1, le=10_000)
    rate_limit_pairing_attempts: int = Field(default=10, ge=1, le=1000)
    idempotency_ttl_seconds: int = Field(default=86400, ge=60)

    # SSE /events (B-07)
    event_poll_seconds: float = Field(default=0.2, gt=0.02, le=5.0)
    event_heartbeat_seconds: float = Field(default=15.0, ge=1.0, le=120.0)
    event_stream_max_seconds: float = Field(default=900.0, ge=0.2, le=3600.0)
    event_stream_max_gap: int = Field(default=5000, ge=1, le=1_000_000)
    event_ticket_ttl_seconds: int = Field(default=60, ge=10, le=600)
    # Connessioni SSE concorrenti per dispositivo (o per workspace se si usa un
    # ticket EventSource) e rate limit sui ticket.
    event_max_connections_per_device: int = Field(default=4, ge=1, le=64)
    rate_limit_event_ticket_per_minute: int = Field(default=30, ge=1, le=1000)

    # Contratto OpenAPI versionato servito da GET /api/v1/openapi.json
    openapi_contract_path: Path | None = None

    # Provider adapter (B-05)
    provider_timeout_seconds: float = Field(default=20.0, gt=0.1, le=300.0)
    enable_fake_provider: bool = False  # adapter `fake` deterministico per test/CI

    # Usage (B-07)
    usage_default_window_hours: int = Field(default=24, ge=1, le=24 * 90)

    # Sandbox processi (A-03): bubblewrap su Linux, fail-safe se assente
    sandbox_mode: Literal["auto", "disabled"] = "auto"
    sandbox_bwrap_path: str = Field(default="bwrap", max_length=200)
    shell_allowlist: str = Field(default="", max_length=2000)

    # Modalità di permesso di default per i nuovi run (env `MYAGENTD_PERMISSION_MODE`).
    # Valori: read-only | workspace-write | danger-full-access | auto-review;
    # alias `auto` → `auto-review`. `custom` non è selezionabile.
    permission_mode: PermissionModeSetting = "workspace-write"

    # Rete: http.fetch (TOOL-05, R3). Allowlist esplicita di domini, niente wildcard.
    http_allowlist: str = Field(default="", max_length=4000)
    http_timeout_seconds: int = Field(default=15, ge=1, le=60)
    http_max_bytes: int = Field(default=262144, ge=1024, le=1048576)

    # Ask user / waiting_input (A-12)
    ask_ttl_seconds: int = Field(default=600, ge=30, le=86400)

    # Subagenti isolati read-only v1
    subagent_max_per_run: int = Field(default=3, ge=1, le=20)
    subagent_max_iterations: int = Field(default=4, ge=1, le=50)

    # Verifier indipendente di Auto Prompting v2 (C3). Default: nessuna
    # configurazione → self-review sul target del run (`model_self_review`).
    # Se `verifier_provider_id`/`verifier_model` sono impostati, il revisore usa
    # una selezione separata dal pool per quel provider/modello; se non è
    # disponibile il run fallisce in modo chiuso (mai fallback silenzioso).
    # `verifier_require_independent=true` richiede che il revisore effettivo
    # differisca dal generatore (provider o modello).
    verifier_provider_id: str | None = Field(default=None, max_length=200)
    verifier_model: str | None = Field(default=None, max_length=200)
    verifier_require_independent: bool = False

    # Checkpoint del workspace e rewind (CKPT-01..03)
    workspace_checkpoints_enabled: bool = True
    workspace_checkpoints_max_file_bytes: int = Field(default=2 * 1024 * 1024, ge=1, le=1024 * 1024 * 1024)
    workspace_checkpoints_max_files: int = Field(default=5000, ge=1, le=1_000_000)
    workspace_checkpoints_max_total_bytes: int = Field(
        default=128 * 1024 * 1024, ge=1, le=10 * 1024 * 1024 * 1024
    )
    workspace_checkpoints_keep_per_run: int = Field(default=50, ge=1, le=10_000)

    # Pool multi-chiave / quota / lease (B-06)
    pool_lease_ttl_seconds: float = Field(default=60.0, gt=0.1, le=3600.0)
    pool_max_attempts: int = Field(default=3, ge=1, le=10)
    pool_circuit_failures: int = Field(default=3, ge=1, le=20)
    pool_circuit_cooldown_seconds: int = Field(default=60, ge=1, le=3600)
    pool_rate_limit_cooldown_seconds: int = Field(default=30, ge=1, le=3600)
    pool_default_cooldown_seconds: int = Field(default=30, ge=1, le=3600)

    # Runtime agentico / harness (A-01..A-06)
    worker_enabled: bool = True
    worker_poll_seconds: float = Field(default=0.1, gt=0.01, le=10.0)
    approval_ttl_seconds: int = Field(default=600, ge=30, le=86400)
    max_agent_iterations: int = Field(default=8, ge=1, le=100)
    max_loop_rounds_cap: int = Field(default=5, ge=1, le=20)
    max_tool_calls: int = Field(default=16, ge=1, le=500)
    run_timeout_seconds: int = Field(default=300, ge=5, le=3600)
    tool_max_output_bytes: int = Field(default=65536, ge=1024, le=4_000_000)
    shell_timeout_seconds: int = Field(default=30, ge=1, le=600)

    # Vault (docs/03-security.md §5.1)
    vault_mode: VaultMode = "auto"
    vault_passphrase: SecretStr | None = None
    vault_argon2_time_cost: int = Field(default=3, ge=1, le=20)
    vault_argon2_memory_kib: int = Field(default=65536, ge=8192, le=1_048_576)
    vault_argon2_parallelism: int = Field(default=4, ge=1, le=16)

    @field_validator("log_level", mode="before")
    @classmethod
    def _normalize_log_level(cls, value: object) -> object:
        return value.upper() if isinstance(value, str) else value

    @field_validator("vault_mode", mode="before")
    @classmethod
    def _normalize_vault_mode(cls, value: object) -> object:
        return value.lower() if isinstance(value, str) else value

    @field_validator("permission_mode", mode="before")
    @classmethod
    def _normalize_permission_mode(cls, value: object) -> object:
        if isinstance(value, str):
            candidate = value.strip().lower()
            if candidate == "auto":
                return "auto-review"
            return candidate
        return value

    @field_validator("operator_host", "admin_host")
    @classmethod
    def _host_must_be_loopback(cls, value: str) -> str:
        host = value.strip()
        if not is_loopback_host(host):
            raise ValueError(
                "i listener di myagentd devono ascoltare su loopback "
                "(127.0.0.1, localhost o ::1); per l'accesso remoto usare "
                "Tailscale Serve o un reverse proxy TLS davanti al listener operatore"
            )
        return host

    @field_validator("server_public_url")
    @classmethod
    def _server_url(cls, value: str) -> str:
        url = value.strip().rstrip("/")
        if not (url.startswith("http://") or url.startswith("https://")):
            raise ValueError("server_public_url deve iniziare con http:// o https://")
        return url

    @field_validator("trusted_hosts", "cors_allow_origins")
    @classmethod
    def _strip_entries(cls, value: list[str]) -> list[str]:
        return [item.strip() for item in value if item and item.strip()]

    @field_validator("verifier_provider_id", "verifier_model")
    @classmethod
    def _strip_optional_verifier(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None

    @model_validator(mode="after")
    def _listeners_must_differ(self) -> Settings:
        if self.operator_port == self.admin_port:
            raise ValueError("operator_port e admin_port devono essere diversi")
        return self

    def resolve_paths(self) -> AppPaths:
        return resolve_paths(
            data_dir=self.data_dir,
            config_dir=self.config_dir,
            runtime_dir=self.runtime_dir,
            log_dir=self.log_dir,
            db_path=self.db_path,
        )

    @property
    def shell_allowlist_names(self) -> frozenset[str]:
        """Eseguibili ammessi per shell.exec in autonomia Autonoma (solo con sandbox attiva)."""

        parts = self.shell_allowlist.replace(" ", ",").split(",")
        return frozenset(part.strip() for part in parts if part.strip())

    @property
    def http_allowlist_hosts(self) -> frozenset[str]:
        """Domini ammessi per http.fetch e per l'auto-allow R3; niente wildcard/IP."""

        parts = self.http_allowlist.replace(" ", ",").split(",")
        hosts: set[str] = set()
        for part in parts:
            candidate = part.strip().lower().rstrip(".")
            if not candidate or candidate.startswith("*") or "/" in candidate or ":" in candidate:
                continue
            hosts.add(candidate)
        return frozenset(hosts)

    def public_summary(self) -> dict[str, Any]:
        """Sommario sicuro per log/diagnostica (nessun segreto)."""

        return {
            "app_name": self.app_name,
            "version": self.version,
            "operator_listener": f"{self.operator_host}:{self.operator_port}",
            "admin_listener": (f"{self.admin_host}:{self.admin_port}" if self.admin_enabled else "disabled"),
            "vault_mode": self.vault_mode,
            "db_synchronous": self.db_synchronous,
            "log_level": self.log_level,
            "log_json": self.log_json,
            "openapi_enabled": self.openapi_enabled,
        }


def build_settings(**overrides: Any) -> Settings:
    """Costruisce `Settings` con override espliciti (env resta la base)."""

    return Settings(**overrides)


__all__ = ["DEFAULT_TAURI_ORIGINS", "LogLevel", "Settings", "SyncMode", "VaultMode", "build_settings"]
