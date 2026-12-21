"""Modalità di permesso del run (read-only, workspace-write, danger-full-access, auto-review).

Ogni modalità lega **sandbox** e **approval policy** in un'unica scelta, come i
preset di DeepSeek Harness:

- `read-only`: nessuna scrittura; `shell.exec` in sandbox con root progetto e
  `/tmp` in sola lettura; R1 negato, R2 ask solo con sandbox disponibile,
  R3 ask, R4–R6 negati.
- `workspace-write` (default): sandbox bubblewrap con root progetto in
  scrittura se disponibile; matrice `assisted` (R0/R1 allow, R2 ask,
  R3 solo host in allowlist, R4–R6 ask).
- `danger-full-access`: nessuna sandbox; R0–R3 allow (R3 senza allowlist,
  `http.fetch` mantiene l'anti-SSRF); R4–R6 negati; approval `never` (un ask
  del decisore diventa deny deterministico, nessun `Approval`).
- `auto-review`: nessuna sandbox; R0 allow; R1–R3 allow deterministico ma
  rivisto dal revisore prima dell'esecuzione; R4/R5 ask umano; R6 negato;
  approval `ask`.
- `custom`: **derivato**, non selezionabile: run legacy con `autonomy`
  `manual`/`autonomous` (e run subagente) usano la logica autonomy attuale.

La modalità è un input alla policy, non un prompt, e non può essere cambiata
dal modello.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


class PermissionMode:
    READ_ONLY = "read-only"
    WORKSPACE_WRITE = "workspace-write"
    DANGER_FULL_ACCESS = "danger-full-access"
    AUTO_REVIEW = "auto-review"
    CUSTOM = "custom"


SELECTABLE_PERMISSION_MODES: tuple[str, ...] = (
    PermissionMode.READ_ONLY,
    PermissionMode.WORKSPACE_WRITE,
    PermissionMode.DANGER_FULL_ACCESS,
    PermissionMode.AUTO_REVIEW,
)
ALL_PERMISSION_MODES: tuple[str, ...] = (*SELECTABLE_PERMISSION_MODES, PermissionMode.CUSTOM)
DEFAULT_PERMISSION_MODE = PermissionMode.WORKSPACE_WRITE
PERMISSION_MODE_ALIASES: dict[str, str] = {"auto": PermissionMode.AUTO_REVIEW}

# Etichette italiane per prompt/API (docs/research/myagent-permission-modes-design.md §1).
PERMISSION_MODE_LABELS: dict[str, str] = {
    PermissionMode.READ_ONLY: "Sola lettura",
    PermissionMode.WORKSPACE_WRITE: "Scrittura nel progetto",
    PermissionMode.DANGER_FULL_ACCESS: "Accesso completo",
    PermissionMode.AUTO_REVIEW: "Revisione automatica",
    PermissionMode.CUSTOM: "Personalizzata",
}

# Automonia derivata per compatibilità quando si fornisce solo `permission_mode`.
MODE_TO_AUTONOMY: dict[str, str] = {
    PermissionMode.READ_ONLY: "assisted",
    PermissionMode.WORKSPACE_WRITE: "assisted",
    PermissionMode.DANGER_FULL_ACCESS: "autonomous",
    PermissionMode.AUTO_REVIEW: "assisted",
}


@dataclass(frozen=True, slots=True)
class PermissionModeSpec:
    """Specifica di una modalità: sandbox, approval policy e revisione."""

    id: str
    label: str
    # "read-only" | "workspace-write" | "none" (nessuna sandbox) | "legacy" (autonomy)
    sandbox: str
    # "ask" | "never"
    approval: str
    # True se le chiamate con effetti (R1–R3) passano dal revisore automatico.
    review: bool
    selectable: bool


_MODE_SPECS: dict[str, PermissionModeSpec] = {
    PermissionMode.READ_ONLY: PermissionModeSpec(
        id=PermissionMode.READ_ONLY,
        label=PERMISSION_MODE_LABELS[PermissionMode.READ_ONLY],
        sandbox="read-only",
        approval="ask",
        review=False,
        selectable=True,
    ),
    PermissionMode.WORKSPACE_WRITE: PermissionModeSpec(
        id=PermissionMode.WORKSPACE_WRITE,
        label=PERMISSION_MODE_LABELS[PermissionMode.WORKSPACE_WRITE],
        sandbox="workspace-write",
        approval="ask",
        review=False,
        selectable=True,
    ),
    PermissionMode.DANGER_FULL_ACCESS: PermissionModeSpec(
        id=PermissionMode.DANGER_FULL_ACCESS,
        label=PERMISSION_MODE_LABELS[PermissionMode.DANGER_FULL_ACCESS],
        sandbox="none",
        approval="never",
        review=False,
        selectable=True,
    ),
    PermissionMode.AUTO_REVIEW: PermissionModeSpec(
        id=PermissionMode.AUTO_REVIEW,
        label=PERMISSION_MODE_LABELS[PermissionMode.AUTO_REVIEW],
        sandbox="none",
        approval="ask",
        review=True,
        selectable=True,
    ),
    PermissionMode.CUSTOM: PermissionModeSpec(
        id=PermissionMode.CUSTOM,
        label=PERMISSION_MODE_LABELS[PermissionMode.CUSTOM],
        sandbox="legacy",
        approval="ask",
        review=False,
        selectable=False,
    ),
}


def normalize_permission_mode(value: object, *, default: str = DEFAULT_PERMISSION_MODE) -> str:
    """Normalizza un id di modalità selezionabile (alias `auto` → `auto-review`).

    `custom` e i valori ignoti sono rifiutati con `ValueError`: `custom` è solo
    derivato e non può essere richiesto né usato come default.
    """

    candidate = str(default) if value is None else str(value)
    candidate = candidate.strip().lower()
    candidate = PERMISSION_MODE_ALIASES.get(candidate, candidate)
    if candidate == PermissionMode.CUSTOM or candidate not in SELECTABLE_PERMISSION_MODES:
        allowed = ", ".join(SELECTABLE_PERMISSION_MODES)
        raise ValueError(f"modalità di permesso non valida: {value!r} (ammesse: {allowed}; alias: auto)")
    return candidate


def permission_mode_spec(mode: str) -> PermissionModeSpec:
    key = str(mode or "").strip().lower()
    key = PERMISSION_MODE_ALIASES.get(key, key)
    return _MODE_SPECS.get(key, _MODE_SPECS[PermissionMode.CUSTOM])


def is_selectable_permission_mode(value: object) -> bool:
    try:
        normalize_permission_mode(value)
    except ValueError:
        return False
    return True


def autonomy_for_mode(mode: str) -> str:
    """Autonomia di compatibilità derivata dalla modalità (solo prompt/retry)."""

    key = PERMISSION_MODE_ALIASES.get(str(mode or "").strip().lower(), str(mode or "").strip().lower())
    return MODE_TO_AUTONOMY.get(key, "assisted")


def effective_permission_mode(run: Any) -> str:
    """Modalità efficace di un run: salvata se presente, altrimenti derivata da `autonomy`."""

    stored = getattr(run, "permission_mode", None)
    if isinstance(stored, str) and stored.strip():
        key = stored.strip().lower()
        key = PERMISSION_MODE_ALIASES.get(key, key)
        if key in SELECTABLE_PERMISSION_MODES:
            return key
        return PermissionMode.CUSTOM
    autonomy = str(getattr(run, "autonomy", "") or "assisted").strip().lower()
    if autonomy == "assisted":
        return PermissionMode.WORKSPACE_WRITE
    return PermissionMode.CUSTOM


def approval_policy_for(mode: str) -> str:
    """Approval policy della modalità: `never` solo per `danger-full-access`."""

    return permission_mode_spec(mode).approval


__all__ = [
    "ALL_PERMISSION_MODES",
    "DEFAULT_PERMISSION_MODE",
    "MODE_TO_AUTONOMY",
    "PERMISSION_MODE_ALIASES",
    "PERMISSION_MODE_LABELS",
    "SELECTABLE_PERMISSION_MODES",
    "PermissionMode",
    "PermissionModeSpec",
    "approval_policy_for",
    "autonomy_for_mode",
    "effective_permission_mode",
    "is_selectable_permission_mode",
    "normalize_permission_mode",
    "permission_mode_spec",
]
