"""Errori applicativi e Problem Details (RFC 9457, docs/api/contract.md §1.2).

I router e i servizi sollevano `AppError` (o sottoclassi) con un codice
applicativo stabile; gli handler FastAPI in `api/problem.py` convertono tutto in
`application/problem+json` con `trace_id`, senza stack trace o segreti.
"""

from __future__ import annotations

from typing import Any

PROBLEM_TYPE_BASE = "https://myagent.dev/problems/"
PROBLEM_JSON = "application/problem+json"

ERROR_TITLES: dict[str, str] = {
    "validation_error": "Richiesta non valida",
    "unauthenticated": "Autenticazione richiesta",
    "forbidden": "Operazione non consentita",
    "reauth_token_invalid": "Token di ri-autenticazione non valido",
    "not_found": "Risorsa non trovata",
    "method_not_allowed": "Metodo non consentito",
    "conflict": "Conflitto",
    "agent_in_use": "Agente in uso",
    "idempotency_conflict": "Conflitto di idempotenza",
    "precondition_failed": "Precondizione non soddisfatta",
    "rate_limited": "Troppe richieste",
    "pairing_expired": "Pairing scaduto",
    "pairing_rate_limited": "Troppi tentativi di pairing",
    "pairing_pending": "Pairing in attesa di conferma",
    "pairing_not_confirmed": "Pairing non confermato",
    "approval_expired": "Approvazione scaduta",
    "approval_hash_mismatch": "Approvazione non valida",
    "input_required": "Input richiesto",
    "run_not_waiting_input": "Il run non attende input",
    "input_expired": "Richiesta di chiarimento scaduta",
    "artifact_too_large": "Artefatto troppo grande",
    "plan_version_conflict": "Versione del piano non aggiornata",
    "invalid_state": "Stato non valido",
    "checkpoint_conflict": "Conflitto con modifiche esterne al checkpoint",
    "checkpoint_unavailable": "Checkpoint non disponibile",
    "restore_failed": "Ripristino non riuscito",
    "credential_disabled": "Credenziale disabilitata",
    "credential_quota_exhausted": "Quota della credenziale esaurita",
    "provider_error": "Errore del provider",
    "stream_already_started": "Stream già avviato",
    "budget_exhausted": "Budget esaurito",
    "policy_denied": "Operazione negata dalla policy",
    "plugin_permission_denied": "Permesso plugin negato",
    "extension_signature_invalid": "Firma dell'estensione non valida",
    "event_cursor_expired": "Cursore eventi scaduto",
    "internal_error": "Errore interno",
}

# Mappa minima da status HTTP a codice applicativo per eccezioni non-AppError.
_STATUS_CODES: dict[int, str] = {
    400: "validation_error",
    401: "unauthenticated",
    403: "forbidden",
    404: "not_found",
    405: "method_not_allowed",
    409: "conflict",
    412: "precondition_failed",
    413: "artifact_too_large",
    415: "validation_error",
    422: "validation_error",
    429: "rate_limited",
}


def title_for_code(code: str) -> str:
    return ERROR_TITLES.get(code, "Errore")


class AppError(Exception):
    """Errore applicativo con codice stabile e messaggio per l'utente.

    `detail` non deve contenere stack trace, percorsi host o segreti.
    `technical_detail` è facoltativo e viene redatto prima di uscire.
    """

    def __init__(
        self,
        code: str,
        *,
        status: int | None = None,
        detail: str | None = None,
        title: str | None = None,
        action: str | None = None,
        cause: str | None = None,
        technical_detail: str | None = None,
        errors: list[dict[str, Any]] | None = None,
        headers: dict[str, str] | None = None,
        extra: dict[str, Any] | None = None,
    ) -> None:
        self.code = code
        self.status = status or _default_status(code)
        self.title = title or title_for_code(code)
        self.detail = detail or self.title
        self.action = action
        self.cause = cause
        self.technical_detail = technical_detail
        self.errors = errors or []
        self.headers = headers or {}
        self.extra = extra or {}
        super().__init__(f"{code}: {self.detail}")


def _default_status(code: str) -> int:
    return {
        "unauthenticated": 401,
        "forbidden": 403,
        "reauth_token_invalid": 403,
        "not_found": 404,
        "method_not_allowed": 405,
        "validation_error": 400,
        "conflict": 409,
        "agent_in_use": 409,
        "invalid_state": 409,
        "checkpoint_conflict": 409,
        "checkpoint_unavailable": 409,
        "idempotency_conflict": 409,
        "precondition_failed": 412,
        "rate_limited": 429,
        "pairing_rate_limited": 429,
        "pairing_expired": 410,
        "pairing_pending": 409,
        "pairing_not_confirmed": 409,
        "approval_expired": 409,
        "approval_hash_mismatch": 409,
        "input_required": 409,
        "run_not_waiting_input": 409,
        "input_expired": 409,
        "plan_version_conflict": 409,
        "artifact_too_large": 413,
        "restore_failed": 409,
        "credential_disabled": 409,
        "credential_quota_exhausted": 429,
        "provider_error": 502,
        "stream_already_started": 409,
        "budget_exhausted": 409,
        "policy_denied": 403,
        "plugin_permission_denied": 403,
        "extension_signature_invalid": 422,
        "event_cursor_expired": 409,
        "internal_error": 500,
    }.get(code, 400)


def status_to_code(status: int) -> str:
    """Codice applicativo per un errore HTTP generico (eccezioni framework)."""

    if status in _STATUS_CODES:
        return _STATUS_CODES[status]
    if 400 <= status < 500:
        return "validation_error"
    return "internal_error"


# Costruttori comodi usati dai servizi.
def not_found(resource: str = "Risorsa", *, detail: str | None = None) -> AppError:
    return AppError(
        "not_found",
        detail=detail or f"{resource} non trovata.",
        action="Verifica l'identificativo e riprova.",
    )


def unauthenticated(detail: str | None = None, *, action: str | None = None) -> AppError:
    return AppError(
        "unauthenticated",
        detail=detail or "Credenziale mancante o non valida.",
        action=action or "Effettua di nuovo l'accesso o il pairing.",
        headers={"WWW-Authenticate": "Bearer"},
    )


def forbidden(detail: str | None = None, *, action: str | None = None) -> AppError:
    return AppError(
        "forbidden",
        detail=detail or "Non hai il permesso per questa operazione.",
        action=action or "Usa un dispositivo o una sessione con i permessi richiesti.",
    )


def validation_error(detail: str, *, errors: list[dict[str, Any]] | None = None) -> AppError:
    return AppError("validation_error", detail=detail, errors=errors)


def internal_error() -> AppError:
    return AppError(
        "internal_error",
        detail="Si è verificato un errore interno. Riprova; se persiste, esporta la diagnostica.",
        action="Controlla i log del servizio o esporta la diagnostica.",
    )


__all__ = [
    "ERROR_TITLES",
    "PROBLEM_JSON",
    "PROBLEM_TYPE_BASE",
    "AppError",
    "forbidden",
    "internal_error",
    "not_found",
    "status_to_code",
    "title_for_code",
    "unauthenticated",
    "validation_error",
]
