"""Problem Details RFC 9457 e handler delle eccezioni (docs/api/contract.md §1.2).

Tutte le risposte d'errore dell'API hanno corpo `application/problem+json` con
`code`, `trace_id`, `instance` e, quando utile, `action`. Stack trace e dettagli
tecnici restano nei log redatti; `detail` è per l'utente e viene redatto prima
di uscire.
"""

from __future__ import annotations

from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from starlette.exceptions import HTTPException as StarletteHTTPException

from myagentd.core.errors import (
    PROBLEM_JSON,
    PROBLEM_TYPE_BASE,
    AppError,
    status_to_code,
    title_for_code,
)
from myagentd.core.ids import new_trace_id
from myagentd.core.logging import get_trace_id
from myagentd.core.redaction import Redactor, default_redactor


class ProblemDetail(BaseModel):
    """Corpo di errore standard (campi opzionali omessi se None)."""

    type: str
    title: str
    status: int
    detail: str
    code: str
    action: str | None = None
    cause: str | None = None
    technical_detail: str | None = None
    instance: str | None = None
    trace_id: str | None = None
    errors: list[dict[str, Any]] = Field(default_factory=list)


def _redactor_for(request: Request) -> Redactor:
    container = getattr(request.app.state, "container", None)
    if container is not None and isinstance(getattr(container, "redactor", None), Redactor):
        return container.redactor
    return default_redactor


def _trace_id_for(request: Request) -> str:
    state_trace = getattr(request.state, "trace_id", None)
    if isinstance(state_trace, str) and state_trace:
        return state_trace
    current = get_trace_id()
    return current if current else new_trace_id()


def problem_response(
    request: Request,
    *,
    code: str,
    status: int,
    detail: str,
    title: str | None = None,
    action: str | None = None,
    cause: str | None = None,
    technical_detail: str | None = None,
    errors: list[dict[str, Any]] | None = None,
    headers: dict[str, str] | None = None,
    extra: dict[str, Any] | None = None,
) -> JSONResponse:
    redactor = _redactor_for(request)
    body = ProblemDetail(
        type=PROBLEM_TYPE_BASE + code.replace("_", "-"),
        title=title or title_for_code(code),
        status=status,
        detail=redactor.redact_text(detail),
        code=code,
        action=redactor.redact_text(action) if action else None,
        cause=redactor.redact_text(cause) if cause else None,
        technical_detail=redactor.redact_text(technical_detail) if technical_detail else None,
        instance=request.url.path,
        trace_id=_trace_id_for(request),
        errors=[redactor.redact(item) for item in (errors or [])],
    )
    content = body.model_dump(exclude_none=True)
    if extra:
        # Campi di estensione del problema (es. conflicting_files per checkpoint_conflict),
        # redatti come il resto del body.
        for key, value in extra.items():
            if key not in content:
                content[key] = redactor.redact(value)
    response_headers = dict(headers or {})
    response_headers["Content-Type"] = PROBLEM_JSON
    return JSONResponse(
        content=content,
        status_code=status,
        headers=response_headers,
    )


def _http_detail(status: int, raw_detail: object) -> str:
    if status == 404:
        return "Risorsa non trovata."
    if status == 405:
        return "Metodo non consentito per questa risorsa."
    if status == 401:
        return "Credenziale mancante o non valida."
    if status == 403:
        return "Operazione non consentita."
    if status == 415:
        return "Content-Type non supportato."
    if isinstance(raw_detail, str) and raw_detail and status < 500:
        return raw_detail
    return title_for_code(status_to_code(status))


def install_exception_handlers(app: FastAPI) -> None:
    """Registra gli handler: AppError, validazione, HTTP.

    Le eccezioni impreviste sono intercettate dal middleware ASGI
    (`api/middleware.py`), che è l'unico punto esterno a `ServerErrorMiddleware` e
    può quindi aggiungere `X-Request-Id`/header di sicurezza alla risposta 500.
    """

    @app.exception_handler(AppError)
    async def _handle_app_error(request: Request, exc: AppError) -> JSONResponse:
        return problem_response(
            request,
            code=exc.code,
            status=exc.status,
            detail=exc.detail,
            title=exc.title,
            action=exc.action,
            cause=exc.cause,
            technical_detail=exc.technical_detail,
            errors=exc.errors,
            headers=exc.headers,
            extra=exc.extra,
        )

    @app.exception_handler(RequestValidationError)
    async def _handle_validation(request: Request, exc: RequestValidationError) -> JSONResponse:
        redactor = _redactor_for(request)
        fields: list[dict[str, Any]] = []
        for item in exc.errors()[:20]:
            location = ".".join(str(part) for part in item.get("loc", ()))
            fields.append(
                {
                    "field": location,
                    "message": redactor.redact_text(str(item.get("msg", "valore non valido"))),
                    "type": str(item.get("type", "value_error")),
                }
            )
        return problem_response(
            request,
            code="validation_error",
            status=400,
            detail="Uno o più campi della richiesta non sono validi.",
            action="Correggi i campi elencati in errors e riprova.",
            errors=fields,
        )

    @app.exception_handler(StarletteHTTPException)
    async def _handle_http(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        code = status_to_code(exc.status_code)
        return problem_response(
            request,
            code=code,
            status=exc.status_code,
            detail=_http_detail(exc.status_code, exc.detail),
            headers=dict(exc.headers or {}),
        )


__all__ = ["ProblemDetail", "install_exception_handlers", "problem_response"]
