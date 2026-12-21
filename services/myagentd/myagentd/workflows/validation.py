"""Validazione schema e semantica delle definizioni workflow (WF-01, E-06 parte 1).

Schema v1 (dichiarato, non ancora eseguito dal motore):

```yaml
name: Revisione settimanale        # opzionale
description: ...                    # opzionale
nodes:
  - id: start
    type: start
    next: plan
  - id: plan
    type: agent
    config: {goal: "..."}
    next: review
  - id: review
    type: approval
    next: done
  - id: done
    type: end
```

Tipi supportati in v1: `start`, `end`, `agent`, `tool`, `approval`, `condition`
(`condition` usa `on_true`/`on_false`). I nodi previsti dal contratto ma non
ancora eseguibili (`team`, `parallel`, `loop`, `subworkflow`) sono rifiutati con
un errore esplicito: non si salva un workflow che non può girare. Il grafo deve
essere aciclico (DAG) in questa fase; `loop` limitato arriverà con il motore.
"""

from __future__ import annotations

from collections import deque
from collections.abc import Mapping
from typing import Any

import yaml

from myagentd.core.logging import iso_z, utc_now

SUPPORTED_NODE_TYPES: frozenset[str] = frozenset({"start", "end", "agent", "tool", "approval", "condition"})
DECLARED_BUT_LATER: frozenset[str] = frozenset({"team", "parallel", "loop", "subworkflow"})
NODE_KEYS: frozenset[str] = frozenset(
    {"id", "type", "name", "description", "config", "next", "on_true", "on_false"}
)
ROOT_KEYS: frozenset[str] = frozenset({"name", "description", "nodes", "version"})
MAX_YAML_BYTES = 64 * 1024
MAX_NODES = 100
MAX_EDGES = 300
_ID_CHARS = set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-")


def _issue(path: str, code: str, message: str, *, severity: str = "error") -> dict[str, Any]:
    return {"path": path, "code": code, "message": message, "severity": severity}


def _report(errors: list[dict[str, Any]], warnings: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "valid": not errors,
        "errors": errors,
        "warnings": warnings,
        "checked_at": iso_z(utc_now()),
    }


def _yaml_issue(exc: yaml.YAMLError) -> dict[str, Any]:
    mark = getattr(exc, "problem_mark", None)
    line = int(mark.line) + 1 if mark is not None else None
    column = int(mark.column) + 1 if mark is not None else None
    issue: dict[str, Any] = {
        "path": "/",
        "code": "yaml_parse_error",
        "message": "YAML non valido: correggi la sintassi.",
        "severity": "error",
    }
    if line is not None:
        issue["line"] = line
    if column is not None:
        issue["column"] = column
    return issue


def _edge_targets(node: Mapping[str, Any], node_type: str) -> list[tuple[str, str]]:
    """Coppie `(target, campo)`; `campo` è la chiave YAML che ha prodotto l'arco."""

    targets: list[tuple[str, str]] = []
    if node_type == "condition":
        for key in ("on_true", "on_false"):
            value = node.get(key)
            if isinstance(value, str) and value:
                targets.append((value, key))
        return targets
    raw = node.get("next")
    if isinstance(raw, str) and raw:
        targets.append((raw, "next"))
    elif isinstance(raw, list):
        targets.extend((item, "next") for item in raw if isinstance(item, str) and item)
    return targets


def validate_workflow_yaml(text: str) -> dict[str, Any]:
    """Valida una definizione YAML e ritorna un `WorkflowValidationReport`."""

    errors: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []
    if not isinstance(text, str) or not text.strip():
        errors.append(_issue("/", "yaml_empty", "La definizione YAML è vuota."))
        return _report(errors, warnings)
    if len(text.encode("utf-8")) > MAX_YAML_BYTES:
        errors.append(
            _issue("/", "yaml_too_large", f"Definizione troppo grande (massimo {MAX_YAML_BYTES} byte).")
        )
        return _report(errors, warnings)
    try:
        document = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        errors.append(_yaml_issue(exc))
        return _report(errors, warnings)
    if not isinstance(document, dict):
        errors.append(_issue("/", "invalid_root", "La radice del workflow deve essere una mappa YAML."))
        return _report(errors, warnings)
    unknown_root = sorted(set(document) - ROOT_KEYS, key=str)
    if unknown_root:
        errors.append(
            _issue(
                "/",
                "unknown_root_key",
                "Chiavi di primo livello non riconosciute: " + ", ".join(str(k) for k in unknown_root) + ".",
            )
        )
    for key in ("name", "description"):
        if key in document and not isinstance(document[key], str):
            errors.append(_issue(f"/{key}", "invalid_type", f"`{key}` deve essere una stringa."))
    if "version" in document and (
        isinstance(document["version"], bool) or not isinstance(document["version"], int)
    ):
        errors.append(_issue("/version", "invalid_type", "`version` deve essere un intero."))
    nodes_raw = document.get("nodes")
    if not isinstance(nodes_raw, list) or not nodes_raw:
        errors.append(_issue("/nodes", "nodes_required", "`nodes` deve essere una lista non vuota di nodi."))
        return _report(errors, warnings)
    if len(nodes_raw) > MAX_NODES:
        errors.append(_issue("/nodes", "too_many_nodes", f"Massimo {MAX_NODES} nodi per workflow."))
        return _report(errors, warnings)

    nodes: dict[str, Mapping[str, Any]] = {}
    node_positions: dict[str, int] = {}
    types: dict[str, str] = {}
    start_ids: list[str] = []
    end_ids: list[str] = []
    for index, raw_node in enumerate(nodes_raw):
        path = f"/nodes/{index}"
        if not isinstance(raw_node, dict):
            errors.append(_issue(path, "invalid_node", "Ogni nodo deve essere una mappa con `id` e `type`."))
            continue
        unknown = sorted(set(raw_node) - NODE_KEYS, key=str)
        if unknown:
            errors.append(
                _issue(
                    path,
                    "unknown_node_key",
                    "Chiavi non riconosciute nel nodo: " + ", ".join(str(k) for k in unknown) + ".",
                )
            )
        node_id = raw_node.get("id")
        node_type = raw_node.get("type")
        if (
            not isinstance(node_id, str)
            or not node_id
            or len(node_id) > 64
            or any(ch not in _ID_CHARS for ch in node_id)
        ):
            errors.append(
                _issue(
                    f"{path}/id",
                    "invalid_id",
                    "`id` deve essere una stringa di 1-64 caratteri (lettere, cifre, `_`, `-`).",
                )
            )
            continue
        if node_id in nodes:
            errors.append(_issue(f"{path}/id", "duplicate_id", f"Nodo duplicato: {node_id!r}."))
            continue
        if not isinstance(node_type, str):
            errors.append(_issue(f"{path}/type", "invalid_type", "`type` obbligatorio e stringa."))
            continue
        if node_type in DECLARED_BUT_LATER:
            errors.append(
                _issue(
                    f"{path}/type",
                    "unsupported_node_type",
                    f"Tipo di nodo {node_type!r} previsto dal contratto ma non ancora eseguibile in v1.",
                )
            )
        elif node_type not in SUPPORTED_NODE_TYPES:
            errors.append(
                _issue(f"{path}/type", "unknown_node_type", f"Tipo di nodo sconosciuto: {node_type!r}.")
            )
        if "config" in raw_node and not isinstance(raw_node["config"], dict):
            errors.append(_issue(f"{path}/config", "invalid_config", "`config` deve essere una mappa."))
        for key in ("name", "description"):
            if key in raw_node and not isinstance(raw_node[key], str):
                errors.append(_issue(f"{path}/{key}", "invalid_type", f"`{key}` deve essere una stringa."))
        nodes[node_id] = raw_node
        node_positions[node_id] = index
        types[node_id] = node_type
        if node_type == "start":
            start_ids.append(node_id)
        if node_type == "end":
            end_ids.append(node_id)

    if len(start_ids) != 1:
        errors.append(
            _issue("/nodes", "start_count", f"Serve esattamente un nodo `start` (trovati {len(start_ids)}).")
        )
    if not end_ids:
        errors.append(_issue("/nodes", "end_required", "Serve almeno un nodo `end`."))

    adjacency: dict[str, list[str]] = {node_id: [] for node_id in nodes}
    edge_count = 0
    for node_id, node in nodes.items():
        node_type = types[node_id]
        path = f"/nodes/{node_positions[node_id]}"
        raw_next = node.get("next")
        if node_type == "end":
            if "on_true" in node or "on_false" in node:
                errors.append(
                    _issue(
                        path,
                        "unexpected_branch",
                        "Solo i nodi `condition` possono usare `on_true`/`on_false`.",
                    )
                )
            if raw_next not in (None, [], ""):
                errors.append(_issue(f"{path}/next", "end_has_next", "Un nodo `end` non può avere `next`."))
            continue
        if node_type == "condition":
            if raw_next is not None:
                errors.append(
                    _issue(
                        f"{path}/next",
                        "condition_uses_branches",
                        "Un nodo `condition` usa `on_true` e `on_false`, non `next`.",
                    )
                )
            for branch in ("on_true", "on_false"):
                target = node.get(branch)
                if not isinstance(target, str) or not target:
                    errors.append(
                        _issue(
                            f"{path}/{branch}",
                            "branch_required",
                            f"Un nodo `condition` richiede `{branch}` (id di un nodo).",
                        )
                    )
        else:
            if "on_true" in node or "on_false" in node:
                errors.append(
                    _issue(
                        f"{path}",
                        "unexpected_branch",
                        "Solo i nodi `condition` possono usare `on_true`/`on_false`.",
                    )
                )
            if raw_next is None:
                errors.append(
                    _issue(
                        f"{path}/next",
                        "next_required",
                        "Un nodo diverso da `end` deve avere `next` (id o lista di id).",
                    )
                )
            elif not isinstance(raw_next, (str, list)):
                errors.append(
                    _issue(f"{path}/next", "invalid_next", "`next` deve essere un id o una lista di id.")
                )
            elif isinstance(raw_next, list) and (
                not raw_next or any(not isinstance(item, str) or not item for item in raw_next)
            ):
                errors.append(
                    _issue(f"{path}/next", "invalid_next", "`next` deve essere una lista non vuota di id.")
                )
        seen_targets: set[str] = set()
        for target, field in _edge_targets(node, node_type):
            target_path = f"{path}/{field}"
            if target == node_id:
                errors.append(
                    _issue(target_path, "self_loop", f"Il nodo {node_id!r} non può puntare a sé stesso.")
                )
                continue
            if target not in nodes:
                errors.append(
                    _issue(
                        target_path,
                        "unknown_target",
                        f"Il nodo {node_id!r} punta a {target!r}, che non esiste.",
                    )
                )
                continue
            if target in seen_targets:
                errors.append(
                    _issue(
                        target_path,
                        "duplicate_edge",
                        f"Arco duplicato {node_id!r} → {target!r}.",
                    )
                )
                continue
            seen_targets.add(target)
            adjacency[node_id].append(target)
            edge_count += 1
    if edge_count > MAX_EDGES:
        errors.append(_issue("/nodes", "too_many_edges", f"Massimo {MAX_EDGES} archi per workflow."))
    if errors:
        return _report(errors, warnings)

    # Cicli (DAG): Kahn.
    indegree = {node_id: 0 for node_id in nodes}
    for targets in adjacency.values():
        for target in targets:
            indegree[target] += 1
    queue = deque(sorted(node_id for node_id, degree in indegree.items() if degree == 0))
    visited: set[str] = set()
    while queue:
        current = queue.popleft()
        visited.add(current)
        for target in adjacency[current]:
            indegree[target] -= 1
            if indegree[target] == 0:
                queue.append(target)
    if len(visited) != len(nodes):
        cycle_nodes = sorted(node_id for node_id in nodes if node_id not in visited)
        errors.append(
            _issue(
                "/nodes",
                "cycle_detected",
                "Il workflow contiene un ciclo (in v1 serve un DAG): " + ", ".join(cycle_nodes) + ".",
            )
        )

    # Raggiungibilità dal nodo start.
    start_id = start_ids[0]
    reachable: set[str] = set()
    stack = [start_id]
    while stack:
        current = stack.pop()
        if current in reachable:
            continue
        reachable.add(current)
        stack.extend(adjacency.get(current, []))
    for node_id in nodes:
        if node_id not in reachable:
            warnings.append(
                _issue(
                    f"/nodes/{node_positions[node_id]}",
                    "unreachable_node",
                    f"Il nodo {node_id!r} non è raggiungibile dal nodo `start`.",
                    severity="warning",
                )
            )
    for end_id in end_ids:
        if end_id not in reachable:
            warnings.append(
                _issue(
                    f"/nodes/{node_positions[end_id]}",
                    "unreachable_end",
                    f"Il nodo `end` {end_id!r} non è raggiungibile dal nodo `start`.",
                    severity="warning",
                )
            )
    return _report(errors, warnings)


__all__ = ["SUPPORTED_NODE_TYPES", "validate_workflow_yaml"]
