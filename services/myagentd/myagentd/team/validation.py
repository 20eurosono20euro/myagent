"""Validazione pura delle definizioni agente e team (M-01, parte 1).

Funzioni senza accesso al database: il servizio `AgentsTeamsService` aggiunge i
controlli che richiedono il DB (esistenza/abilitazione dei membri e del
provider, unicità del nome) e trasforma gli errori in `400 validation_error`
con `errors[]` (`field`, `message`, `type`). I codici `type` sono stabili.

Niente segreti nelle definizioni: i campi sono quelli dello schema OpenAPI
(`extra="forbid"` lato Pydantic, più i controlli qui sotto per chiamate dirette)
e i valori stringa vengono scansionati con pattern ad alta confidenza (Bearer,
`sk-...`, chiavi private, `api_key=...`). I segreti dei provider restano nel
vault.

Range coerenti con `docs/api/openapi.yaml` (`TeamLimits`, `Budget`,
`TeamStrategy`, `RiskClass`) e con `docs/research/team-design.md` §1–2:
`max_depth` in v1 deve essere 1, `max_tasks` <= 50, `max_messages` <= 500,
`max_agents` >= numero di membri.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from decimal import Decimal, InvalidOperation
from typing import Any

from myagentd.core.decimals import decimal_str

# Valori enum del contratto (docs/api/openapi.yaml: TeamStrategy, RiskClass).
TEAM_STRATEGIES: tuple[str, ...] = (
    "supervisor",
    "pipeline",
    "fan_out_fan_in",
    "independent_review",
    "consensus",
)
RISK_CLASSES: tuple[str, ...] = ("R0", "R1", "R2", "R3", "R4", "R5", "R6")

# Chiavi ammesse nei payload (le stesse di AgentProfileCreate/Update e
# TeamCreate/Update; Pydantic le rifiuta già con `extra="forbid"`).
AGENT_FIELDS: frozenset[str] = frozenset(
    {
        "name",
        "role",
        "description",
        "instructions",
        "model",
        "provider_id",
        "tools",
        "permissions",
        "budget",
        "enabled",
    }
)
TEAM_FIELDS: frozenset[str] = frozenset(
    {
        "name",
        "description",
        "strategy",
        "coordinator_agent_id",
        "members",
        "limits",
        "budget",
        "enabled",
    }
)
PERMISSION_FIELDS: frozenset[str] = frozenset(
    {"allowed_tools", "denied_tools", "max_risk_class", "egress_allowlist", "can_delegate"}
)
MEMBER_FIELDS: frozenset[str] = frozenset({"agent_id", "role"})

# (minimo, massimo) per i budget: OpenAPI `Budget` + limiti operativi sensati.
BUDGET_INT_RANGES: dict[str, tuple[int, int]] = {
    "max_iterations": (0, 10_000),
    "max_loop_rounds": (1, 100),
    "max_seconds": (1, 7 * 86_400),
    "max_tokens": (0, 10**12),
    "max_concurrency": (1, 64),
    "max_tokens_per_step": (0, 10**9),
    "max_tool_calls": (0, 10**6),
}
# (minimo, massimo) per i limiti team: OpenAPI `TeamLimits` + campi di
# team-design §1 (max_tasks, max_messages, max_coordinator_turns,
# spawn_approval_threshold). `max_depth` è 1 in v1 (nessun team annidato).
LIMIT_INT_RANGES: dict[str, tuple[int, int]] = {
    "max_agents": (1, 100),
    "max_concurrency": (1, 16),
    "max_depth": (1, 1),
    "timeout_seconds": (1, 86_400),
    "max_tasks": (1, 50),
    "max_messages": (1, 500),
    "max_coordinator_turns": (1, 50),
    "spawn_approval_threshold": (0, 1_000),
}

MAX_COST_USD = Decimal("1000000000")
MAX_COST_DECIMALS = 6
MAX_NAME_LENGTH = 100
MAX_ROLE_LENGTH = 100
MAX_DESCRIPTION_LENGTH = 500
MAX_INSTRUCTIONS_LENGTH = 32_000
MAX_MODEL_LENGTH = 200
MAX_PROVIDER_ID_LENGTH = 80
MAX_AGENT_ID_LENGTH = 80
MAX_AGENT_TOOLS = 200
MAX_AGENT_TOOL_LENGTH = 100
MAX_PERMISSION_TOOLS = 200
MAX_EGRESS_RULES = 100
MAX_EGRESS_RULE_LENGTH = 255
MAX_MEMBERS = 50

_COST_RE = re.compile(r"^[0-9]+(\.[0-9]+)?$")
# Pattern ad alta confidenza per segreti incollati per errore in una definizione.
_SECRET_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"(?i)\b(?:Bearer|Basic)\s+[A-Za-z0-9._~+/=-]{8,}"),
    re.compile(r"\b(?:sk|pk|rk|ak)-[A-Za-z0-9_-]{8,}\b"),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    re.compile(
        r"(?i)\b(?:api[_-]?key|token|secret|password|passphrase)\s*[=:]\s*"
        r"[\"']?[A-Za-z0-9_\-./+=]{8,}"
    ),
    re.compile(r"://[^/\s:@]+:[^/\s@]+@"),
)


def _err(errors: list[dict[str, Any]], field: str, message: str, code: str) -> None:
    errors.append({"field": field, "message": message, "type": code})


def contains_secret(text: str) -> bool:
    """True se il testo contiene un pattern riconoscibile di segreto."""

    return any(pattern.search(text) for pattern in _SECRET_PATTERNS)


def _scan_secret(errors: list[dict[str, Any]], field: str, value: object) -> None:
    if isinstance(value, str):
        if contains_secret(value):
            _err(
                errors,
                field or "body",
                "Le definizioni non possono contenere segreti (chiavi/token): usa il vault dei provider.",
                "secret_not_allowed",
            )
    elif isinstance(value, Mapping):
        for key, item in value.items():
            child = f"{field}.{key}" if field else str(key)
            _scan_secret(errors, child, item)
    elif isinstance(value, (list, tuple)):
        for index, item in enumerate(value):
            _scan_secret(errors, f"{field}[{index}]", item)


def _is_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _required_text(errors: list[dict[str, Any]], field: str, value: object, *, max_len: int) -> str | None:
    if value is None:
        _err(errors, field, "campo obbligatorio.", "required")
        return None
    if not isinstance(value, str):
        _err(errors, field, "deve essere una stringa.", "invalid_type")
        return None
    text = value.strip()
    if not text:
        _err(errors, field, "non può essere vuoto.", "invalid_value")
        return None
    if len(text) > max_len:
        _err(errors, field, f"troppo lungo (massimo {max_len} caratteri).", "too_long")
        return None
    return text


def _nullable_text(errors: list[dict[str, Any]], field: str, value: object, *, max_len: int) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        _err(errors, field, "deve essere una stringa o null.", "invalid_type")
        return None
    text = value.strip()
    if not text:
        return None
    if len(text) > max_len:
        _err(errors, field, f"troppo lungo (massimo {max_len} caratteri).", "too_long")
        return None
    return text


def _instructions(errors: list[dict[str, Any]], field: str, value: object) -> str | None:
    if value is None:
        _err(errors, field, "campo obbligatorio.", "required")
        return None
    if not isinstance(value, str):
        _err(errors, field, "deve essere una stringa.", "invalid_type")
        return None
    if len(value) > MAX_INSTRUCTIONS_LENGTH:
        _err(errors, field, f"troppo lungo (massimo {MAX_INSTRUCTIONS_LENGTH} caratteri).", "too_long")
        return None
    return value


def _bool_value(errors: list[dict[str, Any]], field: str, value: object) -> bool | None:
    if not isinstance(value, bool):
        _err(errors, field, "deve essere un booleano.", "invalid_type")
        return None
    return value


def _string_list(
    errors: list[dict[str, Any]],
    field: str,
    value: object,
    *,
    max_items: int,
    item_max: int,
) -> list[str] | None:
    if not isinstance(value, list):
        _err(errors, field, "deve essere una lista di stringhe.", "invalid_type")
        return None
    if len(value) > max_items:
        _err(errors, field, f"troppi elementi (massimo {max_items}).", "too_many")
        return None
    result: list[str] = []
    seen: set[str] = set()
    for index, item in enumerate(value):
        path = f"{field}[{index}]"
        if not isinstance(item, str):
            _err(errors, path, "deve essere una stringa.", "invalid_type")
            continue
        text = item.strip()
        if not text:
            _err(errors, path, "non può essere vuoto.", "invalid_value")
            continue
        if len(text) > item_max:
            _err(errors, path, f"troppo lungo (massimo {item_max} caratteri).", "too_long")
            continue
        if text in seen:
            continue
        seen.add(text)
        result.append(text)
    return result


def _permissions(
    errors: list[dict[str, Any]], field: str, value: object, *, partial: bool
) -> dict[str, Any] | None:
    if not isinstance(value, Mapping):
        _err(errors, field, "deve essere un oggetto.", "invalid_type")
        return None
    result: dict[str, Any] = {}
    for key in value:
        if key not in PERMISSION_FIELDS:
            _err(errors, f"{field}.{key}", "Campo non riconosciuto.", "unknown_field")
    for key in ("allowed_tools", "denied_tools"):
        if key not in value:
            continue
        item = value[key]
        if item is None:
            if partial:
                result[key] = None
            continue
        cleaned = _string_list(
            errors,
            f"{field}.{key}",
            item,
            max_items=MAX_PERMISSION_TOOLS,
            item_max=MAX_AGENT_TOOL_LENGTH,
        )
        if cleaned is not None:
            result[key] = cleaned
    if "max_risk_class" in value:
        item = value["max_risk_class"]
        if item is None:
            if partial:
                result["max_risk_class"] = None
        elif isinstance(item, str) and item in RISK_CLASSES:
            result["max_risk_class"] = item
        else:
            _err(
                errors,
                f"{field}.max_risk_class",
                "Valore non ammesso: usa una classe di rischio da R0 a R6.",
                "invalid_risk_class",
            )
    if "egress_allowlist" in value:
        item = value["egress_allowlist"]
        if item is None:
            if partial:
                result["egress_allowlist"] = None
        else:
            cleaned = _string_list(
                errors,
                f"{field}.egress_allowlist",
                item,
                max_items=MAX_EGRESS_RULES,
                item_max=MAX_EGRESS_RULE_LENGTH,
            )
            if cleaned is not None:
                result["egress_allowlist"] = cleaned
    if "can_delegate" in value:
        item = value["can_delegate"]
        if item is None:
            if partial:
                result["can_delegate"] = None
        elif isinstance(item, bool):
            result["can_delegate"] = item
        else:
            _err(errors, f"{field}.can_delegate", "deve essere un booleano.", "invalid_type")
    return result


def _cost_usd(errors: list[dict[str, Any]], field: str, value: object) -> str | None:
    if not isinstance(value, str):
        _err(errors, field, 'deve essere una stringa decimale (es. "1.08").', "invalid_type")
        return None
    text = value.strip()
    if len(text) > 40 or not _COST_RE.match(text):
        _err(errors, field, 'deve essere una stringa decimale non negativa (es. "1.08").', "invalid_decimal")
        return None
    try:
        dec = Decimal(text)
    except InvalidOperation:
        _err(errors, field, 'deve essere una stringa decimale non negativa (es. "1.08").', "invalid_decimal")
        return None
    if not dec.is_finite() or dec < 0 or dec > MAX_COST_USD:
        _err(errors, field, f"deve essere tra 0 e {MAX_COST_USD}.", "out_of_range")
        return None
    if dec.normalize().as_tuple().exponent < -MAX_COST_DECIMALS:  # type: ignore[operator]
        _err(errors, field, f"al massimo {MAX_COST_DECIMALS} cifre decimali.", "invalid_decimal")
        return None
    return decimal_str(dec)


def _budget(
    errors: list[dict[str, Any]], field: str, value: object, *, partial: bool
) -> dict[str, Any] | None:
    if not isinstance(value, Mapping):
        _err(errors, field, "deve essere un oggetto.", "invalid_type")
        return None
    result: dict[str, Any] = {}
    for key in value:
        if key not in BUDGET_INT_RANGES and key != "max_cost_usd":
            _err(errors, f"{field}.{key}", "Campo non riconosciuto.", "unknown_field")
    for key, (low, high) in BUDGET_INT_RANGES.items():
        if key not in value:
            continue
        item = value[key]
        if item is None:
            if partial:
                result[key] = None
            continue
        if not _is_int(item):
            _err(errors, f"{field}.{key}", "deve essere un intero.", "invalid_type")
            continue
        if item < low or item > high:
            _err(errors, f"{field}.{key}", f"deve essere tra {low} e {high}.", "out_of_range")
            continue
        result[key] = item
    if "max_cost_usd" in value:
        item = value["max_cost_usd"]
        if item is None:
            if partial:
                result["max_cost_usd"] = None
        else:
            cleaned = _cost_usd(errors, f"{field}.max_cost_usd", item)
            if cleaned is not None:
                result["max_cost_usd"] = cleaned
    return result


def _limits(
    errors: list[dict[str, Any]], field: str, value: object, *, partial: bool
) -> dict[str, Any] | None:
    if not isinstance(value, Mapping):
        _err(errors, field, "deve essere un oggetto.", "invalid_type")
        return None
    result: dict[str, Any] = {}
    for key in value:
        if key not in LIMIT_INT_RANGES:
            _err(errors, f"{field}.{key}", "Campo non riconosciuto.", "unknown_field")
    for key, (low, high) in LIMIT_INT_RANGES.items():
        if key not in value:
            continue
        item = value[key]
        if item is None:
            if partial:
                result[key] = None
            continue
        if not _is_int(item):
            _err(errors, f"{field}.{key}", "deve essere un intero.", "invalid_type")
            continue
        if key == "max_depth" and item != 1:
            _err(
                errors,
                f"{field}.max_depth",
                "In v1 max_depth deve essere 1 (nessun team annidato).",
                "max_depth_not_supported",
            )
            continue
        if item < low or item > high:
            _err(errors, f"{field}.{key}", f"deve essere tra {low} e {high}.", "out_of_range")
            continue
        result[key] = item
    return result


def _members(errors: list[dict[str, Any]], field: str, value: object) -> list[dict[str, Any]] | None:
    if not isinstance(value, list):
        _err(errors, field, "deve essere una lista di membri.", "invalid_type")
        return None
    if len(value) > MAX_MEMBERS:
        _err(errors, field, f"troppi membri (massimo {MAX_MEMBERS}).", "too_many")
        return None
    if not value:
        _err(errors, field, "Serve almeno un membro.", "members_required")
        return []
    result: list[dict[str, Any]] = []
    seen: set[str] = set()
    for index, item in enumerate(value):
        path = f"{field}[{index}]"
        if not isinstance(item, Mapping):
            _err(errors, path, "ogni membro deve essere un oggetto {agent_id, role}.", "invalid_type")
            continue
        for key in item:
            if key not in MEMBER_FIELDS:
                _err(errors, f"{path}.{key}", "Campo non riconosciuto.", "unknown_field")
        agent_id = _required_text(
            errors, f"{path}.agent_id", item.get("agent_id"), max_len=MAX_AGENT_ID_LENGTH
        )
        role: str | None = None
        if "role" in item:
            role = _nullable_text(errors, f"{path}.role", item["role"], max_len=MAX_ROLE_LENGTH)
        if agent_id is None:
            continue
        if agent_id in seen:
            _err(
                errors,
                f"{path}.agent_id",
                f"Agente duplicato nel team: {agent_id!r}.",
                "duplicate_member",
            )
            continue
        seen.add(agent_id)
        result.append({"agent_id": agent_id, "role": role})
    return result


def validate_agent_fields(
    data: Mapping[str, Any], *, partial: bool
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Valida i campi di `AgentProfileCreate` (`partial=False`) o `Update`."""

    errors: list[dict[str, Any]] = []
    normalized: dict[str, Any] = {}
    if not isinstance(data, Mapping):
        _err(errors, "body", "Il corpo deve essere un oggetto JSON.", "invalid_type")
        return normalized, errors
    for key in data:
        if key not in AGENT_FIELDS:
            _err(errors, str(key), "Campo non riconosciuto.", "unknown_field")
    _scan_secret(errors, "", {key: value for key, value in data.items() if key in AGENT_FIELDS})

    if not partial:
        for required in ("name", "role", "instructions"):
            if required not in data:
                _err(errors, required, "campo obbligatorio.", "required")
    if "name" in data:
        name = _required_text(errors, "name", data["name"], max_len=MAX_NAME_LENGTH)
        if name is not None:
            normalized["name"] = name
    if "role" in data:
        role = _required_text(errors, "role", data["role"], max_len=MAX_ROLE_LENGTH)
        if role is not None:
            normalized["role"] = role
    if "description" in data:
        normalized["description"] = _nullable_text(
            errors, "description", data["description"], max_len=MAX_DESCRIPTION_LENGTH
        )
    if "instructions" in data:
        instructions = _instructions(errors, "instructions", data["instructions"])
        if instructions is not None:
            normalized["instructions"] = instructions
    if "model" in data:
        normalized["model"] = _nullable_text(errors, "model", data["model"], max_len=MAX_MODEL_LENGTH)
    if "provider_id" in data:
        normalized["provider_id"] = _nullable_text(
            errors, "provider_id", data["provider_id"], max_len=MAX_PROVIDER_ID_LENGTH
        )
    if "tools" in data:
        tools = _string_list(
            errors,
            "tools",
            data["tools"],
            max_items=MAX_AGENT_TOOLS,
            item_max=MAX_AGENT_TOOL_LENGTH,
        )
        if tools is not None:
            normalized["tools"] = tools
    if "permissions" in data:
        permissions = _permissions(errors, "permissions", data["permissions"], partial=partial)
        if permissions is not None:
            normalized["permissions"] = permissions
    if "budget" in data:
        budget = _budget(errors, "budget", data["budget"], partial=partial)
        if budget is not None:
            normalized["budget"] = budget
    if "enabled" in data:
        enabled = _bool_value(errors, "enabled", data["enabled"])
        if enabled is not None:
            normalized["enabled"] = enabled
    if not partial:
        normalized.setdefault("description", None)
        normalized.setdefault("model", None)
        normalized.setdefault("provider_id", None)
        normalized.setdefault("tools", [])
        normalized.setdefault("permissions", {})
        normalized.setdefault("budget", {})
        normalized.setdefault("enabled", True)
    return normalized, errors


def validate_team_fields(
    data: Mapping[str, Any], *, partial: bool
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Valida i campi di `TeamCreate` (`partial=False`) o `Update`."""

    errors: list[dict[str, Any]] = []
    normalized: dict[str, Any] = {}
    if not isinstance(data, Mapping):
        _err(errors, "body", "Il corpo deve essere un oggetto JSON.", "invalid_type")
        return normalized, errors
    for key in data:
        if key not in TEAM_FIELDS:
            _err(errors, str(key), "Campo non riconosciuto.", "unknown_field")
    _scan_secret(errors, "", {key: value for key, value in data.items() if key in TEAM_FIELDS})

    if not partial:
        for required in ("name", "members"):
            if required not in data:
                _err(errors, required, "campo obbligatorio.", "required")
    if "name" in data:
        name = _required_text(errors, "name", data["name"], max_len=MAX_NAME_LENGTH)
        if name is not None:
            normalized["name"] = name
    if "description" in data:
        normalized["description"] = _nullable_text(
            errors, "description", data["description"], max_len=MAX_DESCRIPTION_LENGTH
        )
    if "strategy" in data:
        strategy = data["strategy"]
        if strategy is None:
            _err(errors, "strategy", "campo obbligatorio o non nullo.", "invalid_value")
        elif not isinstance(strategy, str) or strategy not in TEAM_STRATEGIES:
            _err(
                errors,
                "strategy",
                "Strategia non ammessa. Valori: " + ", ".join(TEAM_STRATEGIES) + ".",
                "invalid_strategy",
            )
        else:
            normalized["strategy"] = strategy
    if "coordinator_agent_id" in data:
        normalized["coordinator_agent_id"] = _nullable_text(
            errors,
            "coordinator_agent_id",
            data["coordinator_agent_id"],
            max_len=MAX_AGENT_ID_LENGTH,
        )
    if "members" in data:
        members = _members(errors, "members", data["members"])
        if members is not None:
            normalized["members"] = members
    if "limits" in data:
        limits = _limits(errors, "limits", data["limits"], partial=partial)
        if limits is not None:
            normalized["limits"] = limits
    if "budget" in data:
        budget = _budget(errors, "budget", data["budget"], partial=partial)
        if budget is not None:
            normalized["budget"] = budget
    if "enabled" in data:
        enabled = _bool_value(errors, "enabled", data["enabled"])
        if enabled is not None:
            normalized["enabled"] = enabled
    if not partial:
        normalized.setdefault("description", None)
        normalized.setdefault("strategy", "supervisor")
        normalized.setdefault("coordinator_agent_id", None)
        normalized.setdefault("members", [])
        normalized.setdefault("limits", {})
        normalized.setdefault("budget", {})
        normalized.setdefault("enabled", True)
    return normalized, errors


def validate_team_consistency(
    members: list[dict[str, Any]],
    limits: Mapping[str, Any],
    coordinator_agent_id: str | None,
) -> list[dict[str, Any]]:
    """Regole che legano membri, limiti e coordinatore (stato risultante)."""

    errors: list[dict[str, Any]] = []
    ids = [str(member.get("agent_id")) for member in members]
    if not ids:
        _err(errors, "members", "Serve almeno un membro.", "members_required")
    if len(ids) != len(set(ids)):
        _err(errors, "members", "Agenti duplicati nel team.", "duplicate_member")
    max_agents = limits.get("max_agents")
    if isinstance(max_agents, int) and not isinstance(max_agents, bool) and len(ids) > max_agents:
        _err(
            errors,
            "limits.max_agents",
            f"max_agents ({max_agents}) non può essere inferiore al numero di membri ({len(ids)}).",
            "max_agents_below_members",
        )
    if coordinator_agent_id is not None and coordinator_agent_id not in ids:
        _err(
            errors,
            "coordinator_agent_id",
            "Il coordinatore deve essere tra i membri del team.",
            "coordinator_not_member",
        )
    return errors


__all__ = [
    "AGENT_FIELDS",
    "BUDGET_INT_RANGES",
    "LIMIT_INT_RANGES",
    "PERMISSION_FIELDS",
    "RISK_CLASSES",
    "TEAM_FIELDS",
    "TEAM_STRATEGIES",
    "contains_secret",
    "validate_agent_fields",
    "validate_team_consistency",
    "validate_team_fields",
]
