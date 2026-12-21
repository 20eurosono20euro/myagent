"""Contenitore applicativo: settings, percorsi, logging, DB, vault."""

from __future__ import annotations

import contextlib
import time
from dataclasses import dataclass, field
from typing import Any

from myagentd.auth.service import AuthService
from myagentd.checkpoints.service import WorkspaceCheckpointService
from myagentd.core.logging import configure_logging, get_logger
from myagentd.core.paths import AppPaths, ensure_directories
from myagentd.core.redaction import Redactor, default_redactor
from myagentd.core.settings import Settings
from myagentd.db.engine import Database
from myagentd.db.migrate import upgrade_to_head
from myagentd.db.repositories import WorkspaceRepository
from myagentd.policy.engine import PolicyEngine
from myagentd.pool.manager import CredentialPool
from myagentd.providers.admin_service import ProviderAdminService
from myagentd.providers.registry import build_registry
from myagentd.runtime.conversations import ConversationService
from myagentd.runtime.engine import RunEngine
from myagentd.runtime.service import RuntimeService
from myagentd.sandbox import build_sandbox
from myagentd.secrets.vault import Argon2Params, Vault
from myagentd.team.service import AgentsTeamsService
from myagentd.tools.registry import default_tool_registry
from myagentd.workflows.service import WorkflowService


@dataclass
class AppContainer:
    """Stato condiviso da listener operatore e admin."""

    settings: Settings
    paths: AppPaths
    redactor: Redactor
    db: Database
    vault: Vault
    auth: AuthService
    providers: ProviderAdminService
    runtime: RuntimeService
    chats: ConversationService
    pool: CredentialPool
    checkpoints: WorkspaceCheckpointService
    workflows: WorkflowService
    agents_teams: AgentsTeamsService
    sandbox: Any
    started_at: float = field(default_factory=time.monotonic)

    @property
    def uptime_s(self) -> int:
        return int(time.monotonic() - self.started_at)

    def close(self) -> None:
        with contextlib.suppress(Exception):
            self.runtime.stop_worker()
        try:
            self.db.dispose()
        finally:
            self.vault.close()


def build_container(
    settings: Settings,
    *,
    redactor: Redactor | None = None,
    database: Database | None = None,
    vault: Vault | None = None,
    run_migrations: bool = True,
    configure_logs: bool = True,
    http_transport: Any = None,
    sandbox: Any = None,
) -> AppContainer:
    """Prepara percorsi, logging, migrazioni DB, workspace locale e vault.

    Solleva `VaultAuthError` se la passphrase fornita non è corretta e
    `VaultCorruptError` se i metadati del vault sono invalidi: il servizio non
    deve partire in uno stato ambiguo. Se il vault non è sbloccabile (keyring
    assente, passphrase mancante) parte in stato `locked`: health funziona, le
    operazioni sui segreti falliscono in modo esplicito.
    """

    paths = ensure_directories(settings.resolve_paths())
    active_redactor = redactor or default_redactor
    if configure_logs:
        configure_logging(settings, redactor=active_redactor)

    if run_migrations and database is None:
        upgrade_to_head(paths.db_path)

    db = database or Database(
        paths.db_path,
        busy_timeout_ms=settings.db_busy_timeout_ms,
        synchronous=settings.db_synchronous,
    )
    auth = AuthService(settings=settings, paths=paths, redactor=active_redactor)
    if run_migrations:
        with db.session() as session:
            WorkspaceRepository(session).get_or_create_local()
            auth.ensure_bootstrap_secret(session)

    passphrase = (
        settings.vault_passphrase.get_secret_value() if settings.vault_passphrase is not None else None
    )
    active_vault = vault or Vault(
        vault_file=paths.vault_file,
        mode=settings.vault_mode,
        passphrase=passphrase,
        argon2=Argon2Params(
            time_cost=settings.vault_argon2_time_cost,
            memory_cost_kib=settings.vault_argon2_memory_kib,
            parallelism=settings.vault_argon2_parallelism,
        ),
        redactor=active_redactor,
    )

    adapter_registry = build_registry(enable_fake=settings.enable_fake_provider)
    credential_pool = CredentialPool(settings=settings, vault=active_vault, redactor=active_redactor)
    checkpoint_service = WorkspaceCheckpointService(settings=settings, paths=paths, redactor=active_redactor)
    workflows_service = WorkflowService(settings=settings, redactor=active_redactor)
    agents_teams_service = AgentsTeamsService(settings=settings, redactor=active_redactor)
    sandbox_runner = sandbox if sandbox is not None else build_sandbox(settings)
    providers_service = ProviderAdminService(
        settings=settings,
        vault=active_vault,
        registry=adapter_registry,
        redactor=active_redactor,
        http_transport=http_transport,
        pool=credential_pool,
    )
    runtime_engine = RunEngine(
        settings=settings,
        db=db,
        vault=active_vault,
        registry=adapter_registry,
        tools=default_tool_registry(),
        policy=PolicyEngine(),
        redactor=active_redactor,
        http_transport=http_transport,
        pool=credential_pool,
        checkpoints=checkpoint_service,
        sandbox=sandbox_runner,
    )
    runtime_service = RuntimeService(
        settings=settings, db=db, engine=runtime_engine, redactor=active_redactor
    )
    chats_service = ConversationService(settings=settings, redactor=active_redactor)

    log = get_logger("myagentd.container", redactor=active_redactor)
    if active_vault.status.unlocked:
        log.info("vault sbloccato", provider=active_vault.status.provider)
    else:
        log.warning(
            "vault non sbloccato: i segreti restano bloccati",
            vault_state=str(active_vault.status.state),
            reason=active_vault.status.reason,
        )
    return AppContainer(
        settings=settings,
        paths=paths,
        redactor=active_redactor,
        db=db,
        vault=active_vault,
        auth=auth,
        providers=providers_service,
        runtime=runtime_service,
        chats=chats_service,
        pool=credential_pool,
        checkpoints=checkpoint_service,
        workflows=workflows_service,
        agents_teams=agents_teams_service,
        sandbox=sandbox_runner,
    )


__all__ = ["AppContainer", "build_container"]
