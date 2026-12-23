"""Schemi Pydantic delle richieste auth/pairing (contratto §3, OpenAPI)."""

from __future__ import annotations

import re
from datetime import datetime
from decimal import Decimal
from typing import Annotated, Any, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, StrictBool, field_validator, model_validator

ProviderStrategy = Literal["priority", "round_robin", "weighted_round_robin", "least_used", "sticky"]
BudgetWindow = Literal["day", "month", "total"]


class StepUpRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reauth_token: str = Field(min_length=1, max_length=256)


class DeviceRegistration(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=100)
    platform: str = Field(min_length=1, max_length=32)
    app_version: str = Field(min_length=1, max_length=64)


class BootstrapRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    bootstrap_secret: str = Field(min_length=1, max_length=512)
    device: DeviceRegistration | None = None


class PairingStartRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ttl_seconds: int = Field(default=120, ge=30, le=300)
    label: str | None = Field(default=None, max_length=100)
    require_confirmation: bool = True


class PairingCompleteRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    pairing_id: str = Field(min_length=1, max_length=80)
    code: str = Field(min_length=1, max_length=32)
    device: DeviceRegistration
    client_nonce: str = Field(min_length=8, max_length=256)


class PairingClaimRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str = Field(min_length=1, max_length=32)
    client_nonce: str = Field(min_length=8, max_length=256)


class PairingCancelRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str | None = Field(default=None, max_length=32)
    client_nonce: str | None = Field(default=None, max_length=256)


class RefreshRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    refresh_token: str = Field(min_length=1, max_length=512)


QuotaGroupWindow = Literal["minute", "hour", "day", "month"]


class QuotaGroupCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=100)
    window: QuotaGroupWindow
    rpm_limit: int | None = Field(default=None, ge=0)
    tpm_limit: int | None = Field(default=None, ge=0)
    budget: BudgetInput | None = None
    reset_at: datetime | None = None
    notes: str | None = Field(default=None, max_length=500)


class QuotaGroupUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=100)
    rpm_limit: int | None = Field(default=None, ge=0)
    tpm_limit: int | None = Field(default=None, ge=0)
    budget: BudgetInput | None = None
    window: QuotaGroupWindow | None = None
    reset_at: datetime | None = None
    notes: str | None = Field(default=None, max_length=500)


class WorkflowCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=100)
    description: str | None = Field(default=None, max_length=500)
    yaml: str = Field(min_length=1, max_length=65536)


class WorkflowUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=100)
    description: str | None = Field(default=None, max_length=500)
    yaml: str | None = Field(default=None, min_length=1, max_length=65536)


class WorkflowValidateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    yaml: str | None = Field(default=None, max_length=65536)


# =========================================================================
# Profili agente e team (M-01, parte 1: solo definizioni)
# =========================================================================
RiskClass = Literal["R0", "R1", "R2", "R3", "R4", "R5", "R6"]
TeamStrategy = Literal["supervisor", "pipeline", "fan_out_fan_in", "independent_review", "consensus"]
ToolName = Annotated[str, Field(min_length=1, max_length=100)]
EgressRule = Annotated[str, Field(min_length=1, max_length=255)]
DecimalCost = Annotated[str, Field(pattern=r"^[0-9]+(\.[0-9]+)?$", max_length=40)]


class AgentPermissionsInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    allowed_tools: list[ToolName] | None = Field(default=None, max_length=200)
    denied_tools: list[ToolName] | None = Field(default=None, max_length=200)
    max_risk_class: RiskClass | None = None
    egress_allowlist: list[EgressRule] | None = Field(default=None, max_length=100)
    can_delegate: bool | None = None


class AgentBudgetInput(BaseModel):
    """Allineato a OpenAPI `Budget`; i range sono validati dal servizio."""

    model_config = ConfigDict(extra="forbid")

    max_iterations: int | None = Field(default=None, ge=0)
    max_loop_rounds: int | None = Field(default=None, ge=1)
    max_seconds: int | None = Field(default=None, ge=1)
    max_tokens: int | None = Field(default=None, ge=0)
    max_cost_usd: DecimalCost | None = None
    max_concurrency: int | None = Field(default=None, ge=1)
    max_tokens_per_step: int | None = Field(default=None, ge=0)
    max_tool_calls: int | None = Field(default=None, ge=0)


class AgentProfileCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=100)
    role: str = Field(min_length=1, max_length=100)
    description: str | None = Field(default=None, max_length=500)
    instructions: str = Field(max_length=32_000)
    model: str | None = Field(default=None, max_length=200)
    provider_id: str | None = Field(default=None, max_length=80)
    tools: list[ToolName] | None = Field(default=None, max_length=200)
    permissions: AgentPermissionsInput | None = None
    budget: AgentBudgetInput | None = None
    enabled: bool = True


class AgentProfileUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=100)
    role: str | None = Field(default=None, min_length=1, max_length=100)
    description: str | None = Field(default=None, max_length=500)
    instructions: str | None = Field(default=None, max_length=32_000)
    model: str | None = Field(default=None, max_length=200)
    provider_id: str | None = Field(default=None, max_length=80)
    tools: list[ToolName] | None = Field(default=None, max_length=200)
    permissions: AgentPermissionsInput | None = None
    budget: AgentBudgetInput | None = None
    enabled: bool | None = None


class TeamMemberInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    agent_id: str = Field(min_length=1, max_length=80)
    role: str | None = Field(default=None, max_length=100)


class TeamLimitsInput(BaseModel):
    """OpenAPI `TeamLimits` + campi di team-design §1 (validati dal servizio)."""

    model_config = ConfigDict(extra="forbid")

    max_agents: int | None = Field(default=None, ge=1)
    max_concurrency: int | None = Field(default=None, ge=1)
    max_depth: int | None = Field(default=None, ge=0)
    timeout_seconds: int | None = Field(default=None, ge=1)
    max_tasks: int | None = Field(default=None, ge=1)
    max_messages: int | None = Field(default=None, ge=1)
    max_coordinator_turns: int | None = Field(default=None, ge=1)
    spawn_approval_threshold: int | None = Field(default=None, ge=0)


class TeamCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=100)
    description: str | None = Field(default=None, max_length=500)
    strategy: TeamStrategy = "supervisor"
    coordinator_agent_id: str | None = Field(default=None, max_length=80)
    members: list[TeamMemberInput] = Field(max_length=50)
    limits: TeamLimitsInput | None = None
    budget: AgentBudgetInput | None = None
    enabled: bool = True


class TeamUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=100)
    description: str | None = Field(default=None, max_length=500)
    strategy: TeamStrategy | None = None
    coordinator_agent_id: str | None = Field(default=None, max_length=80)
    members: list[TeamMemberInput] | None = Field(default=None, max_length=50)
    limits: TeamLimitsInput | None = None
    budget: AgentBudgetInput | None = None
    enabled: bool | None = None


class QuotaGroupResetRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str = Field(min_length=1, max_length=500)
    reset_counters: bool = True
    clear_quarantine: bool = True


# =========================================================================
# Conversazioni, messaggi (B-07)
# =========================================================================
class ConversationCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    project_id: str | None = Field(default=None, max_length=80)
    title: str | None = Field(default=None, max_length=200)
    default_model: str | None = Field(default=None, max_length=200)


class ConversationUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, max_length=200)
    default_model: str | None = Field(default=None, max_length=200)
    status: Literal["active", "archived"] | None = None


class MessageCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    client_message_id: str = Field(min_length=1, max_length=64)
    content: str | list[dict[str, Any]]
    attachments: list[str] | None = None
    model: str | None = Field(default=None, max_length=200)
    mode: Literal["chat", "agent"]
    autonomy: Literal["manual", "assisted", "autonomous"] | None = None
    agent_id: str | None = Field(default=None, max_length=80)
    team_id: str | None = Field(default=None, max_length=80)
    workflow_id: str | None = Field(default=None, max_length=80)
    context_options: dict[str, Any] | None = None
    auto_prompt: bool = False
    max_loop_rounds: int | None = Field(default=None, ge=1)
    plan_review: bool = False


# =========================================================================
# Progetti, run, approvazioni (harness)
# =========================================================================
class ProjectCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=100)
    root_path: str = Field(min_length=1, max_length=4096)
    instructions: str | None = Field(default=None, max_length=32_000)


class RunBudget(BaseModel):
    model_config = ConfigDict(extra="forbid")

    max_iterations: int | None = Field(default=None, ge=0)
    max_seconds: int | None = Field(default=None, ge=1)
    max_tokens: int | None = Field(default=None, ge=0)
    max_cost_usd: str | None = Field(default=None, max_length=40)
    max_concurrency: int | None = Field(default=None, ge=1)
    max_tokens_per_step: int | None = Field(default=None, ge=0)
    max_tool_calls: int | None = Field(default=None, ge=0)
    max_loop_rounds: int | None = Field(default=None, ge=1)


class RunCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: str = Field(default="agent", min_length=1, max_length=32)
    project_id: str | None = Field(default=None, max_length=80)
    conversation_id: str | None = Field(default=None, max_length=80)
    agent_id: str | None = Field(default=None, max_length=80)
    team_id: str | None = Field(default=None, max_length=80)
    workflow_id: str | None = Field(default=None, max_length=80)
    input: dict[str, Any]
    autonomy: Literal["manual", "assisted", "autonomous"] | None = None
    # Modalità di permesso: read-only|workspace-write|danger-full-access|auto-review
    # (alias `auto` → `auto-review`); `custom` è derivato e rifiutato con 400.
    permission_mode: str | None = Field(default=None, max_length=32)
    budget: RunBudget | None = None
    idempotency: str | None = Field(default=None, max_length=200)


class RunCancelRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str | None = Field(default=None, max_length=500)


class RunInputRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    input_id: str = Field(min_length=1, max_length=80)
    text: str = Field(min_length=1, max_length=8000)


class RewindRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    checkpoint_id: str = Field(min_length=1, max_length=80)
    confirm: StrictBool
    force: StrictBool = False


class PlanTaskInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=1, max_length=80)
    title: str = Field(min_length=1, max_length=300)
    status: Literal["pending", "running", "done", "blocked", "skipped", "failed"] = "pending"
    description: str | None = Field(default=None, max_length=4000)
    acceptance: list[str] = Field(default_factory=list)
    depends_on: list[str] | None = None
    risk_class: str | None = Field(default=None, max_length=40)


class RunPlanInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    summary: str | None = Field(default=None, max_length=2000)
    tasks: list[PlanTaskInput] = Field(min_length=1, max_length=20)
    assumptions: list[str] = Field(default_factory=list)
    verification_criteria: list[str] = Field(default_factory=list)
    updated_at: str | None = Field(default=None, max_length=64)


class RunPlanUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    plan: RunPlanInput
    reason: str | None = Field(default=None, max_length=500)


class PlanApprovalRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    plan_version: int = Field(ge=1)
    note: str | None = Field(default=None, max_length=500)


class ApprovalDecisionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    decision: Literal["approve", "deny"]
    expected_hash: str = Field(min_length=8, max_length=128)
    note: str | None = Field(default=None, max_length=500)


# =========================================================================
class ProviderCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=100)
    kind: str = Field(min_length=1, max_length=40)
    base_url: str | None = Field(default=None, max_length=500)
    auth_scheme: str | None = Field(default=None, max_length=32)
    adapter_options: dict[str, Any] = Field(default_factory=dict)
    strategy: ProviderStrategy = "priority"
    quota_group_id: str | None = Field(default=None, max_length=80)
    quota_group: str | None = Field(default=None, max_length=80)
    default_model: str | None = Field(default=None, max_length=200)
    enabled: bool | None = None


class ProviderUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=100)
    kind: str | None = Field(default=None, max_length=40)
    base_url: str | None = Field(default=None, max_length=500)
    auth_scheme: str | None = Field(default=None, max_length=32)
    adapter_options: dict[str, Any] | None = None
    strategy: ProviderStrategy | None = None
    quota_group_id: str | None = Field(default=None, max_length=80)
    quota_group: str | None = Field(default=None, max_length=80)
    default_model: str | None = Field(default=None, max_length=200)
    enabled: bool | None = None


class BudgetInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    max_cost_usd: Decimal = Field(ge=0)
    window: BudgetWindow = "month"


class CredentialCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    label: str = Field(min_length=1, max_length=100)
    secret: str = Field(min_length=1, max_length=4096)
    priority: int = Field(default=1, ge=1)
    weight: int = Field(default=1, ge=0)
    rpm_limit: int | None = Field(default=None, ge=0)
    tpm_limit: int | None = Field(default=None, ge=0)
    budget: BudgetInput | None = None
    expires_at: datetime | None = None
    quota_group_id: str | None = Field(default=None, max_length=80)
    quota_group: str | None = Field(default=None, max_length=80)
    models: list[str] | None = None
    egress: dict[str, Any] | str | None = None


class CredentialUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    label: str | None = Field(default=None, min_length=1, max_length=100)
    priority: int | None = Field(default=None, ge=1)
    weight: int | None = Field(default=None, ge=0)
    rpm_limit: int | None = Field(default=None, ge=0)
    tpm_limit: int | None = Field(default=None, ge=0)
    budget: BudgetInput | None = None
    expires_at: datetime | None = None
    quota_group_id: str | None = Field(default=None, max_length=80)
    quota_group: str | None = Field(default=None, max_length=80)
    models: list[str] | None = None
    egress: dict[str, Any] | str | None = None


class CredentialRotateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    secret: str = Field(min_length=1, max_length=4096)


class ProviderTestRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    consent: bool | None = None
    model: str | None = Field(default=None, max_length=200)


class CredentialProbeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    consent: bool | None = None
    model: str | None = Field(default=None, max_length=200)


class ModelRefreshRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    provider_id: str | None = Field(default=None, max_length=80)


# =========================================================================
# Backup e ripristino (B-11)
# =========================================================================
class BackupCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    include_secrets: StrictBool
    passphrase: str | None = Field(default=None, max_length=1024)
    label: str | None = Field(default=None, max_length=200)


class BackupRestoreRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    confirm: StrictBool
    passphrase: str | None = Field(default=None, max_length=1024)
    target: str | None = Field(default=None, max_length=4096)
    verify_integrity: StrictBool = True


# =========================================================================
# Impostazioni applicative (sezione 10 del contratto; solo listener admin)
# =========================================================================
_EGRESS_HOST_RE = re.compile(
    r"^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)*$"
)


class _SettingsSectionUpdate(BaseModel):
    """Base dei PATCH parziali di sezione: `extra=forbid`, nessun null esplicito."""

    model_config = ConfigDict(extra="forbid")

    @model_validator(mode="after")
    def _reject_explicit_null(self) -> Self:
        for name in self.model_fields_set:
            if getattr(self, name) is None:
                raise ValueError(f"`{name}` non può essere null: invia solo i campi da modificare")
        return self


class SettingsGeneralUpdate(_SettingsSectionUpdate):
    language: str | None = Field(default=None, min_length=2, max_length=32)
    theme: Literal["system", "dark", "light"] | None = None
    default_autonomy: Literal["manual", "assisted", "autonomous"] | None = None
    autostart: StrictBool | None = None
    keep_server_running: StrictBool | None = None
    update_channel: Literal["stable", "beta"] | None = None


class SettingsPolicyUpdate(_SettingsSectionUpdate):
    default_approval_ttl_seconds: int | None = Field(default=None, ge=1, le=86400)
    egress_allowlist: list[str] | None = Field(default=None, max_length=200)
    allow_remote_embeddings: StrictBool | None = None

    @field_validator("egress_allowlist")
    @classmethod
    def _normalize_egress_allowlist(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return None
        hosts: list[str] = []
        for raw in value:
            host = raw.strip().lower()
            if not host or len(host) > 253 or not _EGRESS_HOST_RE.fullmatch(host):
                raise ValueError(
                    "egress_allowlist accetta solo hostname (senza schema, porta, percorso o wildcard)"
                )
            if host not in hosts:
                hosts.append(host)
        return hosts


class SettingsNotificationsUpdate(_SettingsSectionUpdate):
    desktop_enabled: StrictBool | None = None
    push_enabled: StrictBool | None = None


class SettingsTelemetryUpdate(_SettingsSectionUpdate):
    enabled: StrictBool | None = None


class SettingsUpdate(BaseModel):
    """PATCH parziale: merge per sezione; campi sconosciuti rifiutati (400)."""

    model_config = ConfigDict(extra="forbid")

    general: SettingsGeneralUpdate | None = None
    policy: SettingsPolicyUpdate | None = None
    notifications: SettingsNotificationsUpdate | None = None
    telemetry: SettingsTelemetryUpdate | None = None

    @model_validator(mode="after")
    def _reject_explicit_null_sections(self) -> Self:
        for name in self.model_fields_set:
            if getattr(self, name) is None:
                raise ValueError(f"`{name}` non può essere null")
        return self


# =========================================================================
# Progetti, run, approvazioni (harness)
__all__ = [
    "AgentBudgetInput",
    "AgentPermissionsInput",
    "AgentProfileCreate",
    "AgentProfileUpdate",
    "ApprovalDecisionRequest",
    "BackupCreateRequest",
    "BackupRestoreRequest",
    "BootstrapRequest",
    "BudgetInput",
    "ConversationCreate",
    "ConversationUpdate",
    "CredentialCreate",
    "CredentialProbeRequest",
    "CredentialRotateRequest",
    "CredentialUpdate",
    "DeviceRegistration",
    "MessageCreateRequest",
    "ModelRefreshRequest",
    "PairingCancelRequest",
    "PairingClaimRequest",
    "PairingCompleteRequest",
    "PairingStartRequest",
    "PlanApprovalRequest",
    "PlanTaskInput",
    "ProjectCreate",
    "ProviderCreate",
    "ProviderStrategy",
    "ProviderTestRequest",
    "ProviderUpdate",
    "RefreshRequest",
    "RewindRequest",
    "RunBudget",
    "RunCancelRequest",
    "RunCreateRequest",
    "RunInputRequest",
    "RunPlanInput",
    "RunPlanUpdate",
    "SettingsGeneralUpdate",
    "SettingsNotificationsUpdate",
    "SettingsPolicyUpdate",
    "SettingsTelemetryUpdate",
    "SettingsUpdate",
    "StepUpRequest",
    "TeamCreate",
    "TeamLimitsInput",
    "TeamMemberInput",
    "TeamStrategy",
    "TeamUpdate",
    "WorkflowCreate",
    "WorkflowUpdate",
    "WorkflowValidateRequest",
]
