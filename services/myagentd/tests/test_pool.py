"""B-06: pool multi-chiave, failover, cooldown/quarantena, strategie, quota group, lease, budget."""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from fastapi.testclient import TestClient
from myagentd.core.container import AppContainer
from myagentd.core.logging import utc_now
from myagentd.db.models import AuditEvent, Credential, RunStep
from sqlalchemy import select

from test_chat import _conv, _turn
from test_harness import _env, _wait

TIMING = {"event_poll_seconds": 0.03, "event_stream_max_seconds": 0.6, "event_heartbeat_seconds": 1.0}


def _provider(
    admin: TestClient,
    headers: dict[str, str],
    *,
    name: str = "Fake pool",
    strategy: str = "priority",
    default_model: str = "fake-chat",
    **adapter_options: Any,
) -> str:
    payload: dict[str, Any] = {
        "name": name,
        "kind": "fake",
        "default_model": default_model,
        "strategy": strategy,
        "adapter_options": adapter_options,
    }
    response = admin.post("/api/v1/providers", json=payload, headers=headers)
    assert response.status_code == 201, response.text
    return str(response.json()["id"])


def _credential(
    admin: TestClient,
    headers: dict[str, str],
    provider_id: str,
    *,
    label: str,
    secret: str,
    priority: int = 1,
    weight: int = 1,
    **extra: Any,
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "label": label,
        "secret": secret,
        "priority": priority,
        "weight": weight,
        **extra,
    }
    response = admin.post(f"/api/v1/providers/{provider_id}/credentials", json=payload, headers=headers)
    assert response.status_code == 201, response.text
    result: dict[str, Any] = response.json()
    return result


def _run_chat(operator: TestClient, headers: dict[str, str], *, text: str = "Ciao") -> dict[str, Any]:
    conv = _conv(operator, headers, title="Pool chat")
    accepted = _turn(operator, headers, conv["id"], content=text, mode="chat")
    assert accepted.status_code == 202, accepted.text
    return _wait(operator, headers, accepted.json()["run_id"])


def _usage_credentials(operator: TestClient, headers: dict[str, str], run_id: str) -> list[str]:
    items = operator.get(f"/api/v1/usage/events?run_id={run_id}", headers=headers).json()["items"]
    return [str(item["credential_id"]) for item in items]


def _db_steps(container: AppContainer, run_id: str) -> list[dict[str, Any]]:
    """Step dal DB (kind, status, input, output): il view /runs non espone input/output completi."""

    with container.db.session() as session:
        rows = list(
            session.scalars(select(RunStep).where(RunStep.run_id == run_id).order_by(RunStep.index.asc()))
        )
        return [
            {
                "kind": row.kind,
                "status": row.status,
                "input": dict(row.input or {}),
                "output": dict(row.output or {}),
            }
            for row in rows
        ]


def _cred(admin: TestClient, headers: dict[str, str], provider_id: str, cred_id: str) -> dict[str, Any]:
    response = admin.get(f"/api/v1/providers/{provider_id}/credentials", headers=headers)
    assert response.status_code == 200, response.text
    item = next(c for c in response.json()["items"] if c["id"] == cred_id)
    result: dict[str, Any] = item
    return result


# ===================================================================== failover
def test_failover_rate_limit_then_next_credential(tmp_path: Path) -> None:
    with _env(tmp_path, **TIMING) as (container, admin, operator, headers, _ws):
        pid = _provider(admin, headers, name="Fake failover", final_text="Ok dal secondo.")
        bad = _credential(
            admin, headers, pid, label="A rotta", secret="sk-fake__err:rate_limit:120", priority=1
        )
        good = _credential(admin, headers, pid, label="B buona", secret="sk-fake-good-11111111", priority=2)
        run = _run_chat(operator, headers)
        assert run["status"] == "completed", run
        assert run["result"] == {"text": "Ok dal secondo."}
        # Due step llm: primo tentativo fallito, secondo completato
        steps = _db_steps(container, run["id"])
        assert [step["kind"] for step in steps] == ["llm", "llm"]
        assert steps[0]["status"] == "failed" and steps[0]["input"]["attempt"] == 1
        assert steps[0]["input"]["credential_id"] == bad["id"]
        assert steps[1]["status"] == "completed" and steps[1]["input"]["attempt"] == 2
        assert steps[1]["input"]["credential_id"] == good["id"]
        assert [s["type"] for s in run["steps"]] == ["llm", "llm"]
        # La credenziale buona ha registrato l'usage
        assert _usage_credentials(operator, headers, run["id"]) == [good["id"]]
        # Stato: A in cooldown con errore rate_limit; B attiva
        cred_a = _cred(admin, headers, pid, bad["id"])
        assert cred_a["state"] == "cooldown"
        assert cred_a["last_error_class"] == "rate_limit"
        assert cred_a["cooldown_until"] is not None
        cred_b = _cred(admin, headers, pid, good["id"])
        assert cred_b["state"] == "active"
        assert cred_b["last_error_class"] is None
        with container.db.session() as session:
            actions = [row.action for row in session.scalars(select(AuditEvent))]
        assert "credential.cooldown" in actions
        assert "run.failover" in actions


def test_cooldown_skips_credential_until_expiry(tmp_path: Path) -> None:
    with _env(tmp_path, **TIMING) as (container, admin, operator, headers, _ws):
        pid = _provider(admin, headers, name="Fake cooldown", final_text="Ok.")
        bad = _credential(
            admin, headers, pid, label="A rotta", secret="sk-fake__err:rate_limit:120", priority=1
        )
        good = _credential(admin, headers, pid, label="B buona", secret="sk-fake-good-22222222", priority=2)
        # Run 1: A fallisce (cooldown), failover su B
        run1 = _run_chat(operator, headers)
        assert run1["status"] == "completed"
        assert _usage_credentials(operator, headers, run1["id"]) == [good["id"]]
        # Run 2: A è in cooldown → selezione diretta di B（nessun tentativo fallito)
        run2 = _run_chat(operator, headers)
        assert run2["status"] == "completed"
        assert [step["kind"] for step in _db_steps(container, run2["id"])] == ["llm"]
        assert _db_steps(container, run2["id"])[0]["input"]["credential_id"] == good["id"]
        # Cooldown scaduto: A torna eleggibile (priorità 1) e fallisce di nuovo → cooldown + failover
        with container.db.session() as session:
            row = session.get(Credential, bad["id"])
            assert row is not None
            row.cooldown_until = utc_now() - timedelta(seconds=5)
            session.commit()
        run3 = _run_chat(operator, headers)
        assert run3["status"] == "completed"
        steps3 = _db_steps(container, run3["id"])
        assert [step["kind"] for step in steps3] == ["llm", "llm"]
        assert steps3[0]["input"]["credential_id"] == bad["id"]
        assert steps3[1]["input"]["credential_id"] == good["id"]


def test_auth_error_quarantines_and_all_fail(tmp_path: Path) -> None:
    with _env(tmp_path, **TIMING) as (container, admin, operator, headers, _ws):
        pid = _provider(admin, headers, name="Fake quarantine", final_text="Ok.")
        bad = _credential(admin, headers, pid, label="A auth", secret="sk-fake__err:auth", priority=1)
        run1 = _run_chat(operator, headers)
        assert run1["status"] == "failed", run1
        assert run1["error"]["code"] == "provider_error"
        assert run1["error"]["error_class"] == "auth"
        assert [step["type"] for step in run1["steps"]] == ["llm"]
        assert run1["steps"][0]["status"] == "failed"
        cred = _cred(admin, headers, pid, bad["id"])
        assert cred["state"] == "quarantined"
        assert cred["last_error_class"] == "auth"
        assert cred["cooldown_until"] is None
        # Run successivo: nessuna credenziale eleggibile → provider_unavailable
        run2 = _run_chat(operator, headers)
        assert run2["status"] == "failed", run2
        assert run2["error"]["code"] == "provider_unavailable"
        assert run2["steps"] == []
        assert _usage_credentials(operator, headers, run1["id"]) == []
        with container.db.session() as session:
            actions = [row.action for row in session.scalars(select(AuditEvent))]
        assert "credential.quarantined" in actions


def test_invalid_request_does_not_failover(tmp_path: Path) -> None:
    with _env(tmp_path, **TIMING) as (container, admin, operator, headers, _ws):
        pid = _provider(admin, headers, name="Fake invalid", final_text="Ok.")
        bad = _credential(
            admin, headers, pid, label="A invalid", secret="sk-fake__err:invalid_request", priority=1
        )
        good = _credential(admin, headers, pid, label="B buona", secret="sk-fake-good-33333333", priority=2)
        run = _run_chat(operator, headers)
        assert run["status"] == "failed", run
        assert run["error"]["error_class"] == "invalid_request"
        steps = _db_steps(container, run["id"])
        assert [step["kind"] for step in steps] == ["llm"]
        assert steps[0]["input"]["credential_id"] == bad["id"]
        # Lo stato della credenziale non cambia; B non è mai stata usata
        cred_a = _cred(admin, headers, pid, bad["id"])
        assert cred_a["state"] == "active"
        assert cred_a["last_error_class"] == "invalid_request"
        cred_b = _cred(admin, headers, pid, good["id"])
        assert cred_b["state"] == "active"
        assert cred_b["last_error_class"] is None
        assert _usage_credentials(operator, headers, run["id"]) == []


def test_round_robin_and_least_used(tmp_path: Path) -> None:
    with _env(tmp_path, **TIMING) as (container, admin, operator, headers, _ws):
        pid = _provider(admin, headers, name="Fake rr", strategy="round_robin", final_text="Ok.")
        a = _credential(admin, headers, pid, label="A", secret="sk-fake-rr-aaaaaaaa")
        b = _credential(admin, headers, pid, label="B", secret="sk-fake-rr-bbbbbbbb")
        used = []
        for _ in range(2):
            run = _run_chat(operator, headers)
            assert run["status"] == "completed"
            used.append(_usage_credentials(operator, headers, run["id"])[0])
        assert used == [a["id"], b["id"]]
        # least_used: pattern A, B, A, B
        pid2 = _provider(admin, headers, name="Fake lu", strategy="least_used", final_text="Ok.")
        a2 = _credential(admin, headers, pid2, label="A2", secret="sk-fake-lu-aaaaaaaa")
        b2 = _credential(admin, headers, pid2, label="B2", secret="sk-fake-lu-bbbbbbbb")
        with container.db.session() as session:
            # disabilita il provider round-robin per far scegliere il secondo
            from myagentd.db.models import Provider

            row = session.get(Provider, pid)
            assert row is not None
            row.enabled = False
            session.commit()
        used_lu = []
        for _ in range(4):
            run = _run_chat(operator, headers)
            assert run["status"] == "completed"
            used_lu.append(_usage_credentials(operator, headers, run["id"])[0])
        assert used_lu == [a2["id"], b2["id"], a2["id"], b2["id"]]


def test_credential_budget_skips_to_next(tmp_path: Path) -> None:
    with _env(tmp_path, **TIMING) as (container, admin, operator, headers, _ws):
        pid = _provider(admin, headers, name="Fake budget", final_text="Ok.")
        cheap = _credential(
            admin,
            headers,
            pid,
            label="A budget minimo",
            secret="sk-fake-budget-a",
            priority=1,
            budget={"max_cost_usd": "0.000001", "window": "month"},
        )
        other = _credential(admin, headers, pid, label="B", secret="sk-fake-budget-b", priority=2)
        run1 = _run_chat(operator, headers)
        assert run1["status"] == "completed"
        assert _usage_credentials(operator, headers, run1["id"]) == [cheap["id"]]
        # Il budget della credenziale A è esaurito → il run 2 usa B
        run2 = _run_chat(operator, headers)
        assert run2["status"] == "completed"
        steps2 = _db_steps(container, run2["id"])
        assert [step["kind"] for step in steps2] == ["llm"]
        assert steps2[0]["input"]["credential_id"] == other["id"]
        assert _usage_credentials(operator, headers, run2["id"]) == [other["id"]]


# ===================================================================== unità sul selettore
def _unit_run(**overrides: Any) -> Any:
    values: dict[str, Any] = {
        "workspace_id": "ws_local",
        "input": {"model": "fake-chat"},
        "conversation_id": None,
        "id": "run_unit",
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def test_selector_priority_model_expiry_lease(tmp_path: Path) -> None:
    with _env(tmp_path, **TIMING) as (container, admin, _operator, headers, _ws):
        pid = _provider(admin, headers, name="Fake sel", default_model="fake-chat")
        # scaduta e modello non ammesso hanno priorità 1 e sono create PRIMA di top:
        # se non fossero filtrate verrebbero scelte al posto di top.
        _credential(
            admin,
            headers,
            pid,
            label="exp",
            secret="sk-fake-sel-exp",
            priority=1,
            expires_at=(utc_now() - timedelta(hours=1)).isoformat(),
        )
        _credential(
            admin,
            headers,
            pid,
            label="other-model",
            secret="sk-fake-sel-om",
            priority=1,
            models=["altro-modello"],
        )
        top = _credential(admin, headers, pid, label="top", secret="sk-fake-sel-top", priority=1)
        mid = _credential(admin, headers, pid, label="mid", secret="sk-fake-sel-mid", priority=2)
        low = _credential(admin, headers, pid, label="low", secret="sk-fake-sel-low", priority=3)
        with container.db.session() as session:
            run = _unit_run()
            target = container.pool.select_target(session, run)
            assert target.credential.id == top["id"]
            assert target.model == "fake-chat"
            # lease attivo su top da un altro holder → salta a mid
            container.pool.release_lease(target.lease_id)
            lease = container.pool.acquire_lease(top["id"], "altro-holder")
            target2 = container.pool.select_target(session, run)
            assert target2.credential.id == mid["id"]
            container.pool.release_lease(target2.lease_id)
            container.pool.release_lease(lease)
            row_mid = session.get(Credential, mid["id"])
            assert row_mid is not None
            row_mid.state = "cooldown"
            row_mid.cooldown_until = utc_now() + timedelta(minutes=5)
            session.flush()
            # top è di nuovo eleggibile (lease rilasciato) → top; poi in cooldown → low
            target3 = container.pool.select_target(session, run)
            assert target3.credential.id == top["id"]
            container.pool.release_lease(target3.lease_id)
            row_top = session.get(Credential, top["id"])
            assert row_top is not None
            row_top.state = "cooldown"
            row_top.cooldown_until = utc_now() + timedelta(minutes=5)
            session.flush()
            target4 = container.pool.select_target(session, run)
            assert target4.credential.id == low["id"]


def test_selector_weighted_round_robin_distribution(tmp_path: Path) -> None:
    with _env(tmp_path, **TIMING) as (container, admin, _operator, headers, _ws):
        pid = _provider(
            admin, headers, name="Fake wrr", strategy="weighted_round_robin", default_model="fake-chat"
        )
        heavy = _credential(
            admin, headers, pid, label="heavy", secret="sk-fake-wrr-heavy", priority=1, weight=3
        )
        light = _credential(
            admin, headers, pid, label="light", secret="sk-fake-wrr-light", priority=1, weight=1
        )
        counts = {heavy["id"]: 0, light["id"]: 0}
        with container.db.session() as session:
            for _ in range(8):
                target = container.pool.select_target(session, _unit_run())
                counts[target.credential.id] += 1
                container.pool.release_lease(target.lease_id)
        assert counts == {heavy["id"]: 6, light["id"]: 2}


def test_selector_sticky_affinity_per_conversation(tmp_path: Path) -> None:
    with _env(tmp_path, **TIMING) as (container, admin, _operator, headers, _ws):
        pid = _provider(admin, headers, name="Fake sticky", strategy="sticky", default_model="fake-chat")
        first = _credential(admin, headers, pid, label="first", secret="sk-fake-sticky-a", priority=1)
        second = _credential(admin, headers, pid, label="second", secret="sk-fake-sticky-b", priority=1)
        with container.db.session() as session:
            conv1 = _unit_run(conversation_id="conv_sticky_1", id="run_s1")
            t1 = container.pool.select_target(session, conv1)
            assert t1.credential.id == first["id"]
            assert (pid, "conv_sticky_1") in container.pool._sticky
            container.pool.release_lease(t1.lease_id)
            # prima in cooldown → stesso conv sceglie la seconda e vi si lega
            row_first = session.get(Credential, first["id"])
            assert row_first is not None
            row_first.state = "cooldown"
            row_first.cooldown_until = utc_now() + timedelta(minutes=5)
            session.flush()
            t2 = container.pool.select_target(session, conv1)
            assert t2.credential.id == second["id"]
            assert container.pool._sticky[(pid, "conv_sticky_1")] == second["id"]
            container.pool.release_lease(t2.lease_id)
            # prima tornata eleggibile: l'affinità con la seconda resta
            row_first.state = "active"
            row_first.cooldown_until = None
            session.flush()
            t3 = container.pool.select_target(session, conv1)
            assert t3.credential.id == second["id"]
            container.pool.release_lease(t3.lease_id)
            # una nuova conversazione parte dalla prima
            t4 = container.pool.select_target(
                session, _unit_run(conversation_id="conv_sticky_2", id="run_s2")
            )
            assert t4.credential.id == first["id"]


# ===================================================================== quota group
def test_quota_group_rpm_and_reset(tmp_path: Path) -> None:
    with _env(tmp_path, **TIMING) as (container, admin, operator, headers, _ws):
        group_resp = admin.post(
            "/api/v1/quota-groups",
            json={"name": "Gruppo RPM", "window": "minute", "rpm_limit": 1},
            headers=headers,
        )
        assert group_resp.status_code == 201, group_resp.text
        group = group_resp.json()
        gid = group["id"]
        assert group["window"] == "minute" and group["rpm_limit"] == 1
        pid = _provider(admin, headers, name="Fake group", final_text="Ok.")
        a = _credential(
            admin, headers, pid, label="A", secret="sk-fake-group-a", priority=1, quota_group_id=gid
        )
        b = _credential(
            admin, headers, pid, label="B", secret="sk-fake-group-b", priority=2, quota_group_id=gid
        )
        view = admin.get(f"/api/v1/quota-groups/{gid}", headers=headers).json()
        assert view["credential_ids"] == sorted([a["id"], b["id"]])
        run1 = _run_chat(operator, headers)
        assert run1["status"] == "completed"
        assert _usage_credentials(operator, headers, run1["id"])[0] == a["id"]
        after = admin.get(f"/api/v1/quota-groups/{gid}", headers=headers).json()
        assert after["consumption"]["rpm_used"] == 1
        assert after["consumption"]["estimated"] is True
        assert after["consumption"]["window_started_at"].endswith("Z")
        assert after["consumption"]["resets_at"].endswith("Z")
        # Tetto di gruppo raggiunto (1 richiesta/minuto): nessuna credenziale eleggibile
        run2 = _run_chat(operator, headers)
        assert run2["status"] == "failed", run2
        assert run2["error"]["code"] == "provider_unavailable"
        # Reset amministrativo dei contatori → il gruppo riparte
        reset = admin.post(
            f"/api/v1/quota-groups/{gid}/reset",
            json={"reason": "sblocco test", "reset_counters": True, "clear_quarantine": False},
            headers=headers,
        )
        assert reset.status_code == 200, reset.text
        body = reset.json()
        assert body["consumption"]["rpm_used"] == 0
        assert body["reset"]["reason"] == "sblocco test"
        assert body["reset"]["reset_counters"] is True and body["reset"]["cleared_credentials"] == 0
        assert body["reset_at"] is not None
        run3 = _run_chat(operator, headers)
        assert run3["status"] == "completed", run3
        with container.db.session() as session:
            audits = list(session.scalars(select(AuditEvent).where(AuditEvent.action == "quota_group.reset")))
        assert len(audits) == 1
        assert audits[0].details["reason"] == "sblocco test"


def test_quota_group_reset_clears_quarantine_and_cooldown(tmp_path: Path) -> None:
    with _env(tmp_path, **TIMING) as (container, admin, operator, headers, _ws):
        group = admin.post(
            "/api/v1/quota-groups",
            json={"name": "Gruppo reset", "window": "hour", "rpm_limit": 100},
            headers=headers,
        ).json()
        gid = group["id"]
        pid = _provider(admin, headers, name="Fake reset", final_text="Ok.")
        bad = _credential(
            admin,
            headers,
            pid,
            label="A rotta",
            secret="sk-fake__err:rate_limit:120",
            priority=1,
            quota_group_id=gid,
        )
        good = _credential(
            admin, headers, pid, label="B buona", secret="sk-fake-reset-b", priority=2, quota_group_id=gid
        )
        run1 = _run_chat(operator, headers)
        assert run1["status"] == "completed"
        assert _usage_credentials(operator, headers, run1["id"]) == [good["id"]]
        assert _cred(admin, headers, pid, bad["id"])["state"] == "cooldown"
        # Sostituisci il segreto della credenziale rotta (rotazione consente anche se in cooldown)
        rotated = admin.post(
            f"/api/v1/providers/{pid}/credentials/{bad['id']}/rotate",
            json={"secret": "sk-fake-reset-a-good"},
            headers=headers,
        )
        assert rotated.status_code == 200, rotated.text
        assert rotated.json()["state"] == "active"
        # Nuova credenziale cooldown per verificare clear_quarantine del reset
        bad2 = _credential(
            admin,
            headers,
            pid,
            label="A2 rotta",
            secret="sk-fake__err:rate_limit:120",
            priority=1,
            quota_group_id=gid,
        )
        with container.db.session() as session:
            row = session.get(Credential, bad2["id"])
            assert row is not None
            row.state = "cooldown"
            row.cooldown_until = utc_now() + timedelta(minutes=5)
            row.last_error_class = "rate_limit"
            session.commit()
        reset = admin.post(
            f"/api/v1/quota-groups/{gid}/reset",
            json={"reason": "pulizia", "reset_counters": False, "clear_quarantine": True},
            headers=headers,
        )
        assert reset.status_code == 200, reset.text
        body = reset.json()
        assert body["reset"]["cleared_credentials"] == 1
        assert body["reset"]["reset_counters"] is False
        cred_after = _cred(admin, headers, pid, bad2["id"])
        assert cred_after["state"] == "active"
        assert cred_after["cooldown_until"] is None
        assert cred_after["last_error_class"] is None


def test_quota_group_crud_etag_delete_and_lease(tmp_path: Path) -> None:
    with _env(tmp_path, **TIMING) as (container, admin, operator, headers, _ws):
        created = admin.post(
            "/api/v1/quota-groups",
            json={
                "name": "Gruppo A",
                "window": "day",
                "rpm_limit": 100,
                "tpm_limit": 5000,
                "budget": {"max_cost_usd": "2.5", "window": "month"},
                "notes": "test",
            },
            headers=headers,
        )
        assert created.status_code == 201, created.text
        group = created.json()
        gid = group["id"]
        assert gid.startswith("qg_")
        assert created.headers["ETag"] == '"1"'
        assert created.headers["Location"] == f"/api/v1/quota-groups/{gid}"
        assert group["name"] == "Gruppo A" and group["window"] == "day"
        assert group["rpm_limit"] == 100 and group["tpm_limit"] == 5000
        assert group["budget"] == {"max_cost_usd": "2.5", "window": "day"}
        assert group["notes"] == "test"
        assert group["reset_at"] is None
        assert group["etag"] == '"1"'
        assert group["consumption"]["rpm_used"] == 0
        assert group["credential_ids"] == []
        # Duplicato → 409
        dup = admin.post(
            "/api/v1/quota-groups",
            json={"name": "Gruppo A", "window": "minute"},
            headers=headers,
        )
        assert dup.status_code == 409 and dup.json()["code"] == "conflict"
        # Validazione schema → 400
        bad = admin.post(
            "/api/v1/quota-groups",
            json={"name": "X", "window": "anno"},
            headers=headers,
        )
        assert bad.status_code == 400 and bad.json()["code"] == "validation_error"
        # Lista
        listing = admin.get("/api/v1/quota-groups", headers=headers).json()
        assert [item["id"] for item in listing["items"]] == [gid]
        assert listing["next_cursor"] is None
        # Dettaglio + ETag
        got = admin.get(f"/api/v1/quota-groups/{gid}", headers=headers)
        assert got.status_code == 200 and got.headers["ETag"] == '"1"'
        assert admin.get("/api/v1/quota-groups/qg_inesistente", headers=headers).status_code == 404
        assert admin.get("/api/v1/quota-groups", headers={}).status_code == 401
        assert operator.get(f"/api/v1/quota-groups/{gid}", headers=headers).status_code == 404
        # PATCH senza If-Match → 412; con If-Match → 200 e versione incrementata
        no_match = admin.patch(f"/api/v1/quota-groups/{gid}", json={"rpm_limit": 7}, headers=headers)
        assert no_match.status_code == 412
        patched = admin.patch(
            f"/api/v1/quota-groups/{gid}",
            json={"rpm_limit": 5, "notes": None},
            headers={**headers, "If-Match": '"1"'},
        )
        assert patched.status_code == 200, patched.text
        assert patched.headers["ETag"] == '"2"'
        patched_body = patched.json()
        assert patched_body["rpm_limit"] == 5 and patched_body["notes"] is None
        assert patched_body["tpm_limit"] == 5000  # campo non inviato → invariato
        # Credenziale collegata → DELETE 409 (con If-Match)
        pid = _provider(admin, headers, name="Fake quota", final_text="Ok.")
        cred = _credential(admin, headers, pid, label="A", secret="sk-fake-quota-a", quota_group_id=gid)
        linked = admin.delete(f"/api/v1/quota-groups/{gid}", headers={**headers, "If-Match": '"2"'})
        assert linked.status_code == 409 and linked.json()["code"] == "conflict"
        # Scollega la credenziale → DELETE 204 (con If-Match)
        unlink = admin.patch(
            f"/api/v1/providers/{pid}/credentials/{cred['id']}",
            json={"quota_group_id": None},
            headers={**headers, "If-Match": cred["etag"]},
        )
        assert unlink.status_code == 200, unlink.text
        deleted = admin.delete(f"/api/v1/quota-groups/{gid}", headers={**headers, "If-Match": '"2"'})
        assert deleted.status_code == 204
        assert admin.get(f"/api/v1/quota-groups/{gid}", headers=headers).status_code == 404
        assert (
            admin.post(f"/api/v1/quota-groups/{gid}/reset", json={"reason": "x"}, headers=headers).status_code
            == 404
        )
        with container.db.session() as session:
            actions = [row.action for row in session.scalars(select(AuditEvent))]
        for expected in ("quota_group.created", "quota_group.updated", "quota_group.deleted"):
            assert expected in actions

        # Lease attivo ⇒ rotazione/eliminazione bloccate (409 conflict)
        lease = container.pool.acquire_lease(cred["id"], "holder-test")
        current = _cred(admin, headers, pid, cred["id"])
        blocked_del = admin.delete(
            f"/api/v1/providers/{pid}/credentials/{cred['id']}",
            headers={**headers, "If-Match": current["etag"]},
        )
        assert blocked_del.status_code == 409 and blocked_del.json()["code"] == "conflict"
        assert "lease" in blocked_del.json()["detail"].lower()
        blocked_rot = admin.post(
            f"/api/v1/providers/{pid}/credentials/{cred['id']}/rotate",
            json={"secret": "sk-fake-quota-rot"},
            headers=headers,
        )
        assert blocked_rot.status_code == 409 and blocked_rot.json()["code"] == "conflict"
        container.pool.release_lease(lease)
        ok_del = admin.delete(
            f"/api/v1/providers/{pid}/credentials/{cred['id']}",
            headers={**headers, "If-Match": current["etag"]},
        )
        assert ok_del.status_code == 204
