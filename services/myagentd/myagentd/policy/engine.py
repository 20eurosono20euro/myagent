"""Policy engine del harness: decisione allow/ask/deny e hash delle approvazioni.

Regole (docs/03-security.md §6.1–6.3, chieste dal prompt):

- `R0 read`: consentito in tutti i profili;
- `R1 local_write`: allow in Assistita/Autonoma entro lo scope del progetto;
  ask in Manuale;
- `R2 execute`: ask in Manuale/Assistita; in Autonoma allow **solo** se la
  sandbox è attiva e l'eseguibile (`argv[0]`, basename) è in allowlist; in tutti
  gli altri casi ask (fail-safe: senza sandbox niente auto-concessione);
- `R3 network`: ask (nessuna allowlist di domini in questa fase);
- `R4 sensitive`, `R5 destructive`, `R6 system`: ask (mai auto-approvazione; R5
  chiederà approvazione rafforzata, R6 è solo listener admin e non è esposto
  come tool al modello in questa fase).

La modalità di autonomia è un input alla policy, non un prompt e non può essere
cambiata dal modello. Un'approvazione è legata all'hash SHA-256 degli argomenti
canonicalizzati: cambiare gli argomenti invalida l'approvazione.

Con `permission_mode` valorizzato (modalità di permesso del run, vedi
`myagentd.policy.modes`) la tabella è quella della modalità; con `None` o
`custom` resta la tabella legacy su `autonomy`.
"""

from __future__ import annotations

import hashlib
import json
import os
from collections.abc import Iterable, Mapping
from enum import StrEnum
from typing import Any

from myagentd.core.netguard import host_in_allowlist
from myagentd.policy.modes import PermissionMode
from myagentd.tools.registry import RiskClass, ToolSpec


class Decision(StrEnum):
    ALLOW = "allow"
    ASK = "ask"
    DENY = "deny"


class Autonomy(StrEnum):
    MANUAL = "manual"
    ASSISTED = "assisted"
    AUTONOMOUS = "autonomous"


AUTONOMY_VALUES: tuple[str, ...] = ("manual", "assisted", "autonomous")


def normalize_autonomy(value: object, *, default: str = "assisted") -> str:
    candidate = str(value or default).strip().lower()
    if candidate not in AUTONOMY_VALUES:
        raise ValueError(f"autonomia non valida: {value!r} (ammesse: {', '.join(AUTONOMY_VALUES)})")
    return candidate


def canonical_arguments(args: Mapping[str, Any]) -> str:
    """Serializzazione canonica (chiavi ordinate, niente spazi) per l'hash."""

    return json.dumps(args, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def approval_hash(args: Mapping[str, Any]) -> str:
    """Hash SHA-256 degli argomenti canonicalizzati (`sha256:<hex>`)."""

    return "sha256:" + hashlib.sha256(canonical_arguments(args).encode("utf-8")).hexdigest()


def _url_host(url: object) -> str | None:
    if not isinstance(url, str) or not url.strip():
        return None
    try:
        from urllib.parse import urlsplit

        host = urlsplit(url.strip()).hostname
    except ValueError:
        return None
    if not host:
        return None
    return host.lower().rstrip(".")


class PolicyEngine:
    def decide(
        self,
        risk: RiskClass,
        autonomy: str,
        *,
        tool_name: str | None = None,
        arguments: Mapping[str, Any] | None = None,
        sandbox_available: bool = False,
        allowlist: Iterable[str] = (),
        network_allowlist: Iterable[str] = (),
        permission_mode: str | None = None,
    ) -> Decision:
        mode_id = str(permission_mode).strip().lower() if permission_mode else None
        if mode_id == "auto":
            mode_id = PermissionMode.AUTO_REVIEW
        if mode_id in (
            PermissionMode.READ_ONLY,
            PermissionMode.WORKSPACE_WRITE,
            PermissionMode.DANGER_FULL_ACCESS,
            PermissionMode.AUTO_REVIEW,
        ):
            return self._decide_mode(
                mode_id,
                risk,
                tool_name=tool_name,
                arguments=arguments,
                sandbox_available=sandbox_available,
                network_allowlist=network_allowlist,
            )
        return self._decide_legacy(
            risk,
            autonomy,
            tool_name=tool_name,
            arguments=arguments,
            sandbox_available=sandbox_available,
            allowlist=allowlist,
            network_allowlist=network_allowlist,
        )

    def _decide_mode(
        self,
        permission_mode: str,
        risk: RiskClass,
        *,
        tool_name: str | None,
        arguments: Mapping[str, Any] | None,
        sandbox_available: bool,
        network_allowlist: Iterable[str],
    ) -> Decision:
        if permission_mode == PermissionMode.READ_ONLY:
            if risk is RiskClass.R0_READ:
                return Decision.ALLOW
            if risk is RiskClass.R1_LOCAL_WRITE:
                return Decision.DENY
            if risk is RiskClass.R2_EXECUTE:
                # Ask solo se la sandbox read-only è disponibile: senza sandbox
                # l'esecuzione non può essere confinata → deny.
                return Decision.ASK if sandbox_available else Decision.DENY
            if risk is RiskClass.R3_NETWORK:
                return Decision.ASK
            return Decision.DENY
        if permission_mode == PermissionMode.WORKSPACE_WRITE:
            if risk is RiskClass.R0_READ:
                return Decision.ALLOW
            if risk is RiskClass.R1_LOCAL_WRITE:
                return Decision.ALLOW
            if risk is RiskClass.R2_EXECUTE:
                return Decision.ASK
            if risk is RiskClass.R3_NETWORK:
                if tool_name == "http.fetch":
                    host = _url_host(arguments.get("url") if isinstance(arguments, Mapping) else None)
                    if host and host_in_allowlist(host, network_allowlist):
                        return Decision.ALLOW
                return Decision.ASK
            return Decision.ASK
        if permission_mode == PermissionMode.DANGER_FULL_ACCESS:
            # R3 senza allowlist (http.fetch mantiene il proprio anti-SSRF);
            # R4–R6 restano negati (mai auto-approvazione di sensibile/distruttivo).
            if risk in (
                RiskClass.R0_READ,
                RiskClass.R1_LOCAL_WRITE,
                RiskClass.R2_EXECUTE,
                RiskClass.R3_NETWORK,
            ):
                return Decision.ALLOW
            return Decision.DENY
        if permission_mode == PermissionMode.AUTO_REVIEW:
            # R1–R3: allow deterministico, ma il runtime interroga il revisore
            # prima di eseguire. R4/R5 restano domande umane; R6 negato.
            if risk in (
                RiskClass.R0_READ,
                RiskClass.R1_LOCAL_WRITE,
                RiskClass.R2_EXECUTE,
                RiskClass.R3_NETWORK,
            ):
                return Decision.ALLOW
            if risk in (RiskClass.R4_SENSITIVE, RiskClass.R5_DESTRUCTIVE):
                return Decision.ASK
            return Decision.DENY
        return Decision.DENY

    def _decide_legacy(
        self,
        risk: RiskClass,
        autonomy: str,
        *,
        tool_name: str | None = None,
        arguments: Mapping[str, Any] | None = None,
        sandbox_available: bool = False,
        allowlist: Iterable[str] = (),
        network_allowlist: Iterable[str] = (),
    ) -> Decision:
        mode = autonomy.lower()
        if risk is RiskClass.R0_READ:
            return Decision.ALLOW
        if risk is RiskClass.R1_LOCAL_WRITE:
            return Decision.ALLOW if mode in (Autonomy.ASSISTED, Autonomy.AUTONOMOUS) else Decision.ASK
        if risk is RiskClass.R2_EXECUTE:
            # Autonoma: allow solo con sandbox attiva + eseguibile in allowlist.
            # Senza sandbox o senza allowlist → ask (fail-safe, mai auto-concesso).
            if mode == Autonomy.AUTONOMOUS and sandbox_available and tool_name == "shell.exec":
                argv = arguments.get("argv") if isinstance(arguments, Mapping) else None
                allowed = {str(name) for name in allowlist}
                if (
                    isinstance(argv, list)
                    and argv
                    and isinstance(argv[0], str)
                    and argv[0]
                    and os.path.basename(argv[0]) in allowed
                ):
                    return Decision.ALLOW
            return Decision.ASK
        if risk is RiskClass.R3_NETWORK:
            # Manuale: sempre ask. Assistita/Autonoma: allow solo per http.fetch
            # verso un host in allowlist esplicita; altrimenti ask.
            if mode in (Autonomy.ASSISTED, Autonomy.AUTONOMOUS) and tool_name == "http.fetch":
                host = _url_host(arguments.get("url") if isinstance(arguments, Mapping) else None)
                if host and host_in_allowlist(host, network_allowlist):
                    return Decision.ALLOW
            return Decision.ASK
        if risk in (
            RiskClass.R4_SENSITIVE,
            RiskClass.R5_DESTRUCTIVE,
            RiskClass.R6_SYSTEM,
        ):
            return Decision.ASK
        return Decision.DENY

    def describe_effect(self, spec: ToolSpec, args: Mapping[str, Any]) -> str:
        """Effetto leggibile per l'utente (la UI mostra anche gli argomenti esatti)."""

        if spec.name == "fs.write":
            path = args.get("path")
            content = args.get("content")
            size = len(content.encode("utf-8")) if isinstance(content, str) else 0
            return f"Scrive/crea il file {path!r} ({size} byte) nella root del progetto."
        if spec.name == "shell.exec":
            argv = args.get("argv")
            if isinstance(argv, list):
                return "Esegue: " + " ".join(str(item) for item in argv)
            return "Esegue un comando nella root del progetto."
        if spec.name == "http.fetch":
            url = args.get("url")
            return f"Scarica {url!r} (contenuto esterno non fidato)."
        preview = canonical_arguments(args)
        if len(preview) > 300:
            preview = preview[:300] + "…"
        return f"{spec.name} con argomenti {preview}"

    def describe_action(self, spec: ToolSpec, args: Mapping[str, Any]) -> str:
        if spec.title:
            return spec.title
        return spec.name

    def tool_spec_for(self, spec: ToolSpec) -> ToolSpec:  # pragma: no cover - compatibilità
        return spec


__all__ = [
    "AUTONOMY_VALUES",
    "Autonomy",
    "Decision",
    "PolicyEngine",
    "approval_hash",
    "canonical_arguments",
    "normalize_autonomy",
]
