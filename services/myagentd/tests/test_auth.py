"""Auth, pairing con conferma, sessioni/refresh, dispositivi, rate limit e audience.

I test usano il flusso HTTP completo su TestClient con peer loopback.
Nessun segreto reale: segreti/token sono generati dal servizio in tmp_path.
"""

from __future__ import annotations

import itertools
import json
import sqlite3
import stat
from datetime import timedelta
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient
from myagentd.api.app import create_admin_app, create_operator_app
from myagentd.auth.tokens import hash_token
from myagentd.core.container import AppContainer, build_container
from myagentd.core.logging import utc_now
from myagentd.db.models import AuditEvent, Device, DeviceSession, IdempotencyKey, PairingRequest
from sqlalchemy import select

from conftest import ADMIN_BASE_URL, LOOPBACK_PEER, make_settings


# --------------------------------------------------------------------- helper
def bootstrap_secret(container: AppContainer) -> str:
    current = container.auth.bootstrap_token()
    assert current is not None, "segreto di bootstrap assente"
    return current[0]


def do_bootstrap(
    admin_client: TestClient,
    container: AppContainer,
    *,
    name: str = "desktop-locale",
    platform: str = "linux",
    idem: str = "boot-1",
) -> dict[str, Any]:
    response = admin_client.post(
        "/api/v1/auth/bootstrap",
        json={
            "bootstrap_secret": bootstrap_secret(container),
            "device": {"name": name, "platform": platform, "app_version": "0.1.0"},
        },
        headers={"Idempotency-Key": idem},
    )
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body


def bearer(tokens: dict[str, Any]) -> dict[str, str]:
    return {"Authorization": f"Bearer {tokens['access_token']}"}


def pair_device(
    admin_client: TestClient,
    operator_client: TestClient,
    admin_tokens: dict[str, Any],
    *,
    name: str = "telefono",
    platform: str = "android",
    require_confirmation: bool = True,
    tag: str = "p1",
) -> tuple[dict[str, Any], dict[str, Any], str]:
    """Esegue start (+ complete, confirm, claim) e ritorna (sessione, token, nonce)."""

    start = admin_client.post(
        "/api/v1/auth/pairing/start",
        json={"ttl_seconds": 120, "label": name, "require_confirmation": require_confirmation},
        headers={**bearer(admin_tokens), "Idempotency-Key": f"start-{tag}"},
    )
    assert start.status_code == 201, start.text
    session: dict[str, Any] = start.json()
    nonce = f"nonce-di-prova-{tag}-1234567890"
    complete = operator_client.post(
        "/api/v1/auth/pairing/complete",
        json={
            "pairing_id": session["pairing_id"],
            "code": session["code"],
            "device": {"name": name, "platform": platform, "app_version": "1.0"},
            "client_nonce": nonce,
        },
        headers={"Idempotency-Key": f"complete-{tag}"},
    )
    assert complete.status_code == 200, complete.text
    if not require_confirmation:
        result = complete.json()
        assert result["status"] == "paired"
        return session, result, nonce
    confirm = admin_client.post(
        f"/api/v1/auth/pairings/{session['pairing_id']}/confirm", headers=bearer(admin_tokens)
    )
    assert confirm.status_code == 204, confirm.text
    claim = operator_client.post(
        f"/api/v1/auth/pairings/{session['pairing_id']}/claim",
        json={"code": session["code"], "client_nonce": nonce},
        headers={"Idempotency-Key": f"claim-{tag}"},
    )
    assert claim.status_code == 200, claim.text
    return session, claim.json(), nonce


def create_direct_session(
    container: AppContainer,
    *,
    device_id: str,
    scopes: list[str],
    token: str = "at_direct_token_1234567890",
    refresh: str = "rt_direct_refresh_1234567890",
    authenticated_at: Any = None,
) -> dict[str, Any]:
    """Crea dispositivo+sessione direttamente nel DB (per test di freschezza)."""

    now = utc_now()
    with container.db.session() as session:
        session.add(
            Device(
                id=device_id,
                workspace_id="ws_local",
                name=f"direct-{device_id}",
                platform="linux",
                app_version="0.1.0",
                scopes=list(scopes),
                status="active",
            )
        )
        session.add(
            DeviceSession(
                id=f"sess_{device_id}",
                device_id=device_id,
                family_id=f"fam_{device_id}",
                access_token_hash=hash_token(token),
                refresh_token_hash=hash_token(refresh),
                access_expires_at=now + timedelta(hours=1),
                refresh_expires_at=now + timedelta(days=1),
                authenticated_at=authenticated_at or now,
                created_at=now,
            )
        )
    return {"access_token": token, "refresh_token": refresh, "device_id": device_id, "scopes": list(scopes)}


def db_checkpoint(container: AppContainer) -> Path:
    con = sqlite3.connect(container.db.db_path)
    try:
        con.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    finally:
        con.close()
    return container.db.db_path


# --------------------------------------------------------------------- bootstrap
def test_bootstrap_secret_file_and_flow(
    admin_client: TestClient, operator_client: TestClient, container: AppContainer
) -> None:
    bootstrap_file = container.paths.runtime_dir / "bootstrap.json"
    assert bootstrap_file.exists()
    assert oct(bootstrap_file.stat().st_mode & 0o777) == "0o600"
    secret = bootstrap_secret(container)
    assert secret.startswith("bts_")
    assert secret in bootstrap_file.read_text(encoding="utf-8")

    # Segreto sbagliato → 403, nessun dispositivo creato, file intatto
    wrong = admin_client.post("/api/v1/auth/bootstrap", json={"bootstrap_secret": "bts_sbagliato"})
    assert wrong.status_code == 403
    assert wrong.json()["code"] == "forbidden"
    assert bootstrap_file.exists()

    tokens = do_bootstrap(admin_client, container)
    assert set(tokens) >= {
        "device_id",
        "access_token",
        "refresh_token",
        "token_type",
        "expires_in",
        "server_version",
    }
    assert tokens["device_id"].startswith("dev_")
    assert tokens["access_token"].startswith("at_")
    assert tokens["refresh_token"].startswith("rt_")
    assert tokens["token_type"] == "Bearer"
    assert tokens["expires_in"] == 900
    assert "admin" in tokens["scopes"]
    # Il segreto monouso viene rimosso dopo il bootstrap
    assert not bootstrap_file.exists()

    # Secondo bootstrap → 409
    again = admin_client.post("/api/v1/auth/bootstrap", json={"bootstrap_secret": secret})
    assert again.status_code == 409
    assert again.json()["code"] == "conflict"

    # /auth/me sul listener admin: audience admin, sessione recente
    me_admin = admin_client.get("/api/v1/auth/me", headers=bearer(tokens))
    assert me_admin.status_code == 200
    body = me_admin.json()
    assert body["device_id"] == tokens["device_id"]
    assert body["audience"] == "admin"
    assert body["scopes"] == ["read", "write", "approve", "admin"]
    assert body["workspace"] == {"id": "ws_local", "name": "Workspace locale"}
    assert body["session"]["interactive_recent"] is True
    assert body["server_version"]

    # Lo stesso token sul listener operatore ha audience operator
    me_op = operator_client.get("/api/v1/auth/me", headers=bearer(tokens))
    assert me_op.status_code == 200
    assert me_op.json()["audience"] == "operator"

    # Lista dispositivi: il dispositivo admin è "current" e senza segreti
    devices = admin_client.get("/api/v1/devices", headers=bearer(tokens))
    assert devices.status_code == 200
    items = devices.json()["items"]
    assert len(items) == 1
    assert items[0]["id"] == tokens["device_id"]
    assert items[0]["current"] is True
    assert items[0]["status"] == "active"
    assert "admin" in items[0]["scopes"]
    assert tokens["access_token"] not in devices.text
    assert tokens["refresh_token"] not in devices.text


def test_bootstrap_only_from_loopback(admin_app: Any, container: AppContainer) -> None:
    remote = TestClient(admin_app, base_url=ADMIN_BASE_URL, client=("10.0.0.7", 40000))
    with remote:
        response = remote.post(
            "/api/v1/auth/bootstrap",
            json={"bootstrap_secret": bootstrap_secret(container)},
        )
    assert response.status_code == 403
    assert response.json()["code"] == "forbidden"
    assert "loopback" in response.json()["detail"]


def test_bootstrap_secret_rotates_when_expired(container: AppContainer) -> None:
    first = bootstrap_secret(container)
    with container.db.session() as session:
        container.auth.ensure_bootstrap_secret(session)
    assert bootstrap_secret(container) == first  # ancora valido: non ruota

    # Segna scaduto il file e rigenera
    path = container.paths.runtime_dir / "bootstrap.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data["expires_at"] = "2000-01-01T00:00:00.000Z"
    path.write_text(json.dumps(data), encoding="utf-8")
    assert container.auth.bootstrap_token() is None
    with container.db.session() as session:
        container.auth.ensure_bootstrap_secret(session)
    second = bootstrap_secret(container)
    assert second != first


# --------------------------------------------------------------------- pairing
def test_pairing_requires_confirmation_flow(
    admin_client: TestClient, operator_client: TestClient, container: AppContainer
) -> None:
    admin_tokens = do_bootstrap(admin_client, container)
    admin_headers = bearer(admin_tokens)

    start = admin_client.post(
        "/api/v1/auth/pairing/start",
        json={"ttl_seconds": 120, "label": "Pixel di Mario"},
        headers={**admin_headers, "Idempotency-Key": "start-1"},
    )
    assert start.status_code == 201, start.text
    session = start.json()
    pairing_id = session["pairing_id"]
    code = session["code"]
    assert pairing_id.startswith("pair_")
    assert len(code) == 9 and code[4] == "-"
    assert session["require_confirmation"] is True
    assert session["status"] == "pending"
    assert session["qr_payload"]["v"] == 1
    assert session["qr_payload"]["pairing_id"] == pairing_id
    assert session["qr_payload"]["code"] == code
    assert session["qr_payload"]["fingerprint"].startswith("sha256:")
    assert session["qr_payload"]["fingerprint"] == session["server"]["fingerprint"]
    assert session["qr_payload"]["server_url"] == session["server"]["url"]
    assert session["expires_at"].endswith("Z")

    # Replay con la stessa Idempotency-Key → stessa sessione
    replay = admin_client.post(
        "/api/v1/auth/pairing/start",
        json={"ttl_seconds": 120, "label": "Pixel di Mario"},
        headers={**admin_headers, "Idempotency-Key": "start-1"},
    )
    assert replay.status_code == 201
    assert replay.json() == session
    # Stessa chiave, body diverso → 409 idempotency_conflict
    conflict = admin_client.post(
        "/api/v1/auth/pairing/start",
        json={"ttl_seconds": 60, "label": "Altro"},
        headers={**admin_headers, "Idempotency-Key": "start-1"},
    )
    assert conflict.status_code == 409
    assert conflict.json()["code"] == "idempotency_conflict"

    nonce = "nonce-nuovo-dispositivo-1234567890"
    complete_body = {
        "pairing_id": pairing_id,
        "code": code.lower(),  # normalizzazione: minuscole senza trattino accettate
        "device": {"name": "Pixel di Mario", "platform": "android", "app_version": "1.0.0"},
        "client_nonce": nonce,
    }
    # Senza Idempotency-Key → 400
    missing = operator_client.post("/api/v1/auth/pairing/complete", json=complete_body)
    assert missing.status_code == 400
    assert missing.json()["code"] == "validation_error"

    complete = operator_client.post(
        "/api/v1/auth/pairing/complete",
        json=complete_body,
        headers={"Idempotency-Key": "complete-1"},
    )
    assert complete.status_code == 200, complete.text
    result = complete.json()
    assert result["status"] == "pending_confirmation"
    assert result["pairing_id"] == pairing_id
    assert result["access_token"] is None
    assert result["refresh_token"] is None
    assert result["device_id"] is None

    # Replay idempotente di complete: stessa risposta, nessun 409
    complete_replay = operator_client.post(
        "/api/v1/auth/pairing/complete",
        json=complete_body,
        headers={"Idempotency-Key": "complete-1"},
    )
    assert complete_replay.status_code == 200
    assert complete_replay.json() == result
    # Nuova chiave sullo stesso pairing pending → 409 pairing_pending
    pending = operator_client.post(
        "/api/v1/auth/pairing/complete",
        json=complete_body,
        headers={"Idempotency-Key": "complete-2"},
    )
    assert pending.status_code == 409
    assert pending.json()["code"] == "pairing_pending"

    # Claim prima della conferma → 409 pairing_not_confirmed, nessun token
    claim_before = operator_client.post(
        f"/api/v1/auth/pairings/{pairing_id}/claim",
        json={"code": code, "client_nonce": nonce},
        headers={"Idempotency-Key": "claim-early"},
    )
    assert claim_before.status_code == 409
    assert claim_before.json()["code"] == "pairing_not_confirmed"
    assert "access_token" not in claim_before.text or claim_before.json().get("access_token") is None

    # L'admin vede nome/piattaforma del dispositivo richiedente, mai il codice
    listing = admin_client.get("/api/v1/auth/pairings", headers=admin_headers)
    assert listing.status_code == 200
    assert code not in listing.text
    page = listing.json()
    assert page["next_cursor"] is None
    entry = next(item for item in page["items"] if item["pairing_id"] == pairing_id)
    assert entry["status"] == "pending_confirmation"
    assert entry["require_confirmation"] is True
    assert entry["requesting_device"] == {
        "name": "Pixel di Mario",
        "platform": "android",
        "app_version": "1.0.0",
    }
    assert entry["device_id"] is None

    # Conferma admin → 204; ripetuta → 204 idempotente
    confirm = admin_client.post(f"/api/v1/auth/pairings/{pairing_id}/confirm", headers=admin_headers)
    assert confirm.status_code == 204
    confirm_again = admin_client.post(f"/api/v1/auth/pairings/{pairing_id}/confirm", headers=admin_headers)
    assert confirm_again.status_code == 204
    assert (
        admin_client.post("/api/v1/auth/pairings/pair_inesistente/confirm", headers=admin_headers).status_code
        == 404
    )

    # Il dispositivo ora è registrato con scope operatore
    devices = admin_client.get("/api/v1/devices", headers=admin_headers).json()["items"]
    paired = next(item for item in devices if item["name"] == "Pixel di Mario")
    assert paired["status"] == "active"
    assert paired["scopes"] == ["read", "write", "approve"]
    assert paired["current"] is False

    # Claim: emette access + refresh token SOLO ora
    claim = operator_client.post(
        f"/api/v1/auth/pairings/{pairing_id}/claim",
        json={"code": code, "client_nonce": nonce},
        headers={"Idempotency-Key": "claim-1"},
    )
    assert claim.status_code == 200, claim.text
    tokens = claim.json()
    assert tokens["device_id"] == paired["id"]
    assert tokens["token_type"] == "Bearer"
    assert tokens["scopes"] == ["read", "write", "approve"]
    assert tokens["access_token"].startswith("at_")
    assert tokens["refresh_token"].startswith("rt_")

    # Replay claim con stessa chiave → stessi token; nuova chiave → 409 conflict
    claim_replay = operator_client.post(
        f"/api/v1/auth/pairings/{pairing_id}/claim",
        json={"code": code, "client_nonce": nonce},
        headers={"Idempotency-Key": "claim-1"},
    )
    assert claim_replay.status_code == 200
    assert claim_replay.json() == tokens
    claim_again = operator_client.post(
        f"/api/v1/auth/pairings/{pairing_id}/claim",
        json={"code": code, "client_nonce": nonce},
        headers={"Idempotency-Key": "claim-2"},
    )
    assert claim_again.status_code == 409
    assert claim_again.json()["code"] == "conflict"

    # Il nuovo dispositivo è operatore: niente route admin
    me = operator_client.get("/api/v1/auth/me", headers=bearer(tokens))
    assert me.status_code == 200
    assert me.json()["audience"] == "operator"
    assert me.json()["scopes"] == ["read", "write", "approve"]
    assert admin_client.get("/api/v1/devices", headers=bearer(tokens)).status_code == 403
    assert (
        admin_client.post(
            "/api/v1/auth/pairing/start",
            json={"ttl_seconds": 120},
            headers={**bearer(tokens), "Idempotency-Key": "nope"},
        ).status_code
        == 403
    )
    # Le route admin non esistono proprio sul listener operatore
    assert operator_client.get("/api/v1/devices", headers=bearer(tokens)).status_code == 404

    # Lista pairing: completed
    final = admin_client.get("/api/v1/auth/pairings", headers=admin_headers).json()
    done = next(item for item in final["items"] if item["pairing_id"] == pairing_id)
    assert done["status"] == "completed"
    assert done["device_id"] == paired["id"]


def test_pairing_without_confirmation_emits_tokens(
    admin_client: TestClient, operator_client: TestClient, container: AppContainer
) -> None:
    admin_tokens = do_bootstrap(admin_client, container)
    session, result, _nonce = pair_device(
        admin_client,
        operator_client,
        admin_tokens,
        name="tablet",
        platform="android",
        require_confirmation=False,
        tag="noconf",
    )
    assert result["status"] == "paired"
    assert result["device_id"].startswith("dev_")
    assert result["access_token"].startswith("at_")
    assert result["refresh_token"].startswith("rt_")
    assert result["token_type"] == "Bearer"
    assert result["expires_in"] == 900
    tokens = {
        "access_token": result["access_token"],
        "refresh_token": result["refresh_token"],
    }
    me = operator_client.get("/api/v1/auth/me", headers=bearer(tokens))
    assert me.status_code == 200
    assert me.json()["scopes"] == ["read", "write", "approve"]
    # Il pairing risulta completato; claim non è necessario e non è possibile
    claim = operator_client.post(
        f"/api/v1/auth/pairings/{session['pairing_id']}/claim",
        json={"code": session["code"], "client_nonce": _nonce},
        headers={"Idempotency-Key": "claim-noconf"},
    )
    assert claim.status_code == 409


def test_pairing_wrong_codes_and_expiry(
    admin_client: TestClient, operator_client: TestClient, container: AppContainer
) -> None:
    admin_tokens = do_bootstrap(admin_client, container)
    admin_headers = bearer(admin_tokens)
    start = admin_client.post(
        "/api/v1/auth/pairing/start",
        json={"ttl_seconds": 60},
        headers={**admin_headers, "Idempotency-Key": "start-exp"},
    ).json()
    pairing_id = start["pairing_id"]
    body = {
        "pairing_id": pairing_id,
        "code": "ZZZZ-ZZZZ",
        "device": {"name": "x", "platform": "android", "app_version": "1"},
        "client_nonce": "nonce-1234567890-xyz",
    }
    wrong = operator_client.post(
        "/api/v1/auth/pairing/complete", json=body, headers={"Idempotency-Key": "c-wrong"}
    )
    assert wrong.status_code == 410
    assert wrong.json()["code"] == "pairing_expired"
    unknown = operator_client.post(
        "/api/v1/auth/pairing/complete",
        json={**body, "pairing_id": "pair_inesistente"},
        headers={"Idempotency-Key": "c-unknown"},
    )
    assert unknown.status_code == 410

    # Claim su pairing sconosciuto → 410
    claim_unknown = operator_client.post(
        "/api/v1/auth/pairings/pair_inesistente/claim",
        json={"code": start["code"], "client_nonce": "nonce-1234567890-xyz"},
        headers={"Idempotency-Key": "cl-unknown"},
    )
    assert claim_unknown.status_code == 410

    # Scadenza: completa pending, poi retrodata expires_at
    complete = operator_client.post(
        "/api/v1/auth/pairing/complete",
        json={**body, "code": start["code"]},
        headers={"Idempotency-Key": "c-ok"},
    )
    assert complete.status_code == 200
    with container.db.session() as session:
        row = session.get(PairingRequest, pairing_id)
        assert row is not None
        row.expires_at = utc_now() - timedelta(seconds=5)
    expired_confirm = admin_client.post(f"/api/v1/auth/pairings/{pairing_id}/confirm", headers=admin_headers)
    assert expired_confirm.status_code == 410
    assert expired_confirm.json()["code"] == "pairing_expired"
    expired_claim = operator_client.post(
        f"/api/v1/auth/pairings/{pairing_id}/claim",
        json={"code": start["code"], "client_nonce": "nonce-1234567890-xyz"},
        headers={"Idempotency-Key": "cl-exp"},
    )
    assert expired_claim.status_code == 410
    listing = admin_client.get("/api/v1/auth/pairings", headers=admin_headers).json()
    entry = next(item for item in listing["items"] if item["pairing_id"] == pairing_id)
    assert entry["status"] == "expired"


def test_confirm_before_complete_is_conflict(admin_client: TestClient, container: AppContainer) -> None:
    admin_tokens = do_bootstrap(admin_client, container)
    start = admin_client.post(
        "/api/v1/auth/pairing/start",
        json={"ttl_seconds": 120},
        headers={**bearer(admin_tokens), "Idempotency-Key": "start-c"},
    ).json()
    response = admin_client.post(
        f"/api/v1/auth/pairings/{start['pairing_id']}/confirm", headers=bearer(admin_tokens)
    )
    assert response.status_code == 409
    assert response.json()["code"] == "conflict"


def test_pairing_cancel_paths(
    admin_client: TestClient, operator_client: TestClient, container: AppContainer
) -> None:
    admin_tokens = do_bootstrap(admin_client, container)
    admin_headers = bearer(admin_tokens)

    # Annullamento dal richiedente con code+nonce (senza sessione admin)
    session, _result, _nonce = pair_device(
        admin_client,
        operator_client,
        admin_tokens,
        name="da-annullare",
        require_confirmation=True,
        tag="cancel",
    )
    # Qui il pairing è già completed → cancel 409
    completed_cancel = admin_client.post(
        f"/api/v1/auth/pairings/{session['pairing_id']}/cancel", headers=admin_headers
    )
    assert completed_cancel.status_code == 409
    assert completed_cancel.json()["code"] == "conflict"

    # Nuovo pairing: complete (pending_confirmation), poi cancel dal richiedente
    start = admin_client.post(
        "/api/v1/auth/pairing/start",
        json={"ttl_seconds": 120},
        headers={**admin_headers, "Idempotency-Key": "start-cancel2"},
    ).json()
    pid = start["pairing_id"]
    code = start["code"]
    nonce2 = "nonce-cancel-1234567890"
    operator_client.post(
        "/api/v1/auth/pairing/complete",
        json={
            "pairing_id": pid,
            "code": code,
            "device": {"name": "annulla", "platform": "android", "app_version": "1"},
            "client_nonce": nonce2,
        },
        headers={"Idempotency-Key": "c-cancel2"},
    )
    # Senza body né sessione → 403
    assert operator_client.post(f"/api/v1/auth/pairings/{pid}/cancel").status_code == 403
    # Nonce sbagliato → 403
    wrong_nonce = operator_client.post(
        f"/api/v1/auth/pairings/{pid}/cancel",
        json={"code": code, "client_nonce": "nonce-sbagliato-1234567890"},
    )
    assert wrong_nonce.status_code == 403
    ok = operator_client.post(
        f"/api/v1/auth/pairings/{pid}/cancel", json={"code": code, "client_nonce": nonce2}
    )
    assert ok.status_code == 204
    # Idempotente
    assert (
        operator_client.post(
            f"/api/v1/auth/pairings/{pid}/cancel", json={"code": code, "client_nonce": nonce2}
        ).status_code
        == 204
    )
    # Conferma, claim e complete dopo cancel → 409 conflict
    assert admin_client.post(f"/api/v1/auth/pairings/{pid}/confirm", headers=admin_headers).status_code == 409
    assert (
        operator_client.post(
            f"/api/v1/auth/pairings/{pid}/claim",
            json={"code": code, "client_nonce": nonce2},
            headers={"Idempotency-Key": "cl-cancel2"},
        ).status_code
        == 409
    )
    assert (
        operator_client.post(
            "/api/v1/auth/pairing/complete",
            json={
                "pairing_id": pid,
                "code": code,
                "device": {"name": "x", "platform": "android", "app_version": "1"},
                "client_nonce": nonce2,
            },
            headers={"Idempotency-Key": "c-cancel3"},
        ).status_code
        == 409
    )
    # Annullamento da admin di un pairing pending_confirmation
    start2 = admin_client.post(
        "/api/v1/auth/pairing/start",
        json={"ttl_seconds": 120},
        headers={**admin_headers, "Idempotency-Key": "start-cancel3"},
    ).json()
    operator_client.post(
        "/api/v1/auth/pairing/complete",
        json={
            "pairing_id": start2["pairing_id"],
            "code": start2["code"],
            "device": {"name": "annulla2", "platform": "android", "app_version": "1"},
            "client_nonce": "nonce-cancel-3-1234567890",
        },
        headers={"Idempotency-Key": "c-cancel4"},
    )
    admin_cancel = admin_client.post(
        f"/api/v1/auth/pairings/{start2['pairing_id']}/cancel", headers=admin_headers
    )
    assert admin_cancel.status_code == 204
    assert (
        admin_client.post("/api/v1/auth/pairings/pair_inesistente/cancel", headers=admin_headers).status_code
        == 404
    )


# --------------------------------------------------------------------- sessioni
def test_refresh_rotation_and_reuse_detection(
    admin_client: TestClient, operator_client: TestClient, container: AppContainer
) -> None:
    tokens1 = do_bootstrap(admin_client, container)
    first = operator_client.post("/api/v1/auth/refresh", json={"refresh_token": tokens1["refresh_token"]})
    assert first.status_code == 200, first.text
    tokens2 = first.json()
    assert tokens2["access_token"] != tokens1["access_token"]
    assert tokens2["refresh_token"] != tokens1["refresh_token"]
    assert tokens2["device_id"] == tokens1["device_id"]
    assert tokens2["scopes"] == tokens1["scopes"]

    # Il vecchio access token è invalidato dalla rotazione
    assert operator_client.get("/api/v1/auth/me", headers=bearer(tokens1)).status_code == 401
    # Il nuovo funziona
    assert operator_client.get("/api/v1/auth/me", headers=bearer(tokens2)).status_code == 200

    # Corpo o token invalidi → 401
    bad = operator_client.post("/api/v1/auth/refresh", json={"refresh_token": "rt_invalido"})
    assert bad.status_code == 401
    assert bad.json()["code"] == "unauthenticated"

    # Riuso di un refresh già ruotato → 401 e revoca della famiglia
    reuse = operator_client.post("/api/v1/auth/refresh", json={"refresh_token": tokens1["refresh_token"]})
    assert reuse.status_code == 401
    assert reuse.json()["code"] == "unauthenticated"
    assert "revocata" in reuse.json()["detail"]
    assert operator_client.get("/api/v1/auth/me", headers=bearer(tokens2)).status_code == 401
    assert (
        operator_client.post(
            "/api/v1/auth/refresh", json={"refresh_token": tokens2["refresh_token"]}
        ).status_code
        == 401
    )

    # Audit del riuso con hash chain coerente
    with container.db.session() as session:
        events = list(session.scalars(select(AuditEvent).order_by(AuditEvent.seq)))
    actions = [event.action for event in events]
    assert "auth.bootstrap" in actions
    assert "auth.session.refreshed" in actions
    assert "auth.session.refresh_reuse" in actions
    for previous, current in itertools.pairwise(events):
        assert current.prev_hash == previous.hash


def test_refresh_successive_rotations_and_logout(
    admin_client: TestClient, operator_client: TestClient, container: AppContainer
) -> None:
    tokens = do_bootstrap(admin_client, container)
    for _ in range(2):
        rotated = operator_client.post(
            "/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]}
        )
        assert rotated.status_code == 200
        tokens = rotated.json()
    assert operator_client.get("/api/v1/auth/me", headers=bearer(tokens)).status_code == 200

    logout = operator_client.post("/api/v1/auth/logout", headers=bearer(tokens))
    assert logout.status_code == 204
    assert operator_client.get("/api/v1/auth/me", headers=bearer(tokens)).status_code == 401
    assert (
        operator_client.post(
            "/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]}
        ).status_code
        == 401
    )
    # Logout senza token → 401
    assert operator_client.post("/api/v1/auth/logout").status_code == 401


def test_bearer_header_validation(operator_client: TestClient) -> None:
    assert operator_client.get("/api/v1/auth/me").status_code == 401
    basic = operator_client.get("/api/v1/auth/me", headers={"Authorization": "Basic abc"})
    assert basic.status_code == 401
    assert basic.json()["code"] == "unauthenticated"
    empty = operator_client.get("/api/v1/auth/me", headers={"Authorization": "Bearer "})
    assert empty.status_code == 401
    bad = operator_client.get("/api/v1/auth/me", headers={"Authorization": "Bearer at_sbagliato"})
    assert bad.status_code == 401
    assert bad.json()["code"] == "unauthenticated"


def test_admin_session_freshness_is_not_renewed_by_refresh(
    admin_client: TestClient, operator_client: TestClient, container: AppContainer
) -> None:
    tokens = do_bootstrap(admin_client, container)
    with container.db.session() as session:
        rows = list(session.scalars(select(DeviceSession)))
        original = rows[0].authenticated_at
        for row in rows:
            row.authenticated_at = utc_now() - timedelta(
                seconds=container.settings.admin_recent_seconds + 120
            )
    stale = admin_client.get("/api/v1/devices", headers=bearer(tokens))
    assert stale.status_code == 403
    assert stale.json()["code"] == "forbidden"
    assert "recente" in stale.json()["detail"]
    me = operator_client.get("/api/v1/auth/me", headers=bearer(tokens)).json()
    assert me["session"]["interactive_recent"] is False

    # Refresh (sul listener operatore) ruota i token ma NON rinnova la freschezza
    refreshed = operator_client.post("/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert refreshed.status_code == 200
    new_tokens = refreshed.json()
    again = admin_client.get("/api/v1/devices", headers=bearer(new_tokens))
    assert again.status_code == 403
    assert again.json()["code"] == "forbidden"
    me_after = operator_client.get("/api/v1/auth/me", headers=bearer(new_tokens)).json()
    assert me_after["session"]["interactive_recent"] is False

    # La rotazione eredita authenticated_at dalla famiglia
    with container.db.session() as session:
        rows = list(session.scalars(select(DeviceSession)))
    assert len(rows) == 2
    assert rows[0].authenticated_at == rows[1].authenticated_at
    assert rows[0].created_at != rows[1].created_at
    assert rows[0].authenticated_at != original

    # Una nuova sessione admin (nuova autenticazione interattiva) è "recente"
    fresh = create_direct_session(
        container, device_id="dev_fresh_admin", scopes=["read", "write", "approve", "admin"]
    )
    assert admin_client.get("/api/v1/devices", headers=bearer(fresh)).status_code == 200
    me_fresh = operator_client.get("/api/v1/auth/me", headers=bearer(fresh)).json()
    assert me_fresh["session"]["interactive_recent"] is True


def test_last_active_admin_cannot_be_revoked(
    admin_client: TestClient, operator_client: TestClient, container: AppContainer
) -> None:
    tokens = do_bootstrap(admin_client, container)
    admin_id = tokens["device_id"]
    admin_headers = bearer(tokens)

    # Ultimo admin attivo: DELETE e alias /revoke → 409 conflict, dispositivo intatto
    for response in (
        admin_client.delete(f"/api/v1/devices/{admin_id}", headers=admin_headers),
        admin_client.post(f"/api/v1/devices/{admin_id}/revoke", headers=admin_headers),
    ):
        assert response.status_code == 409
        assert response.json()["code"] == "conflict"
        assert "ultimo dispositivo admin" in response.json()["detail"]
    assert operator_client.get("/api/v1/auth/me", headers=admin_headers).status_code == 200
    assert admin_client.get("/api/v1/devices", headers=admin_headers).json()["items"][0]["status"] == "active"

    # Con un secondo admin attivo la revoca è consentita...
    with container.db.session() as session:
        session.add(
            Device(
                id="dev_secondo_admin",
                workspace_id="ws_local",
                name="secondo-admin",
                platform="linux",
                app_version="0.1.0",
                scopes=["read", "write", "approve", "admin"],
                status="active",
            )
        )
        session.add(
            Device(
                id="dev_operatore",
                workspace_id="ws_local",
                name="operatore",
                platform="android",
                app_version="1.0",
                scopes=["read", "write", "approve"],
                status="active",
            )
        )
    assert admin_client.delete("/api/v1/devices/dev_secondo_admin", headers=admin_headers).status_code == 204
    # ...ma ora il primo admin è di nuovo l'ultimo: non revocabile
    last = admin_client.delete(f"/api/v1/devices/{admin_id}", headers=admin_headers)
    assert last.status_code == 409
    assert last.json()["code"] == "conflict"
    assert operator_client.get("/api/v1/auth/me", headers=admin_headers).status_code == 200
    # Un dispositivo non-admin resta revocabile senza vincoli di "ultimo admin"
    assert admin_client.delete("/api/v1/devices/dev_operatore", headers=admin_headers).status_code == 204


def test_device_revocation_invalidates_sessions(
    admin_client: TestClient, operator_client: TestClient, container: AppContainer
) -> None:
    admin_tokens = do_bootstrap(admin_client, container)
    _session, op_tokens, _nonce = pair_device(
        admin_client, operator_client, admin_tokens, name="da-revocare", tag="rev"
    )
    op_device_id = op_tokens["device_id"]
    assert operator_client.get("/api/v1/auth/me", headers=bearer(op_tokens)).status_code == 200

    revoke = admin_client.delete(f"/api/v1/devices/{op_device_id}", headers=bearer(admin_tokens))
    assert revoke.status_code == 204
    assert operator_client.get("/api/v1/auth/me", headers=bearer(op_tokens)).status_code == 401
    assert (
        operator_client.post(
            "/api/v1/auth/refresh", json={"refresh_token": op_tokens["refresh_token"]}
        ).status_code
        == 401
    )
    devices = admin_client.get("/api/v1/devices", headers=bearer(admin_tokens)).json()["items"]
    revoked = next(item for item in devices if item["id"] == op_device_id)
    assert revoked["status"] == "revoked"

    # Idempotente e alias /revoke; dispositivo inesistente → 404
    assert (
        admin_client.delete(f"/api/v1/devices/{op_device_id}", headers=bearer(admin_tokens)).status_code
        == 204
    )
    assert (
        admin_client.post(f"/api/v1/devices/{op_device_id}/revoke", headers=bearer(admin_tokens)).status_code
        == 204
    )
    assert (
        admin_client.delete("/api/v1/devices/dev_inesistente", headers=bearer(admin_tokens)).status_code
        == 404
    )

    with container.db.session() as session:
        device = session.get(Device, op_device_id)
        assert device is not None and device.status == "revoked"
        actions = [row.action for row in session.scalars(select(AuditEvent))]
        assert "auth.device.revoked" in actions


# --------------------------------------------------------------------- idempotenza/sicurezza
def test_idempotency_responses_are_encrypted_and_never_plaintext(
    admin_client: TestClient, operator_client: TestClient, container: AppContainer
) -> None:
    admin_tokens = do_bootstrap(admin_client, container)
    session, tokens, nonce = pair_device(admin_client, operator_client, admin_tokens, name="idem", tag="idem")
    code = session["code"]

    with container.db.session() as session_db:
        rows = list(session_db.scalars(select(IdempotencyKey)))
        assert rows
        for row in rows:
            if row.response_body is not None:
                assert isinstance(row.response_body, dict)
                assert row.response_body.get("__enc__") == 1
                assert "access_token" not in row.response_body
                assert "code" not in row.response_body

    db_file = db_checkpoint(container)
    raw = db_file.read_bytes()
    for secret in (
        code,
        code.replace("-", ""),
        tokens["access_token"],
        tokens["refresh_token"],
        nonce,
        admin_tokens["access_token"],
    ):
        assert secret.encode() not in raw, f"segreto in chiaro nel DB: {secret[:8]}…"


def test_audit_trail_has_no_secrets(
    admin_client: TestClient, operator_client: TestClient, container: AppContainer
) -> None:
    admin_tokens = do_bootstrap(admin_client, container)
    session, tokens, nonce = pair_device(
        admin_client, operator_client, admin_tokens, name="audit", tag="audit"
    )
    rotated = operator_client.post(
        "/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]}
    ).json()
    operator_client.post("/api/v1/auth/logout", headers=bearer(rotated))

    with container.db.session() as session_db:
        events = list(session_db.scalars(select(AuditEvent).order_by(AuditEvent.seq)))
    actions = [event.action for event in events]
    for expected in (
        "auth.bootstrap",
        "auth.pairing.started",
        "auth.pairing.completed",
        "auth.pairing.confirmed",
        "auth.pairing.claimed",
        "auth.session.refreshed",
        "auth.logout",
    ):
        assert expected in actions, expected
    serialized = json.dumps([event.details for event in events], ensure_ascii=False)
    for secret in (
        session["code"],
        nonce,
        tokens["access_token"],
        tokens["refresh_token"],
        admin_tokens["access_token"],
        admin_tokens["refresh_token"],
        bootstrap_secret(container) if container.auth.bootstrap_token() else "bts_non_presente",
    ):
        assert secret not in serialized


# --------------------------------------------------------------------- rate limit
def test_pairing_start_rate_limit(tmp_path: Path) -> None:
    settings = make_settings(tmp_path, rate_limit_pairing_start_per_minute=2)
    container = build_container(settings, configure_logs=False)
    try:
        admin_app = create_admin_app(container)
        with TestClient(admin_app, base_url=ADMIN_BASE_URL, client=LOOPBACK_PEER) as admin:
            tokens = do_bootstrap(admin, container)
            headers = bearer(tokens)
            for index in range(2):
                ok = admin.post(
                    "/api/v1/auth/pairing/start",
                    json={"ttl_seconds": 120},
                    headers={**headers, "Idempotency-Key": f"start-rl-{index}"},
                )
                assert ok.status_code == 201
            limited = admin.post(
                "/api/v1/auth/pairing/start",
                json={"ttl_seconds": 120},
                headers={**headers, "Idempotency-Key": "start-rl-3"},
            )
            assert limited.status_code == 429
            assert limited.json()["code"] == "pairing_rate_limited"
            assert int(limited.headers["Retry-After"]) >= 1
            assert limited.headers["X-RateLimit-Limit"] == "2"
            assert limited.headers["X-RateLimit-Remaining"] == "0"
            assert "X-RateLimit-Reset" in limited.headers
    finally:
        container.close()


def test_pairing_attempt_limit_and_auth_rate_limit(tmp_path: Path) -> None:
    # Il bucket auth del pairing è per sessione di pairing (non più condiviso per
    # peer dietro proxy): con auth=3 il primo limite che scatta è quello dei
    # tentativi falliti per pairing.
    settings = make_settings(tmp_path, rate_limit_pairing_attempts=2, rate_limit_auth_per_minute=3)
    container = build_container(settings, configure_logs=False)
    try:
        admin = TestClient(create_admin_app(container), base_url=ADMIN_BASE_URL, client=LOOPBACK_PEER)
        operator = TestClient(
            create_operator_app(container), base_url="http://127.0.0.1:8765", client=LOOPBACK_PEER
        )
        with admin, operator:
            tokens = do_bootstrap(admin, container)
            # bootstrap ha consumato 1 dei 2 slot del bucket auth
            session = admin.post(
                "/api/v1/auth/pairing/start",
                json={"ttl_seconds": 120},
                headers={**bearer(tokens), "Idempotency-Key": "start-att"},
            ).json()
            pid = session["pairing_id"]
            body = {
                "pairing_id": pid,
                "code": "ZZZZ-ZZZZ",
                "device": {"name": "x", "platform": "android", "app_version": "1"},
                "client_nonce": "nonce-1234567890-att",
            }
            # 1° tentativo: check pairing ok (non consuma), auth bucket 1° slot, fallisce → record
            first = operator.post(
                "/api/v1/auth/pairing/complete", json=body, headers={"Idempotency-Key": "att-1"}
            )
            assert first.status_code == 410
            # 2° tentativo: auth bucket 2° slot, pairing attempts ancora 1 → fallisce → record
            second = operator.post(
                "/api/v1/auth/pairing/complete", json=body, headers={"Idempotency-Key": "att-2"}
            )
            assert second.status_code == 410
            # 3° tentativo: pairing attempts arrivati a 2 → 429 pairing_rate_limited
            third = operator.post(
                "/api/v1/auth/pairing/complete", json=body, headers={"Idempotency-Key": "att-3"}
            )
            assert third.status_code == 429
            assert third.json()["code"] == "pairing_rate_limited"
            assert "Retry-After" in third.headers
    finally:
        container.close()


def test_refresh_rate_limit(tmp_path: Path) -> None:
    settings = make_settings(tmp_path, rate_limit_auth_per_minute=2)
    container = build_container(settings, configure_logs=False)
    try:
        admin = TestClient(create_admin_app(container), base_url=ADMIN_BASE_URL, client=LOOPBACK_PEER)
        operator = TestClient(
            create_operator_app(container), base_url="http://127.0.0.1:8765", client=LOOPBACK_PEER
        )
        with admin, operator:
            do_bootstrap(admin, container)  # consuma 1/2 del bucket del peer
            # F-10: un token sconosciuto ha un proprio shard (non il peer).
            first = operator.post("/api/v1/auth/refresh", json={"refresh_token": "rt_invalido"})
            assert first.status_code == 401
            second = operator.post("/api/v1/auth/refresh", json={"refresh_token": "rt_invalido"})
            assert second.status_code == 401
            third = operator.post("/api/v1/auth/refresh", json={"refresh_token": "rt_invalido"})
            assert third.status_code == 429
            assert third.json()["code"] == "rate_limited"
            assert third.headers["X-RateLimit-Limit"] == "2"
            assert "Retry-After" in third.headers
            # Un token sconosciuto diverso non condivide il bucket del primo.
            other = operator.post("/api/v1/auth/refresh", json={"refresh_token": "rt_invalido-2"})
            assert other.status_code == 401
    finally:
        container.close()


# --------------------------------------------------------------------- status/openapi/audience
def test_status_and_openapi_require_auth(
    admin_client: TestClient, operator_client: TestClient, container: AppContainer
) -> None:
    for client in (operator_client, admin_client):
        status = client.get("/api/v1/status")
        assert status.status_code == 401
        assert status.json()["code"] == "unauthenticated"
        openapi = client.get("/api/v1/openapi.json")
        assert openapi.status_code == 401

    tokens = do_bootstrap(admin_client, container)
    status = operator_client.get("/api/v1/status", headers=bearer(tokens))
    assert status.status_code == 200
    body = status.json()
    assert body["status"] == "ok"
    assert body["api_version"] == "v1"
    assert body["demo_mode"] is False
    assert body["database"]["ok"] is True
    assert body["database"]["schema_version"]
    assert body["service"] == {"state": "running"}
    assert body["providers"] == []
    assert body["queues"] == []
    assert body["scheduler"]["running"] is False
    assert "vault" not in status.text.lower()
    assert "passphrase" not in status.text.lower()

    # /openapi.json serve il contratto versionato docs/api/openapi.yaml (non lo
    # schema auto-generato di FastAPI): path relativi al base URL /api/v1.
    op_doc = operator_client.get("/api/v1/openapi.json", headers=bearer(tokens)).json()
    assert op_doc["openapi"].startswith("3.1")
    assert op_doc["info"]["title"] == "mYagent API"
    op_paths = op_doc["paths"]
    assert "/health" in op_paths
    assert "/auth/pairing/complete" in op_paths
    assert "/auth/bootstrap" in op_paths
    assert "/devices" in op_paths
    assert "servers" in op_doc

    admin_doc = admin_client.get("/api/v1/openapi.json", headers=bearer(tokens)).json()
    assert admin_doc["info"]["version"] == op_doc["info"]["version"]
    assert admin_doc["paths"].keys() == op_paths.keys()
    assert "/models" in op_paths
    assert "/runs" in op_paths


def test_openapi_can_be_disabled(tmp_path: Path) -> None:
    settings = make_settings(tmp_path, openapi_enabled=False)
    container = build_container(settings, configure_logs=False)
    try:
        admin = TestClient(create_admin_app(container), base_url=ADMIN_BASE_URL, client=LOOPBACK_PEER)
        with admin:
            tokens = do_bootstrap(admin, container)
            assert admin.get("/api/v1/status", headers=bearer(tokens)).status_code == 200
            disabled = admin.get("/api/v1/openapi.json", headers=bearer(tokens))
            assert disabled.status_code == 404
            assert disabled.json()["code"] == "not_found"
    finally:
        container.close()


# --------------------------------------------------------------------- step-up admin
def test_admin_step_up_renews_interactive_recent(
    admin_client: TestClient, operator_client: TestClient, container: AppContainer
) -> None:
    tokens = do_bootstrap(admin_client, container)
    admin_headers = bearer(tokens)
    stale_seconds = container.settings.admin_recent_seconds + 120
    with container.db.session() as session:
        for row in session.scalars(select(DeviceSession)):
            row.authenticated_at = utc_now() - timedelta(seconds=stale_seconds)
    assert admin_client.get("/api/v1/devices", headers=admin_headers).status_code == 403

    # Nessun token attivo → 403 reauth_token_invalid (stesso esito di scaduto/invalido/riuso)
    no_token = admin_client.post(
        "/api/v1/auth/step-up", json={"reauth_token": "rts_qualsiasi"}, headers=admin_headers
    )
    assert no_token.status_code == 403
    assert no_token.json()["code"] == "reauth_token_invalid"
    assert "admin-token" in no_token.json()["action"]
    # Body mancante → 400 validation_error
    assert admin_client.post("/api/v1/auth/step-up", headers=admin_headers).status_code == 400

    # CLI locale: token monouso in runtime dir, file 0600
    token, _expires = container.auth.issue_admin_reauth_token()
    assert token.startswith("rts_")
    reauth_file = container.paths.runtime_dir / "admin-token.json"
    assert reauth_file.exists()
    assert stat.S_IMODE(reauth_file.stat().st_mode) == 0o600
    assert token in reauth_file.read_text(encoding="utf-8")

    # Token sbagliato → 403 ma il token valido resta utilizzabile
    wrong = admin_client.post(
        "/api/v1/auth/step-up", json={"reauth_token": "rts_sbagliato"}, headers=admin_headers
    )
    assert wrong.status_code == 403
    assert wrong.json()["code"] == "reauth_token_invalid"
    assert wrong.json()["detail"] == no_token.json()["detail"]  # nessun oracolo
    assert reauth_file.exists()

    ok = admin_client.post("/api/v1/auth/step-up", json={"reauth_token": token}, headers=admin_headers)
    assert ok.status_code == 200, ok.text
    body = ok.json()
    assert set(body) == {"reauthenticated", "authenticated_at", "admin_recent_until"}
    assert body["reauthenticated"] is True
    assert body["authenticated_at"].endswith("Z")
    assert body["admin_recent_until"].endswith("Z")
    # Token monouso: file rimosso, riuso → 403
    assert not reauth_file.exists()
    reuse = admin_client.post("/api/v1/auth/step-up", json={"reauth_token": token}, headers=admin_headers)
    assert reuse.status_code == 403
    # L'azione admin è di nuovo consentita; /auth/me riporta recente
    assert admin_client.get("/api/v1/devices", headers=admin_headers).status_code == 200
    me = operator_client.get("/api/v1/auth/me", headers=admin_headers).json()
    assert me["session"]["interactive_recent"] is True

    # Il refresh da solo NON rinnova la freschezza
    with container.db.session() as session:
        for row in session.scalars(select(DeviceSession)):
            row.authenticated_at = utc_now() - timedelta(seconds=stale_seconds)
    refreshed = operator_client.post("/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert refreshed.status_code == 200
    rotated = refreshed.json()
    assert admin_client.get("/api/v1/devices", headers=bearer(rotated)).status_code == 403
    assert (
        operator_client.get("/api/v1/auth/me", headers=bearer(rotated)).json()["session"][
            "interactive_recent"
        ]
        is False
    )
    # Un nuovo step-up con i token ruotati sblocca di nuovo
    token2, _ = container.auth.issue_admin_reauth_token()
    ok2 = admin_client.post("/api/v1/auth/step-up", json={"reauth_token": token2}, headers=bearer(rotated))
    assert ok2.status_code == 200
    assert admin_client.get("/api/v1/devices", headers=bearer(rotated)).status_code == 200


def test_step_up_expired_token_and_operator_rejected(
    admin_client: TestClient, operator_client: TestClient, container: AppContainer
) -> None:
    tokens = do_bootstrap(admin_client, container)
    admin_headers = bearer(tokens)
    token, _ = container.auth.issue_admin_reauth_token()
    reauth_file = container.paths.runtime_dir / "admin-token.json"
    data = json.loads(reauth_file.read_text(encoding="utf-8"))
    data["expires_at"] = "2000-01-01T00:00:00.000Z"
    reauth_file.write_text(json.dumps(data), encoding="utf-8")
    expired = admin_client.post("/api/v1/auth/step-up", json={"reauth_token": token}, headers=admin_headers)
    assert expired.status_code == 403
    assert expired.json()["code"] == "reauth_token_invalid"
    assert not reauth_file.exists()

    # Un dispositivo operatore (non admin) non può fare step-up
    _session, op_tokens, _nonce = pair_device(
        admin_client, operator_client, tokens, name="op-step", tag="step"
    )
    op_attempt = admin_client.post(
        "/api/v1/auth/step-up", json={"reauth_token": "rts_x"}, headers=bearer(op_tokens)
    )
    assert op_attempt.status_code == 403
    assert op_attempt.json()["code"] == "forbidden"
    # Sul listener operatore la rotta non esiste (404)
    token2, _ = container.auth.issue_admin_reauth_token()
    assert (
        operator_client.post(
            "/api/v1/auth/step-up", json={"reauth_token": token2}, headers=admin_headers
        ).status_code
        == 404
    )
