"""Servizio delle definizioni agente e team (M-01, parte 1).

CRUD versionato e validato; nessuna esecuzione di run team parte da qui (il
runtime arriva in una fetta successiva). ETag forte = `"<version>"`;
PATCH/DELETE richiedono `If-Match` (412 se manca o non corrisponde).

Scelte di questa fetta:

- **DELETE hard** per agenti e team (nessun run li referenzia ancora). Un
  agente referenziato da almeno un team (membro o coordinatore) non può essere
  eliminato: `409 agent_in_use` con l'elenco dei team. L'eliminazione di un
  team rimuove anche le righe `team_members` (nessun run attivo da bloccare).
- **PATCH parziale**: campi scalari/liste sostituiti; `permissions`, `budget` e
  `limits` sono mappe aggiornate per chiave (una sottochiave `null` rimuove la
  chiave); `members` sostituisce l'intero elenco (l'ordine è preservato).
- **Nessun segreto**: i valori stringa passano da `contains_secret` e le
  chiavi sconosciute sono rifiutate; l'audit registra solo nome, versione,
  campi aggiornati e (per i team) strategia/conteggio membri.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from sqlalchemy import and_, delete, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from myagentd.auth.tokens import AuthContext
from myagentd.core.errors import AppError, not_found, validation_error
from myagentd.core.ids import new_id
from myagentd.core.logging import iso_z
from myagentd.core.pagination import clamp_limit, decode_cursor, encode_cursor
from myagentd.core.redaction import Redactor, default_redactor
from myagentd.core.settings import Settings
from myagentd.db.models import Agent, Provider, Team, TeamMember
from myagentd.db.repositories import AuditRepository
from myagentd.team.validation import (
    validate_agent_fields,
    validate_team_consistency,
    validate_team_fields,
)


def _merge_mapping(existing: object, provided: Mapping[str, Any]) -> dict[str, Any]:
    """Unisce `provided` in `existing`; un valore `None` rimuove la chiave."""

    result: dict[str, Any] = dict(existing) if isinstance(existing, Mapping) else {}
    for key, value in provided.items():
        if value is None:
            result.pop(key, None)
        else:
            result[key] = value
    return result


class AgentsTeamsService:
    def __init__(self, *, settings: Settings, redactor: Redactor | None = None) -> None:
        self.settings = settings
        self.redactor = redactor or default_redactor

    # =====================================================================
    # Helper
    # =====================================================================
    @staticmethod
    def etag_for(version: int) -> str:
        return f'"{version}"'

    def check_if_match(self, version: int, if_match: str | None) -> None:
        if if_match is None or not if_match.strip():
            raise AppError(
                "precondition_failed",
                status=412,
                detail="Header If-Match obbligatorio per questa operazione.",
                action="Leggi la risorsa, prendi l'ETag corrente e invialo in If-Match.",
                errors=[{"field": "header.If-Match", "message": "obbligatorio", "type": "missing"}],
            )
        tokens = [part.strip() for part in if_match.split(",")]
        accepted = {self.etag_for(version), str(version), "*"}
        if not any(token in accepted for token in tokens):
            raise AppError(
                "precondition_failed",
                status=412,
                detail="If-Match non corrisponde all'ETag corrente: la risorsa è stata modificata.",
                action="Rileggi la risorsa e riprova con l'ETag aggiornato.",
            )

    def _audit(
        self,
        session: Session,
        *,
        actor: AuthContext,
        action: str,
        target_type: str,
        target_id: str,
        details: dict[str, Any],
    ) -> None:
        AuditRepository(session).append(
            workspace_id=actor.workspace_id,
            actor_type="device",
            actor_id=actor.device_id,
            action=action,
            target_type=target_type,
            target_id=target_id,
            details=details,
        )

    @staticmethod
    def _raise_validation(errors: list[dict[str, Any]], what: str) -> None:
        if errors:
            raise validation_error(
                f"Definizione {what} non valida ({len(errors)} errori).",
                errors=errors[:50],
            )

    @staticmethod
    def _flush_or_conflict(session: Session, name: str, what: str) -> None:
        try:
            session.flush()
        except IntegrityError as exc:
            raise AppError(
                "conflict",
                detail=f"Esiste già un {what} chiamato {name!r}.",
                action="Scegli un nome diverso e riprova.",
            ) from exc

    def _provider_errors(
        self, session: Session, actor: AuthContext, provider_id: str | None
    ) -> list[dict[str, Any]]:
        if provider_id is None:
            return []
        provider = session.get(Provider, provider_id)
        if provider is None or provider.workspace_id != actor.workspace_id:
            return [
                {
                    "field": "provider_id",
                    "message": f"Provider inesistente: {provider_id!r}.",
                    "type": "provider_not_found",
                }
            ]
        return []

    def _get_agent(self, session: Session, actor: AuthContext, agent_id: str) -> Agent:
        row = session.get(Agent, agent_id)
        if row is None or row.workspace_id != actor.workspace_id:
            raise not_found(detail="Profilo agente non trovato.")
        return row

    def _get_team(self, session: Session, actor: AuthContext, team_id: str) -> Team:
        row = session.get(Team, team_id)
        if row is None or row.workspace_id != actor.workspace_id:
            raise not_found(detail="Team non trovato.")
        return row

    def _agent_name_taken(
        self, session: Session, workspace_id: str, name: str, *, exclude_id: str | None = None
    ) -> bool:
        stmt = select(Agent.id).where(Agent.workspace_id == workspace_id, Agent.name == name)
        if exclude_id is not None:
            stmt = stmt.where(Agent.id != exclude_id)
        return session.scalar(stmt) is not None

    def _team_name_taken(
        self, session: Session, workspace_id: str, name: str, *, exclude_id: str | None = None
    ) -> bool:
        stmt = select(Team.id).where(Team.workspace_id == workspace_id, Team.name == name)
        if exclude_id is not None:
            stmt = stmt.where(Team.id != exclude_id)
        return session.scalar(stmt) is not None

    @staticmethod
    def _agent_view(row: Agent) -> dict[str, Any]:
        return {
            "id": row.id,
            "name": row.name,
            "role": row.role,
            "description": row.description,
            "instructions": row.instructions,
            "model": row.model,
            "provider_id": row.provider_id,
            "tools": list(row.tools or []),
            "permissions": dict(row.permissions or {}),
            "budget": dict(row.budget or {}),
            "enabled": bool(row.enabled),
            "version": row.version,
            "created_at": iso_z(row.created_at),
            "updated_at": iso_z(row.updated_at),
            "etag": AgentsTeamsService.etag_for(row.version),
        }

    @staticmethod
    def _member_rows(session: Session, team_id: str) -> list[TeamMember]:
        return list(
            session.scalars(
                select(TeamMember)
                .where(TeamMember.team_id == team_id)
                .order_by(TeamMember.ord.asc(), TeamMember.agent_id.asc())
            )
        )

    @staticmethod
    def _members_by_team(session: Session, team_ids: list[str]) -> dict[str, list[dict[str, Any]]]:
        result: dict[str, list[dict[str, Any]]] = {team_id: [] for team_id in team_ids}
        if not team_ids:
            return result
        rows = session.scalars(
            select(TeamMember)
            .where(TeamMember.team_id.in_(team_ids))
            .order_by(TeamMember.team_id.asc(), TeamMember.ord.asc(), TeamMember.agent_id.asc())
        )
        for member in rows:
            result.setdefault(member.team_id, []).append({"agent_id": member.agent_id, "role": member.role})
        return result

    def _team_view(self, row: Team, members: list[dict[str, Any]]) -> dict[str, Any]:
        return {
            "id": row.id,
            "name": row.name,
            "description": row.description,
            "strategy": row.strategy,
            "coordinator_agent_id": row.coordinator_agent_id,
            "members": members,
            "limits": dict(row.limits or {}),
            "budget": dict(row.budget or {}),
            "enabled": bool(row.enabled),
            "version": row.version,
            "created_at": iso_z(row.created_at),
            "updated_at": iso_z(row.updated_at),
            "etag": self.etag_for(row.version),
        }

    # ---------------------------------------------------------------------
    # Validazioni che richiedono il DB
    # ---------------------------------------------------------------------
    def _member_errors(
        self, session: Session, actor: AuthContext, members: list[dict[str, Any]]
    ) -> list[dict[str, Any]]:
        errors: list[dict[str, Any]] = []
        for index, member in enumerate(members):
            agent_id = str(member.get("agent_id"))
            agent = session.get(Agent, agent_id)
            if agent is None or agent.workspace_id != actor.workspace_id:
                errors.append(
                    {
                        "field": f"members[{index}].agent_id",
                        "message": f"Agente inesistente: {agent_id!r}.",
                        "type": "member_not_found",
                    }
                )
            elif not agent.enabled:
                errors.append(
                    {
                        "field": f"members[{index}].agent_id",
                        "message": f"Agente disabilitato: {agent_id!r}.",
                        "type": "member_disabled",
                    }
                )
        return errors

    def _coordinator_errors(
        self, session: Session, actor: AuthContext, coordinator_agent_id: str
    ) -> list[dict[str, Any]]:
        agent = session.get(Agent, coordinator_agent_id)
        if agent is None or agent.workspace_id != actor.workspace_id:
            return [
                {
                    "field": "coordinator_agent_id",
                    "message": f"Agente coordinatore inesistente: {coordinator_agent_id!r}.",
                    "type": "coordinator_not_found",
                }
            ]
        if not agent.enabled:
            return [
                {
                    "field": "coordinator_agent_id",
                    "message": f"Agente coordinatore disabilitato: {coordinator_agent_id!r}.",
                    "type": "member_disabled",
                }
            ]
        return []

    # =====================================================================
    # Agenti: CRUD
    # =====================================================================
    def list_agents(
        self, session: Session, *, actor: AuthContext, limit: int | None, after: str | None
    ) -> dict[str, Any]:
        page_size = clamp_limit(limit)
        stmt = select(Agent).where(Agent.workspace_id == actor.workspace_id)
        if after:
            cursor_at, cursor_id = decode_cursor(after)
            stmt = stmt.where(
                or_(
                    Agent.created_at < cursor_at,
                    and_(Agent.created_at == cursor_at, Agent.id < cursor_id),
                )
            )
        stmt = stmt.order_by(Agent.created_at.desc(), Agent.id.desc()).limit(page_size + 1)
        rows = list(session.scalars(stmt))
        has_more = len(rows) > page_size
        visible = rows[:page_size]
        next_cursor = encode_cursor(visible[-1].created_at, visible[-1].id) if has_more and visible else None
        return {"items": [self._agent_view(row) for row in visible], "next_cursor": next_cursor}

    def get_agent(self, session: Session, *, actor: AuthContext, agent_id: str) -> dict[str, Any]:
        return self._agent_view(self._get_agent(session, actor, agent_id))

    def create_agent(
        self, session: Session, *, actor: AuthContext, data: Mapping[str, Any]
    ) -> dict[str, Any]:
        normalized, errors = validate_agent_fields(data, partial=False)
        if isinstance(normalized.get("provider_id"), str):
            errors.extend(self._provider_errors(session, actor, normalized["provider_id"]))
        self._raise_validation(errors, "agente")
        name = normalized["name"]
        if self._agent_name_taken(session, actor.workspace_id, name):
            raise AppError(
                "conflict",
                detail=f"Esiste già un profilo agente chiamato {name!r}.",
                action="Scegli un nome diverso e riprova.",
            )
        row = Agent(id=new_id("agt"), workspace_id=actor.workspace_id, version=1, **normalized)
        session.add(row)
        self._flush_or_conflict(session, name, "profilo agente")
        self._audit(
            session,
            actor=actor,
            action="agent.created",
            target_type="agent",
            target_id=row.id,
            details={"name": row.name, "version": row.version},
        )
        return self._agent_view(row)

    def update_agent(
        self,
        session: Session,
        *,
        actor: AuthContext,
        agent_id: str,
        data: Mapping[str, Any],
        if_match: str | None,
    ) -> dict[str, Any]:
        row = self._get_agent(session, actor, agent_id)
        self.check_if_match(row.version, if_match)
        if not data:
            raise validation_error("Nessun campo da aggiornare.")
        normalized, errors = validate_agent_fields(data, partial=True)
        if isinstance(normalized.get("provider_id"), str):
            errors.extend(self._provider_errors(session, actor, normalized["provider_id"]))
        self._raise_validation(errors, "agente")
        if "name" in normalized and self._agent_name_taken(
            session, actor.workspace_id, normalized["name"], exclude_id=row.id
        ):
            raise AppError(
                "conflict",
                detail=f"Esiste già un profilo agente chiamato {normalized['name']!r}.",
                action="Scegli un nome diverso e riprova.",
            )
        fields = sorted(str(key) for key in data)
        for key in (
            "name",
            "role",
            "description",
            "instructions",
            "model",
            "provider_id",
            "tools",
            "enabled",
        ):
            if key in normalized:
                setattr(row, key, normalized[key])
        if "permissions" in normalized:
            row.permissions = _merge_mapping(row.permissions, normalized["permissions"])
        if "budget" in normalized:
            row.budget = _merge_mapping(row.budget, normalized["budget"])
        row.version += 1
        self._flush_or_conflict(session, row.name, "profilo agente")
        self._audit(
            session,
            actor=actor,
            action="agent.updated",
            target_type="agent",
            target_id=row.id,
            details={"fields": fields, "version": row.version},
        )
        return self._agent_view(row)

    def delete_agent(
        self, session: Session, *, actor: AuthContext, agent_id: str, if_match: str | None
    ) -> None:
        row = self._get_agent(session, actor, agent_id)
        self.check_if_match(row.version, if_match)
        team_ids: set[str] = set(
            session.scalars(select(TeamMember.team_id).where(TeamMember.agent_id == row.id))
        )
        team_ids.update(session.scalars(select(Team.id).where(Team.coordinator_agent_id == row.id)))
        if team_ids:
            teams = list(
                session.scalars(select(Team).where(Team.id.in_(team_ids)).order_by(Team.name, Team.id))
            )
            raise AppError(
                "agent_in_use",
                status=409,
                detail=(
                    f"L'agente è referenziato da {len(teams)} team: rimuovilo dai team prima di eliminarlo."
                ),
                action="Aggiorna i team che lo contengono (membri/coordinatore) e riprova.",
                extra={"teams": [{"id": team.id, "name": team.name} for team in teams]},
            )
        name, version = row.name, row.version
        self._audit(
            session,
            actor=actor,
            action="agent.deleted",
            target_type="agent",
            target_id=row.id,
            details={"name": name, "version": version},
        )
        session.delete(row)
        session.flush()

    # =====================================================================
    # Team: CRUD
    # =====================================================================
    def list_teams(
        self, session: Session, *, actor: AuthContext, limit: int | None, after: str | None
    ) -> dict[str, Any]:
        page_size = clamp_limit(limit)
        stmt = select(Team).where(Team.workspace_id == actor.workspace_id)
        if after:
            cursor_at, cursor_id = decode_cursor(after)
            stmt = stmt.where(
                or_(
                    Team.created_at < cursor_at,
                    and_(Team.created_at == cursor_at, Team.id < cursor_id),
                )
            )
        stmt = stmt.order_by(Team.created_at.desc(), Team.id.desc()).limit(page_size + 1)
        rows = list(session.scalars(stmt))
        has_more = len(rows) > page_size
        visible = rows[:page_size]
        members = self._members_by_team(session, [row.id for row in visible])
        next_cursor = encode_cursor(visible[-1].created_at, visible[-1].id) if has_more and visible else None
        return {
            "items": [self._team_view(row, members.get(row.id, [])) for row in visible],
            "next_cursor": next_cursor,
        }

    def get_team(self, session: Session, *, actor: AuthContext, team_id: str) -> dict[str, Any]:
        row = self._get_team(session, actor, team_id)
        return self._team_view(row, self._members_by_team(session, [row.id]).get(row.id, []))

    def create_team(self, session: Session, *, actor: AuthContext, data: Mapping[str, Any]) -> dict[str, Any]:
        normalized, errors = validate_team_fields(data, partial=False)
        members_raw = normalized.get("members")
        members: list[dict[str, Any]] = members_raw if isinstance(members_raw, list) else []
        errors.extend(self._member_errors(session, actor, members))
        coordinator = normalized.get("coordinator_agent_id")
        if coordinator is None and "coordinator_agent_id" not in data:
            # Default del contratto: il membro con ruolo `coordinator`, se unico.
            named = [
                member["agent_id"]
                for member in members
                if isinstance(member.get("role"), str)
                and str(member["role"]).strip().lower() == "coordinator"
            ]
            if len(named) == 1:
                coordinator = named[0]
        if not errors:
            errors.extend(
                validate_team_consistency(
                    members,
                    normalized.get("limits", {}),
                    coordinator if isinstance(coordinator, str) else None,
                )
            )
        self._raise_validation(errors, "team")
        name = normalized["name"]
        if self._team_name_taken(session, actor.workspace_id, name):
            raise AppError(
                "conflict",
                detail=f"Esiste già un team chiamato {name!r}.",
                action="Scegli un nome diverso e riprova.",
            )
        member_list = list(members)
        normalized.pop("members", None)
        normalized["coordinator_agent_id"] = coordinator if isinstance(coordinator, str) else None
        row = Team(id=new_id("team"), workspace_id=actor.workspace_id, version=1, **normalized)
        session.add(row)
        self._flush_or_conflict(session, name, "team")
        for index, member in enumerate(member_list):
            session.add(
                TeamMember(
                    team_id=row.id,
                    agent_id=member["agent_id"],
                    role=member.get("role"),
                    ord=index,
                )
            )
        session.flush()
        self._audit(
            session,
            actor=actor,
            action="team.created",
            target_type="team",
            target_id=row.id,
            details={"name": row.name, "version": row.version},
        )
        return self._team_view(row, self._members_by_team(session, [row.id]).get(row.id, []))

    def update_team(
        self,
        session: Session,
        *,
        actor: AuthContext,
        team_id: str,
        data: Mapping[str, Any],
        if_match: str | None,
    ) -> dict[str, Any]:
        row = self._get_team(session, actor, team_id)
        self.check_if_match(row.version, if_match)
        if not data:
            raise validation_error("Nessun campo da aggiornare.")
        normalized, errors = validate_team_fields(data, partial=True)

        current_members = [
            {"agent_id": member.agent_id, "role": member.role}
            for member in self._member_rows(session, row.id)
        ]
        members_provided = "members" in normalized
        final_members: list[dict[str, Any]] = (
            list(normalized["members"]) if members_provided else current_members
        )
        if members_provided:
            errors.extend(self._member_errors(session, actor, final_members))

        coordinator_provided = "coordinator_agent_id" in normalized
        final_coordinator: str | None = (
            normalized["coordinator_agent_id"] if coordinator_provided else row.coordinator_agent_id
        )
        if coordinator_provided and final_coordinator is not None and not members_provided:
            errors.extend(self._coordinator_errors(session, actor, final_coordinator))

        final_limits = (
            _merge_mapping(row.limits, normalized["limits"])
            if "limits" in normalized
            else dict(row.limits or {})
        )
        if not errors:
            errors.extend(validate_team_consistency(final_members, final_limits, final_coordinator))
        self._raise_validation(errors, "team")
        if "name" in normalized and self._team_name_taken(
            session, actor.workspace_id, normalized["name"], exclude_id=row.id
        ):
            raise AppError(
                "conflict",
                detail=f"Esiste già un team chiamato {normalized['name']!r}.",
                action="Scegli un nome diverso e riprova.",
            )
        fields = sorted(str(key) for key in data)
        for key in ("name", "description", "strategy", "enabled"):
            if key in normalized:
                setattr(row, key, normalized[key])
        if coordinator_provided:
            row.coordinator_agent_id = final_coordinator
        if "limits" in normalized:
            row.limits = final_limits
        if "budget" in normalized:
            row.budget = _merge_mapping(row.budget, normalized["budget"])
        if members_provided:
            session.execute(delete(TeamMember).where(TeamMember.team_id == row.id))
            for index, member in enumerate(final_members):
                session.add(
                    TeamMember(
                        team_id=row.id,
                        agent_id=member["agent_id"],
                        role=member.get("role"),
                        ord=index,
                    )
                )
        row.version += 1
        self._flush_or_conflict(session, row.name, "team")
        self._audit(
            session,
            actor=actor,
            action="team.updated",
            target_type="team",
            target_id=row.id,
            details={"fields": fields, "version": row.version},
        )
        return self._team_view(row, self._members_by_team(session, [row.id]).get(row.id, []))

    def delete_team(
        self, session: Session, *, actor: AuthContext, team_id: str, if_match: str | None
    ) -> None:
        row = self._get_team(session, actor, team_id)
        self.check_if_match(row.version, if_match)
        name, version = row.name, row.version
        session.execute(delete(TeamMember).where(TeamMember.team_id == row.id))
        self._audit(
            session,
            actor=actor,
            action="team.deleted",
            target_type="team",
            target_id=row.id,
            details={"name": name, "version": version},
        )
        session.delete(row)
        session.flush()


__all__ = ["AgentsTeamsService"]
