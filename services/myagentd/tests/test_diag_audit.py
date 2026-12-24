"""Test delle operazioni read-only `GET /diagnostics`, `/logs`, `/audit/events`,
`/audit/export` (OpenAPI esistente, task DIAG-AUDIT-API).

Ogni risposta di successo viene validata contro i JSON Schema di
``docs/api/openapi.yaml`` con gli helper del gate ``test_openapi_conformance``.
Copertura: audience (404 sull'operatore per diagnostica/log), auth e scope,
freschezza admin, filtri e paginazione a cursore, redazione (nessun segreto,
stack trace o percorso host), verifica della catena di hash dell'export e
rilevamento di manomissioni. Solo loopback, tmp_path e provider fake.
"""

from __future__ import annotations

import json
from datetime import timedelta
from itertools import pairwise
from pathlib import Path
from typing import Any

from myagentd.core.logging import iso_z, utc_now
from myagentd.db.models import AuditEvent
from myagentd.db.repositories import AuditRepository
from sqlalchemy import select

from test_auth import bearer, create_direct_session
from test_harness import _env, _make_fake_provider
from test_openapi_conformance import _check


def _read_headers(container: Any, *, device_id: str = "dev_diag_read") -> dict[str, str]:
    tokens = create_direct_session(
        container,
        device_id=device_id,
        scopes=["read"],
        token=f"at_{device_id}_0123456789",
        refresh=f"rt_{device_id}_0123456789",
    )
    return bearer(tokens)


def _no_scope_headers(container: Any) -> dict[str, str]:
    tokens = create_direct_session(
        container,
        device_id="dev_diag_noscope",
        scopes=["nonesiste"],
        token="at_diag_noscope_0123456789",
        refresh="rt_diag_noscope_0123456789",
    )
    return bearer(tokens)


def _stale_admin_headers(container: Any) -> dict[str, str]:
    tokens = create_direct_session(
        container,
        device_id="dev_diag_stale_admin",
        scopes=["read", "write", "approve", "admin"],
        token="at_diag_stale_admin_0123456789",
        refresh="rt_diag_stale_admin_0123456789",
        authenticated_at=utc_now() - timedelta(hours=2),
    )
    return bearer(tokens)


def _append_audit(container: Any, **kwargs: Any) -> str:
    with container.db.session() as session:
        event = AuditRepository(session, redactor=container.redactor).append(
            workspace_id="ws_local", **kwargs
        )
        event_id: str = event.id
        return event_id


def _write_log(container: Any, filename: str, records: list[Any]) -> Path:
    log_dir = container.settings.resolve_paths().log_dir
    log_dir.mkdir(parents=True, exist_ok=True)
    path = log_dir / filename
    lines: list[str] = []
    for record in records:
        lines.append(record if isinstance(record, str) else json.dumps(record))
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def _log_record(ts: Any, level: str, component: str, msg: str, **extra: Any) -> dict[str, Any]:
    return {
        "ts": iso_z(ts),
        "level": level,
        "logger": f"myagentd.{component}",
        "component": component,
        "msg": msg,
        **extra,
    }


# =========================================================================
# GET /logs
# =========================================================================
def test_logs_audience_auth_scope_and_filters(tmp_path: Path) -> None:
    with _env(tmp_path) as (container, admin, operator, headers, ws):
        _ = ws
        base = utc_now()
        secret = "log-secret-ABCDEFGHIJ123456"
        container.redactor.register(secret)
        _write_log(
            container,
            "myagentd.log.1",
            [
                _log_record(base - timedelta(minutes=5), "INFO", "runtime", "log ruotato", run_id="run-old"),
            ],
        )
        _write_log(
            container,
            "myagentd.log",
            [
                _log_record(
                    base - timedelta(minutes=4), "DEBUG", "providers", "debug providers", trace_id="tr-2"
                ),
                _log_record(
                    base - timedelta(minutes=3),
                    "WARNING",
                    "runtime",
                    f"attenzione segreto {secret}",
                    run_id="run-1",
                    trace_id="tr-1",
                ),
                _log_record(
                    base - timedelta(minutes=2),
                    "ERROR",
                    "policy",
                    "errore con stack",
                    exception=f"Traceback (most recent call last): {secret}",
                    stack=f"stack segreto {secret}",
                ),
                _log_record(
                    base - timedelta(minutes=1),
                    "INFO",
                    "runtime",
                    "ultimo",
                    run_id="run-1",
                    trace_id="tr-3",
                ),
                "{questa non e' una riga json",
                json.dumps({"ts": iso_z(base), "level": "INFO"}),
            ],
        )

        # Audience: solo listener admin; sull'operatore 404.
        for path in ("/logs", "/diagnostics"):
            missing = operator.get(f"/api/v1{path}", headers=headers)
            assert missing.status_code == 404
            assert missing.json()["code"] == "not_found"

        # Auth: senza token 401; token senza scope read 403; admin recente ok.
        assert admin.get("/api/v1/logs").status_code == 401
        no_scope = admin.get("/api/v1/logs", headers=_no_scope_headers(container))
        _check(no_scope, "GET", "/logs", 403)
        assert no_scope.json()["code"] == "forbidden"
        stale = admin.get("/api/v1/logs", headers=_stale_admin_headers(container))
        _check(stale, "GET", "/logs", 403)
        assert stale.json()["code"] == "forbidden"

        # Pagina di default: 5 righe valide, più recente prima, redatte.
        response = admin.get("/api/v1/logs", headers=headers)
        body = _check(response, "GET", "/logs", 200)
        assert body is not None
        text = json.dumps(body, ensure_ascii=False)
        assert secret not in text
        assert str(tmp_path) not in text
        assert "Traceback" not in text
        messages = [item["message"] for item in body["items"]]
        assert messages[0] == "ultimo"
        assert len(messages) == 5
        assert any("[REDACTED]" in message for message in messages)
        assert all("exception" not in item and "stack" not in item for item in body["items"])
        assert body["next_cursor"] is None

        # Filtri per livello, componente, run, trace.
        by_level = _check(
            admin.get("/api/v1/logs", params={"level": "error"}, headers=headers), "GET", "/logs", 200
        )
        assert by_level is not None and [i["level"] for i in by_level["items"]] == ["error"]
        by_component = _check(
            admin.get("/api/v1/logs", params={"component": "providers"}, headers=headers),
            "GET",
            "/logs",
            200,
        )
        assert by_component is not None and len(by_component["items"]) == 1
        by_run = _check(
            admin.get("/api/v1/logs", params={"run_id": "run-1"}, headers=headers), "GET", "/logs", 200
        )
        assert by_run is not None and len(by_run["items"]) == 2
        by_trace = _check(
            admin.get("/api/v1/logs", params={"trace_id": "tr-2"}, headers=headers), "GET", "/logs", 200
        )
        assert by_trace is not None and by_trace["items"][0]["message"] == "debug providers"
        # Finestra temporale (from/to inclusivi).
        windowed = _check(
            admin.get(
                "/api/v1/logs",
                params={
                    "from": iso_z(base - timedelta(minutes=2, seconds=30)),
                    "to": iso_z(base - timedelta(seconds=30)),
                },
                headers=headers,
            ),
            "GET",
            "/logs",
            200,
        )
        assert windowed is not None and [i["message"] for i in windowed["items"]] == [
            "ultimo",
            "errore con stack",
        ]
        # Filtri che non corrispondono → pagina vuota onesta.
        empty = _check(
            admin.get("/api/v1/logs", params={"run_id": "run-inesistente"}, headers=headers),
            "GET",
            "/logs",
            200,
        )
        assert empty is not None and empty["items"] == [] and empty["next_cursor"] is None

        # Filtri non validi → 400.
        for params in (
            {"level": "bogus"},
            {"limit": "0"},
            {"limit": "201"},
            {"from": "non-una-data"},
            {"after": "cursore-non-valido"},
        ):
            bad = admin.get("/api/v1/logs", params=params, headers=headers)
            _check(bad, "GET", "/logs", 400)
            assert bad.json()["code"] == "validation_error"


def test_logs_pagination_walks_all_entries(tmp_path: Path) -> None:
    with _env(tmp_path) as (container, admin, operator, headers, ws):
        _ = ws
        _ = operator
        base = utc_now()
        # Il file è in ordine cronologico (riga-6 più vecchia, riga-1 più recente).
        records = [
            _log_record(base - timedelta(minutes=i), "INFO", "runtime", f"riga-{i}", run_id="run-1")
            for i in range(6, 0, -1)
        ]
        _write_log(container, "myagentd.log", records)

        collected: list[str] = []
        cursor: str | None = None
        pages = 0
        while True:
            params: dict[str, str] = {"limit": "2"}
            if cursor is not None:
                params["after"] = cursor
            page = _check(admin.get("/api/v1/logs", params=params, headers=headers), "GET", "/logs", 200)
            assert page is not None
            collected.extend(item["message"] for item in page["items"])
            pages += 1
            cursor = page["next_cursor"]
            if cursor is None:
                break
            assert pages < 10, "paginazione non termina"
        assert collected == [f"riga-{i}" for i in range(1, 7)]
        assert pages == 3


# =========================================================================
# GET /diagnostics
# =========================================================================
def test_diagnostics_report_is_truthful_and_redacted(tmp_path: Path) -> None:
    with _env(tmp_path) as (container, admin, operator, headers, ws):
        _ = ws
        secret = "sk-diagnostic-secret-1234567890"
        provider_id = _make_fake_provider(admin, headers, name="Fake diagnostica", secret=secret)
        base = utc_now()
        log_secret = "log-secret-DIAG-9876543210"
        container.redactor.register(log_secret)
        _write_log(
            container,
            "myagentd.log",
            [
                _log_record(base - timedelta(minutes=1), "INFO", "runtime", f"log diagnostica {log_secret}"),
                _log_record(
                    base,
                    "ERROR",
                    "providers",
                    "errore provider",
                    exception=f"Traceback: {log_secret}",
                ),
            ],
        )

        # Audience/auth sul listener admin.
        missing = operator.get("/api/v1/diagnostics", headers=headers)
        assert missing.status_code == 404
        assert admin.get("/api/v1/diagnostics").status_code == 401
        no_scope = admin.get("/api/v1/diagnostics", headers=_no_scope_headers(container))
        _check(no_scope, "GET", "/diagnostics", 403)
        stale = admin.get("/api/v1/diagnostics", headers=_stale_admin_headers(container))
        _check(stale, "GET", "/diagnostics", 403)

        response = admin.get("/api/v1/diagnostics", headers=headers)
        body = _check(response, "GET", "/diagnostics", 200)
        assert body is not None
        text = response.text
        assert secret not in text
        assert log_secret not in text
        assert "Traceback" not in text
        assert str(tmp_path) not in text

        # Versioni reali del daemon.
        assert body["version"]["version"] == container.settings.version
        assert body["version"]["api_version"] == "v1"
        assert body["generated_at"].endswith("Z")

        # Database/migrazioni: dati reali, allineati dopo il bootstrap.
        database = body["database"]
        assert database["engine"] == "sqlite"
        assert database["status"] == "ok"
        assert database["schema_version"] != "unknown"
        assert database["migrations"]["current"] == database["migrations"]["latest"]
        assert database["migrations"]["pending"] == 0
        assert database["size_bytes"] is not None and database["size_bytes"] > 0
        assert database["journal_mode"] in ("wal", "delete", "truncate", "persist", "memory")

        # Provider: nome/id reali, senza segreti, raggiungibilità non probe di rete.
        provider = next(p for p in body["providers"] if p["provider_id"] == provider_id)
        assert provider["name"] == "Fake diagnostica"
        assert provider["reachable"] is None
        assert provider["status"] == "unknown"
        assert body["services"]["providers"]["probed"] is False

        # Vault: stato senza segreti (né passphrase né chiavi).
        vault = body["services"]["vault"]
        assert vault["state"] == "unlocked"
        assert vault["unlocked"] is True
        assert vault["provider"] == "passphrase"
        assert str(container.settings.vault_passphrase.get_secret_value()) not in text

        # Log recenti redatti, senza stack/exception.
        recent = body["recent_logs"]
        assert len(recent) == 2
        assert any("[REDACTED]" in item["message"] for item in recent)
        assert all("exception" not in item and "stack" not in item for item in recent)
        assert body["services"]["logs"]["files"] == 1
        assert body["services"]["logs"]["redacted"] is True


# =========================================================================
# GET /audit/events
# =========================================================================
def _seed_audit(container: Any) -> tuple[str, str]:
    secret = "audit-secret-ABCDEFGHIJ123456"
    container.redactor.register(secret)
    _append_audit(
        container,
        actor_type="device",
        actor_id="dev_audit_1",
        action="run.created",
        target_type="run",
        target_id="run_audit_1",
        details={
            "run_id": "run_audit_1",
            "project_id": "proj_audit_1",
            "api_key": secret,
            "note": f"chiave {secret}",
        },
    )
    _append_audit(
        container,
        actor_type="runtime",
        actor_id="runtime",
        action="policy.denied",
        target_type="run",
        target_id="run_audit_1",
        details={"run_id": "run_audit_1", "project_id": "proj_audit_1"},
    )
    _append_audit(
        container,
        actor_type="system",
        actor_id="backup",
        action="backup.failed",
        target_type="backup",
        target_id="bkp_audit_1",
        details={"project_id": "proj_audit_2"},
    )
    _append_audit(
        container,
        actor_type="device",
        actor_id="dev_audit_2",
        action="settings.updated",
        target_type="settings",
        target_id="settings",
        details={"outcome": "failure", "project_id": "proj_audit_2"},
    )
    return secret, "dev_audit_1"


def test_audit_events_filters_pagination_and_redaction(tmp_path: Path) -> None:
    with _env(tmp_path) as (container, admin, operator, headers, ws):
        _ = (admin, headers, ws)
        secret, device_id = _seed_audit(container)
        read_headers = _read_headers(container)
        # Audit è tag OpenAPI `Audit` (non admin): disponibile sull'operatore con scope read.
        response = operator.get("/api/v1/audit/events", headers=read_headers)
        body = _check(response, "GET", "/audit/events", 200)
        assert body is not None
        assert secret not in response.text
        assert str(tmp_path) not in response.text

        # Vista evento: attore strutturato, esito derivato, target, details redatti.
        run_event = next(i for i in body["items"] if i["action"] == "run.created")
        assert run_event["actor"] == {"type": "device", "device_id": device_id}
        assert run_event["target"] == {"type": "run", "id": "run_audit_1"}
        assert run_event["outcome"] == "success"
        assert run_event["run_id"] == "run_audit_1"
        assert run_event["project_id"] == "proj_audit_1"
        assert run_event["details"]["api_key"] == "[REDACTED]"
        assert secret not in json.dumps(run_event, ensure_ascii=False)
        assert run_event["seq"] >= 1
        assert run_event["prev_hash"]
        assert run_event["hash"]

        denied = next(i for i in body["items"] if i["action"] == "policy.denied")
        assert denied["outcome"] == "denied"
        assert denied["actor"]["type"] == "system"
        assert "device_id" not in denied["actor"]
        failed = next(i for i in body["items"] if i["action"] == "backup.failed")
        assert failed["outcome"] == "failure"
        explicit = next(i for i in body["items"] if i["action"] == "settings.updated")
        assert explicit["outcome"] == "failure"

        def fetch(params: dict[str, str]) -> dict[str, Any]:
            page = _check(
                operator.get("/api/v1/audit/events", params=params, headers=read_headers),
                "GET",
                "/audit/events",
                200,
            )
            assert page is not None
            return page

        # Filtri: azione, esito, run, progetto, dispositivo.
        by_action = fetch({"action": "policy.denied"})
        assert [i["action"] for i in by_action["items"]] == ["policy.denied"]
        by_outcome = fetch({"outcome": "denied"})
        assert by_outcome["items"] and all(i["outcome"] == "denied" for i in by_outcome["items"])
        by_failure = fetch({"outcome": "failure"})
        actions = {i["action"] for i in by_failure["items"]}
        assert {"backup.failed", "settings.updated"} <= actions
        assert "run.created" not in actions
        by_run = fetch({"run_id": "run_audit_1"})
        assert {i["action"] for i in by_run["items"]} == {"run.created", "policy.denied"}
        by_project = fetch({"project_id": "proj_audit_2"})
        assert {i["action"] for i in by_project["items"]} == {"backup.failed", "settings.updated"}
        by_device = fetch({"device_id": device_id})
        assert {i["action"] for i in by_device["items"]} == {"run.created"}
        # Finestre temporali: futuro → vuoto, ampia → contiene i nostri eventi.
        future = fetch({"from": iso_z(utc_now() + timedelta(hours=1))})
        assert future["items"] == [] and future["next_cursor"] is None
        past = fetch({"to": iso_z(utc_now() - timedelta(hours=1))})
        assert past["items"] == []
        wide = fetch(
            {
                "from": iso_z(utc_now() - timedelta(hours=1)),
                "to": iso_z(utc_now() + timedelta(hours=1)),
            }
        )
        assert len(wide["items"]) >= 4
        # Filtro combinato che non matcha nulla.
        none = fetch({"action": "run.created", "outcome": "denied"})
        assert none["items"] == []

        # Paginazione completa: limit=2 e cursore fino a esaurimento.
        with container.db.session() as session:
            all_ids = set(session.scalars(select(AuditEvent.id)))
        assert len(all_ids) >= 4
        seen: list[str] = []
        cursor: str | None = None
        while True:
            params: dict[str, str] = {"limit": "2"}
            if cursor is not None:
                params["after"] = cursor
            page = fetch(params)
            seen.extend(i["id"] for i in page["items"])
            cursor = page["next_cursor"]
            if cursor is None:
                break
        assert len(seen) == len(set(seen)) == len(all_ids)
        assert set(seen) == all_ids

        # Parametri non validi → 400 validation_error.
        for params in (
            {"after": "cursore-non-valido"},
            {"limit": "0"},
            {"limit": "201"},
            {"outcome": "boh"},
            {"from": "non-una-data"},
        ):
            bad = operator.get("/api/v1/audit/events", params=params, headers=read_headers)
            _check(bad, "GET", "/audit/events", 400)
            assert bad.json()["code"] == "validation_error"


def test_audit_audience_auth_and_scope(tmp_path: Path) -> None:
    with _env(tmp_path) as (container, admin, operator, headers, ws):
        _ = ws
        _seed_audit(container)
        # Entrambi i listener servono l'audit (tag Audit, non admin).
        for client in (operator, admin):
            ok = client.get("/api/v1/audit/events", headers=headers)
            _check(ok, "GET", "/audit/events", 200)
            _check(client.get("/api/v1/audit/export", headers=headers), "GET", "/audit/export", 200)
        # Senza auth → 401.
        for client in (operator, admin):
            assert client.get("/api/v1/audit/events").status_code == 401
            assert client.get("/api/v1/audit/export").status_code == 401
        # Scope read: un token con soli read basta; senza read → 403.
        read_headers = _read_headers(container)
        _check(operator.get("/api/v1/audit/events", headers=read_headers), "GET", "/audit/events", 200)
        _check(operator.get("/api/v1/audit/export", headers=read_headers), "GET", "/audit/export", 200)
        no_scope = _no_scope_headers(container)
        for path in ("/audit/events", "/audit/export"):
            forbidden = operator.get(f"/api/v1{path}", headers=no_scope)
            _check(forbidden, "GET", path, 403)
            assert forbidden.json()["code"] == "forbidden"


# =========================================================================
# GET /audit/export
# =========================================================================
def test_audit_export_chain_verification_and_filters(tmp_path: Path) -> None:
    with _env(tmp_path) as (container, admin, operator, headers, ws):
        _ = (admin, headers, ws)
        secret, _ = _seed_audit(container)
        read_headers = _read_headers(container)

        response = operator.get("/api/v1/audit/export", headers=read_headers)
        body = _check(response, "GET", "/audit/export", 200)
        assert body is not None
        assert secret not in response.text
        assert str(tmp_path) not in response.text
        chain = body["chain"]
        events = body["events"]
        assert chain["algorithm"] == "sha256"
        assert chain["verified"] is True
        assert chain["errors"] == []
        assert events, "attesi eventi di audit (bootstrap + seed)"
        # La catena esportata è autocoerente: genesis, link prev_hash, head.
        assert events[0]["prev_hash"] == "0" * 64
        for previous, current in pairwise(events):
            assert current["prev_hash"] == previous["hash"]
        assert chain["head_hash"] == events[-1]["hash"]
        assert chain["from_seq"] == events[0]["seq"]
        assert chain["to_seq"] == events[-1]["seq"]
        assert [e["seq"] for e in events] == sorted(e["seq"] for e in events)
        assert body["caveats"], "l'export dichiara sempre i caveat (checkpoint non persistito)"
        assert any("checkpoint_non_persistito" in c for c in body["caveats"])

        def export(params: dict[str, str]) -> tuple[dict[str, Any], str]:
            resp = operator.get("/api/v1/audit/export", params=params, headers=read_headers)
            page = _check(resp, "GET", "/audit/export", 200)
            assert page is not None
            return page, resp.text

        # Export filtrato per azione: solo gli eventi corrispondenti, caveat esplicito.
        filtered, filtered_text = export({"action": "policy.denied"})
        assert [e["action"] for e in filtered["events"]] == ["policy.denied"]
        assert filtered["filters"] == {"action": "policy.denied"}
        assert filtered["chain"]["verified"] is True
        assert filtered["chain"]["from_seq"] == filtered["events"][0]["seq"]
        assert filtered["chain"]["to_seq"] == filtered["events"][-1]["seq"]
        assert any("export_filtrato" in c for c in filtered["caveats"])
        assert secret not in filtered_text

        # Export filtrato per esito/run/progetto.
        denied, _ = export({"outcome": "denied"})
        assert denied["events"] and all(e["outcome"] == "denied" for e in denied["events"])
        run_events, _ = export({"run_id": "run_audit_1"})
        assert {e["action"] for e in run_events["events"]} == {"run.created", "policy.denied"}
        project_events, _ = export({"project_id": "proj_audit_2"})
        assert {e["action"] for e in project_events["events"]} == {"backup.failed", "settings.updated"}

        # Filtro senza corrispondenze: export vuoto ma catena completa verificata.
        empty, _ = export({"action": "azione.inesistente"})
        assert empty["events"] == []
        assert empty["chain"]["verified"] is True
        assert empty["chain"]["from_seq"] is None
        assert empty["chain"]["to_seq"] is None
        assert any("export_filtrato" in c for c in empty["caveats"])

        # Filtri non validi → 400.
        for params in ({"outcome": "boh"}, {"from": "non-una-data"}):
            bad = operator.get("/api/v1/audit/export", params=params, headers=read_headers)
            _check(bad, "GET", "/audit/export", 400)
            assert bad.json()["code"] == "validation_error"


def test_audit_export_detects_tampering_and_later_redaction(tmp_path: Path) -> None:
    with _env(tmp_path) as (container, admin, operator, headers, ws):
        _ = (admin, headers, ws)
        event_id = _append_audit(
            container,
            actor_type="device",
            actor_id="dev_tamper",
            action="run.created",
            target_type="run",
            target_id="run_tamper",
            details={"run_id": "run_tamper"},
        )
        _append_audit(
            container,
            actor_type="device",
            actor_id="dev_tamper",
            action="policy.denied",
            target_type="run",
            target_id="run_tamper",
            details={"run_id": "run_tamper"},
        )
        read_headers = _read_headers(container)
        clean = _check(
            operator.get("/api/v1/audit/export", headers=read_headers), "GET", "/audit/export", 200
        )
        assert clean is not None and clean["chain"]["verified"] is True

        # Manomissione diretta del contenuto persistito: la verifica fallisce in modo esplicito.
        with container.db.session() as session:
            row = session.scalar(select(AuditEvent).where(AuditEvent.id == event_id))
            assert row is not None
            row.details = {"run_id": "run_tamper", "manomesso": True}
        tampered = _check(
            operator.get("/api/v1/audit/export", headers=read_headers), "GET", "/audit/export", 200
        )
        assert tampered is not None
        assert tampered["chain"]["verified"] is False
        assert any("hash non corrisponde" in error for error in tampered["chain"]["errors"])
        assert any("catena_non_integra" in c for c in tampered["caveats"])

        # Un segreto registrato DOPO la scrittura viene comunque redatto in uscita:
        # l'evento non è più coerente con l'hash persistito e l'export lo dichiara.
        later_secret = "segreto-registrato-dopo-ABCDEFGH"
        _append_audit(
            container,
            actor_type="device",
            actor_id="dev_tamper",
            action="settings.updated",
            target_type="settings",
            target_id="settings",
            details={"nota": f"valore {later_secret}"},
        )
        container.redactor.register(later_secret)
        after = operator.get(
            "/api/v1/audit/events", params={"action": "settings.updated"}, headers=read_headers
        )
        body = _check(after, "GET", "/audit/events", 200)
        assert body is not None
        assert later_secret not in after.text
        assert body["items"] and "[REDACTED]" in json.dumps(body["items"][0]["details"], ensure_ascii=False)
        final = _check(
            operator.get("/api/v1/audit/export", headers=read_headers), "GET", "/audit/export", 200
        )
        assert final is not None
        assert final["chain"]["verified"] is False


def test_audit_events_readonly_token_does_not_create_audit(tmp_path: Path) -> None:
    """Le GET di audit/log/diagnostica non devono appendere eventi (side effect)."""

    with _env(tmp_path) as (container, admin, operator, headers, ws):
        _ = (admin, headers, ws)
        with container.db.session() as session:
            before = list(session.scalars(select(AuditEvent.id)))
        read_headers = _read_headers(container)
        for client, path in ((operator, "/audit/events"), (operator, "/audit/export")):
            _check(client.get(f"/api/v1{path}", headers=read_headers), "GET", path, 200)
        with container.db.session() as session:
            after = list(session.scalars(select(AuditEvent.id)))
        assert after == before
