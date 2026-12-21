"""Checkpoint del workspace e rewind (CKPT-01..03)."""

from __future__ import annotations

import hashlib
import logging
import os
import shutil
import stat
import subprocess
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient
from myagentd.core.container import AppContainer
from myagentd.db.models import AuditEvent, EventRecord, Run, WorkspaceCheckpoint
from sqlalchemy import select

from conftest import idem_headers
from test_harness import _env, _make_project, _start_run, _wait
from test_plan_review import _provider
from test_providers import _pair_operator

TIMING = {"event_poll_seconds": 0.03, "event_stream_max_seconds": 0.6, "event_heartbeat_seconds": 1.0}


def _run(
    operator: TestClient,
    headers: dict[str, str],
    project_id: str,
    *,
    budget: dict[str, Any] | None = None,
) -> str:
    return _start_run(
        operator,
        headers,
        project_id,
        task="Lavora sul progetto",
        autonomy="autonomous",
        budget=budget,
    )


def _checkpoints(operator: TestClient, headers: dict[str, str], run_id: str) -> list[dict[str, Any]]:
    response = operator.get(f"/api/v1/runs/{run_id}/checkpoints", headers=headers)
    assert response.status_code == 200, response.text
    items: list[dict[str, Any]] = response.json()["items"]
    return items


def _detail(operator: TestClient, headers: dict[str, str], checkpoint_id: str) -> dict[str, Any]:
    response = operator.get(f"/api/v1/checkpoints/{checkpoint_id}", headers=headers)
    assert response.status_code == 200, response.text
    item: dict[str, Any] = response.json()
    return item


def _rewind(
    operator: TestClient,
    headers: dict[str, str],
    run_id: str,
    checkpoint_id: str,
    *,
    confirm: Any = True,
    force: Any = None,
) -> Any:
    body: dict[str, Any] = {"checkpoint_id": checkpoint_id}
    if confirm is not ...:
        body["confirm"] = confirm
    if force is not None:
        body["force"] = force
    return operator.post(f"/api/v1/runs/{run_id}/rewind", json=body, headers=headers)


def _events(container: AppContainer, run_id: str) -> list[EventRecord]:
    with container.db.session() as session:
        return list(
            session.scalars(
                select(EventRecord).where(EventRecord.run_id == run_id).order_by(EventRecord.seq.asc())
            )
        )


def _of_type(events: list[EventRecord], event_type: str) -> list[dict[str, Any]]:
    return [event.data for event in events if event.type == event_type]


def _approve_pending(operator: TestClient, headers: dict[str, str], run_id: str) -> None:
    approvals = operator.get(f"/api/v1/approvals?run_id={run_id}&status=pending", headers=headers).json()[
        "items"
    ]
    assert len(approvals) == 1
    approval = approvals[0]
    response = operator.post(
        f"/api/v1/approvals/{approval['id']}/decision",
        json={"decision": "approve", "expected_hash": approval["hash"]},
        headers=idem_headers(headers),
    )
    assert response.status_code == 200, response.text


# ===================================================================== fs.write/fs.patch + rewind
def test_write_patch_snapshots_and_rewind_initial(tmp_path: Path) -> None:
    with _env(tmp_path, **TIMING) as (container, admin, operator, headers, ws):
        project = _make_project(operator, headers, ws)
        _provider(
            admin,
            headers,
            tool_plan=[
                {"tool": "fs.write", "arguments": {"path": "notes.txt", "content": "modificato\n"}},
                {
                    "tool": "fs.patch",
                    "arguments": {"path": "notes.txt", "old": "modificato", "new": "modificato2"},
                },
            ],
            final_text="Fatto.",
        )
        run_id = _run(operator, headers, project["id"])
        run = _wait(operator, headers, run_id)
        assert run["status"] == "completed", run
        assert [step["type"] for step in run["steps"]] == ["llm", "tool", "llm", "tool", "llm"]
        assert (ws / "notes.txt").read_text(encoding="utf-8") == "modificato2\n"

        items = _checkpoints(operator, headers, run_id)
        assert len(items) == 3
        assert [item["ordinal"] for item in items] == [1, 2, 3]
        assert [item["kind"] for item in items] == ["initial", "after_tool", "after_tool"]
        assert [item["status"] for item in items] == ["complete", "complete", "complete"]
        assert [item["file_count"] for item in items] == [3, 3, 3]
        assert all(item["id"].startswith("ckpt_") for item in items)
        assert items[0]["step_id"] is None and items[0]["tool_call_id"] is None
        assert items[1]["step_id"] and items[1]["tool_call_id"]
        assert items[2]["step_id"] and items[2]["tool_call_id"]
        assert items[1]["tool_call_id"] != items[2]["tool_call_id"]
        assert [item["previous_checkpoint_id"] for item in items] == [None, items[0]["id"], items[1]["id"]]
        assert all(item["created_at"].endswith("Z") for item in items)
        assert all(item["label"] is None and item["reason"] is None for item in items)
        assert all(item["bytes"] > 0 for item in items)

        detail = _detail(operator, headers, items[0]["id"])
        assert detail["run_id"] == run_id
        assert detail["project_id"] == project["id"]
        assert detail["status"] == "complete"
        files = detail["files"]
        assert [entry["path"] for entry in files] == ["README.md", "notes.txt", "sub/dato.txt"]
        for entry in files:
            assert len(entry["sha256"]) == 64
            assert isinstance(entry["size"], int) and entry["size"] > 0
            assert isinstance(entry["mode"], int)
            assert "content" not in entry
        assert detail["omitted"] == [] and detail["reasons"] == []
        assert detail["excluded_count"] == 0

        # Store ombra sotto data_dir, permessi 0700/0600, fuori dalla root del progetto
        store = container.checkpoints.store
        assert store.root == container.paths.data_dir / "workspace_checkpoints"
        assert not str(store.root).startswith(str(ws.resolve()))
        assert stat.S_IMODE(store.root.stat().st_mode) == 0o700
        assert stat.S_IMODE(store.objects_dir.stat().st_mode) == 0o700
        assert stat.S_IMODE(store.manifests_dir.stat().st_mode) == 0o700
        for entry in files:
            assert store.has_blob(entry["sha256"])
        blob_file = store.blob_path(files[0]["sha256"])
        assert blob_file.is_file()
        assert stat.S_IMODE(blob_file.stat().st_mode) == 0o600
        manifest_file = store.manifests_dir / f"{items[0]['id']}.json"
        assert manifest_file.is_file() and stat.S_IMODE(manifest_file.stat().st_mode) == 0o600

        # Eventi e audit della cattura: solo metadati, nessun contenuto/percorso
        events = _events(container, run_id)
        created_events = _of_type(events, "checkpoint.created")
        assert len(created_events) == 3
        for data in created_events:
            assert set(data) == {"checkpoint_id", "run_id", "kind", "status", "file_count", "bytes"}
        assert [data["kind"] for data in created_events] == ["initial", "after_tool", "after_tool"]
        assert all(data["run_id"] == run_id for data in created_events)
        with container.db.session() as session:
            audits = list(
                session.scalars(select(AuditEvent).where(AuditEvent.action == "checkpoint.created"))
            )
        assert len(audits) == 3
        assert all("files" not in audit.details for audit in audits)
        assert all("notes.txt" not in str(audit.details) for audit in audits)

        # Rewind al checkpoint iniziale: nessun conflitto (modifiche tracciate dai tool)
        rewound = _rewind(operator, headers, run_id, items[0]["id"])
        assert rewound.status_code == 200, rewound.text
        body = rewound.json()
        assert set(body) == {
            "checkpoint_id",
            "run_id",
            "restored_files",
            "deleted_files",
            "skipped_files",
            "overwritten_files",
            "completed_at",
        }
        assert body["checkpoint_id"] == items[0]["id"] and body["run_id"] == run_id
        assert body["restored_files"] == ["notes.txt"]
        assert body["deleted_files"] == [] and body["skipped_files"] == []
        assert body["overwritten_files"] == ["notes.txt"]
        assert body["completed_at"].endswith("Z")
        assert (ws / "notes.txt").read_text(encoding="utf-8") == "nota uno\n"
        assert (ws / "README.md").read_text(encoding="utf-8") == "# Demo\ncontenuto di prova\n"
        assert (ws / "sub" / "dato.txt").read_text(encoding="utf-8") == "dentro sub\n"
        # Il run resta completed; nessun nuovo checkpoint creato dal rewind
        after = operator.get(f"/api/v1/runs/{run_id}", headers=headers).json()
        assert after["status"] == "completed"
        assert len(_checkpoints(operator, headers, run_id)) == 3
        restored_events = _of_type(_events(container, run_id), "checkpoint.restored")
        assert restored_events == [
            {
                "checkpoint_id": items[0]["id"],
                "run_id": run_id,
                "restored_count": 1,
                "deleted_count": 0,
                "skipped_count": 0,
                "overwritten_count": 1,
            }
        ]
        with container.db.session() as session:
            restored_audits = list(
                session.scalars(select(AuditEvent).where(AuditEvent.action == "checkpoint.restored"))
            )
        assert len(restored_audits) == 1
        assert restored_audits[0].details["restored_files"] == ["notes.txt"]
        assert restored_audits[0].details["force"] is False
        assert restored_audits[0].details["overwritten_count"] == 1

        # Secondo rewind allo stesso checkpoint: nulla da fare, 200 con liste vuote
        again = _rewind(operator, headers, run_id, items[0]["id"])
        assert again.status_code == 200
        assert again.json()["restored_files"] == [] and again.json()["deleted_files"] == []
        assert again.json()["overwritten_files"] == []

        # Riportare il workspace allo stato del ckpt 2 ora è un conflitto (lo stato
        # attuale differisce dall'ultimo checkpoint del run)
        forward = _rewind(operator, headers, run_id, items[1]["id"])
        assert forward.status_code == 409 and forward.json()["code"] == "checkpoint_conflict"
        assert forward.json()["conflicting_files"] == ["notes.txt"]
        forced = _rewind(operator, headers, run_id, items[1]["id"], force=True)
        assert forced.status_code == 200, forced.text
        assert forced.json()["restored_files"] == ["notes.txt"]
        assert forced.json()["overwritten_files"] == ["notes.txt"]
        assert (ws / "notes.txt").read_text(encoding="utf-8") == "modificato\n"


# ===================================================================== cancellazione file creati dopo
def test_rewind_deletes_files_created_after_checkpoint(tmp_path: Path) -> None:
    with _env(tmp_path, **TIMING) as (container, admin, operator, headers, ws):
        project = _make_project(operator, headers, ws)
        _provider(
            admin,
            headers,
            tool_plan=[{"tool": "fs.write", "arguments": {"path": "creato.txt", "content": "nuovo\n"}}],
            final_text="Fatto.",
        )
        run_id = _run(operator, headers, project["id"])
        assert _wait(operator, headers, run_id)["status"] == "completed"
        assert (ws / "creato.txt").is_file()
        items = _checkpoints(operator, headers, run_id)
        assert [item["kind"] for item in items] == ["initial", "after_tool"]
        assert [item["file_count"] for item in items] == [3, 4]
        rewound = _rewind(operator, headers, run_id, items[0]["id"])
        assert rewound.status_code == 200, rewound.text
        body = rewound.json()
        assert body["deleted_files"] == ["creato.txt"]
        assert body["restored_files"] == [] and body["overwritten_files"] == []
        assert body["skipped_files"] == []
        assert not (ws / "creato.txt").exists()
        assert (ws / "notes.txt").read_text(encoding="utf-8") == "nota uno\n"
        assert _of_type(_events(container, run_id), "checkpoint.restored") == [
            {
                "checkpoint_id": items[0]["id"],
                "run_id": run_id,
                "restored_count": 0,
                "deleted_count": 1,
                "skipped_count": 0,
                "overwritten_count": 0,
            }
        ]


# ===================================================================== conflitto, force, validazione
def test_rewind_conflict_external_edit_and_force(tmp_path: Path) -> None:
    with _env(tmp_path, **TIMING) as (container, admin, operator, headers, ws):
        project = _make_project(operator, headers, ws)
        _provider(
            admin,
            headers,
            tool_plan=[{"tool": "fs.write", "arguments": {"path": "notes.txt", "content": "modificato\n"}}],
            final_text="Fatto.",
        )
        run_id = _run(operator, headers, project["id"])
        assert _wait(operator, headers, run_id)["status"] == "completed"
        items = _checkpoints(operator, headers, run_id)
        initial_id = items[0]["id"]
        # Modifica esterna (non attribuibile ai checkpoint del run)
        (ws / "notes.txt").write_text("esterno\n", encoding="utf-8")
        conflict = _rewind(operator, headers, run_id, initial_id)
        assert conflict.status_code == 409
        cbody = conflict.json()
        assert cbody["code"] == "checkpoint_conflict"
        assert cbody["conflicting_files"] == ["notes.txt"]
        assert (ws / "notes.txt").read_text(encoding="utf-8") == "esterno\n"
        with container.db.session() as session:
            denied = list(
                session.scalars(select(AuditEvent).where(AuditEvent.action == "checkpoint.restore_denied"))
            )
        assert len(denied) == 1
        assert denied[0].details["conflicting_files"] == ["notes.txt"]
        assert denied[0].actor_type == "device"
        # force=true: sovrascrive la modifica esterna e la riporta in overwritten_files
        forced = _rewind(operator, headers, run_id, initial_id, force=True)
        assert forced.status_code == 200, forced.text
        assert forced.json()["restored_files"] == ["notes.txt"]
        assert forced.json()["overwritten_files"] == ["notes.txt"]
        assert (ws / "notes.txt").read_text(encoding="utf-8") == "nota uno\n"
        with container.db.session() as session:
            restored = list(
                session.scalars(select(AuditEvent).where(AuditEvent.action == "checkpoint.restored"))
            )
        assert restored[-1].details["force"] is True
        assert restored[-1].details["overwritten_files"] == ["notes.txt"]

        # Validazione richiesta
        missing_confirm = _rewind(operator, headers, run_id, initial_id, confirm=...)
        assert missing_confirm.status_code == 400
        assert missing_confirm.json()["code"] == "validation_error"
        assert any("confirm" in item["field"] for item in missing_confirm.json()["errors"])
        false_confirm = _rewind(operator, headers, run_id, initial_id, confirm=False)
        assert false_confirm.status_code == 400
        assert false_confirm.json()["code"] == "validation_error"
        bad_force = _rewind(operator, headers, run_id, initial_id, force="yes")
        assert bad_force.status_code == 400
        assert bad_force.json()["code"] == "validation_error"
        # Checkpoint di un altro run → 404
        other_run = _run(operator, headers, project["id"])
        assert _wait(operator, headers, other_run)["status"] == "completed"
        other_items = _checkpoints(operator, headers, other_run)
        wrong_run = _rewind(operator, headers, run_id, other_items[0]["id"])
        assert wrong_run.status_code == 404 and wrong_run.json()["code"] == "not_found"
        assert _rewind(operator, headers, "run_inesistente", initial_id).status_code == 404
        assert _rewind(operator, headers, run_id, "ckpt_inesistente").status_code == 404
        assert operator.get("/api/v1/checkpoints/ckpt_inesistente", headers=headers).status_code == 404
        assert operator.get("/api/v1/runs/run_inesistente/checkpoints", headers=headers).status_code == 404

        # Run non terminale (paused per plan_review) → 409 invalid_state
        _provider(
            admin,
            headers,
            name="Fake plan review",
            tool_plan=[{"tool": "fs.read", "arguments": {"path": "README.md"}}],
            final_text="Fatto.",
            plan_json={
                "summary": "P",
                "assumptions": [],
                "verification_criteria": ["c"],
                "tasks": [{"id": "t1", "title": "T", "status": "pending", "acceptance": ["ok"]}],
            },
            verify_json={"status": "verified", "summary": "ok", "evidence": [{"passed": True}]},
        )
        # disabilita il primo provider per usare quello con piano
        from myagentd.db.models import Provider

        with container.db.session() as session:
            for row in session.scalars(select(Provider)):
                if row.name == "Fake plan review":
                    continue
                row.enabled = False
            session.commit()
        paused_id = _start_run(
            operator,
            headers,
            project["id"],
            task="Pianifica",
            extra_input={"auto_prompt": True, "plan_review": True},
        )
        paused = _wait(operator, headers, paused_id, target="paused")
        assert paused["pause_reason"] == "plan_review"
        paused_items = _checkpoints(operator, headers, paused_id)
        assert len(paused_items) == 1 and paused_items[0]["kind"] == "initial"
        blocked = _rewind(operator, headers, paused_id, paused_items[0]["id"])
        assert blocked.status_code == 409
        assert blocked.json()["code"] == "invalid_state"
        assert operator.post(f"/api/v1/runs/{paused_id}/cancel", headers=headers).status_code == 202


# ===================================================================== esclusioni, segreti, oversize
def test_oversize_partial_exclusions_and_no_secret_read(tmp_path: Path) -> None:
    with _env(tmp_path, workspace_checkpoints_max_file_bytes=60, **TIMING) as (
        container,
        admin,
        operator,
        headers,
        ws,
    ):
        (ws / "big.bin").write_bytes(b"X" * 200)
        (ws / ".env").write_text("SECRET=topsecret\n", encoding="utf-8")
        (ws / "key.pem").write_text("PRIVATE KEY\n", encoding="utf-8")
        (ws / "link.txt").symlink_to("README.md")
        (ws / ".git").mkdir()
        (ws / ".git" / "config").write_text("gitconfig\n", encoding="utf-8")
        (ws / "node_modules").mkdir()
        (ws / "node_modules" / "x.js").write_text("module\n", encoding="utf-8")
        (ws / "dist").mkdir()
        (ws / "dist" / "out.js").write_text("bundle\n", encoding="utf-8")
        project = _make_project(operator, headers, ws)
        _provider(
            admin,
            headers,
            tool_plan=[{"tool": "fs.read", "arguments": {"path": "README.md"}}],
            final_text="Fatto.",
        )
        run_id = _run(operator, headers, project["id"])
        assert _wait(operator, headers, run_id)["status"] == "completed"
        items = _checkpoints(operator, headers, run_id)
        # Solo lo snapshot iniziale: fs.read è R0, nessuno snapshot dopo-tool
        assert len(items) == 1
        item = items[0]
        assert item["kind"] == "initial"
        assert item["status"] == "partial"
        assert item["reason"] == "file_oversize_excluded"
        detail = _detail(operator, headers, item["id"])
        assert [entry["path"] for entry in detail["files"]] == [
            "README.md",
            "notes.txt",
            "sub/dato.txt",
        ]
        assert detail["reasons"] == ["file_oversize_excluded"]
        assert detail["excluded_count"] > 0
        excluded_paths = detail["excluded_paths"]
        for expected in ("big.bin", ".env", "key.pem", "link.txt", ".git", "node_modules", "dist"):
            assert expected in excluded_paths, (expected, excluded_paths)
        # Nessun blob contiene il segreto o la chiave
        store = container.checkpoints.store
        for sha in store.iter_blob_hashes():
            data = store.read_blob(sha)
            assert b"topsecret" not in data
            assert b"PRIVATE KEY" not in data
        assert sha256_file(ws / "big.bin") not in set(store.iter_blob_hashes())
        # Rewind su checkpoint partial → 409 checkpoint_unavailable, nessun file toccato
        (ws / "notes.txt").write_text("esterno\n", encoding="utf-8")
        unavailable = _rewind(operator, headers, run_id, item["id"])
        assert unavailable.status_code == 409
        assert unavailable.json()["code"] == "checkpoint_unavailable"
        assert "partial" in unavailable.json()["detail"]
        assert (ws / "notes.txt").read_text(encoding="utf-8") == "esterno\n"


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_limits_max_files_and_total_bytes(tmp_path: Path) -> None:
    with _env(tmp_path / "files", workspace_checkpoints_max_files=2, **TIMING) as (
        _container,
        admin,
        operator,
        headers,
        ws,
    ):
        project = _make_project(operator, headers, ws)
        _provider(
            admin,
            headers,
            tool_plan=[{"tool": "fs.read", "arguments": {"path": "README.md"}}],
            final_text="Ok.",
        )
        run_id = _run(operator, headers, project["id"])
        assert _wait(operator, headers, run_id)["status"] == "completed"
        items = _checkpoints(operator, headers, run_id)
        assert len(items) == 1
        assert items[0]["status"] == "partial"
        assert items[0]["reason"] == "max_files_exceeded"
        detail = _detail(operator, headers, items[0]["id"])
        assert len(detail["files"]) == 2
        assert detail["omitted"]
    with _env(tmp_path / "bytes", workspace_checkpoints_max_total_bytes=30, **TIMING) as (
        _container,
        admin,
        operator,
        headers,
        ws,
    ):
        project = _make_project(operator, headers, ws)
        _provider(
            admin,
            headers,
            tool_plan=[{"tool": "fs.read", "arguments": {"path": "README.md"}}],
            final_text="Ok.",
        )
        run_id = _run(operator, headers, project["id"])
        assert _wait(operator, headers, run_id)["status"] == "completed"
        items = _checkpoints(operator, headers, run_id)
        assert items[0]["status"] == "partial"
        assert items[0]["reason"] == "max_total_bytes_exceeded"
        assert items[0]["bytes"] <= 30


# ===================================================================== shell R2 con approvazione
def test_shell_tool_snapshot_after_approval_and_rewind(tmp_path: Path) -> None:
    with _env(tmp_path, **TIMING) as (_container, admin, operator, headers, ws):
        project = _make_project(operator, headers, ws)
        _provider(
            admin,
            headers,
            tool_plan=[{"tool": "shell.exec", "arguments": {"argv": ["sh", "-c", "echo ciao > shell.txt"]}}],
            final_text="Fatto.",
        )
        run_id = _start_run(operator, headers, project["id"], task="Crea shell.txt", autonomy="assisted")
        run = _wait(operator, headers, run_id, target="waiting_approval")
        assert run["status"] == "waiting_approval"
        # Prima dell'approvazione: solo lo snapshot iniziale, il tool non è partito
        items = _checkpoints(operator, headers, run_id)
        assert [item["kind"] for item in items] == ["initial"]
        assert not (ws / "shell.txt").exists()
        _approve_pending(operator, headers, run_id)
        run = _wait(operator, headers, run_id)
        assert run["status"] == "completed", run
        assert (ws / "shell.txt").read_text(encoding="utf-8") == "ciao\n"
        items = _checkpoints(operator, headers, run_id)
        assert [item["kind"] for item in items] == ["initial", "after_tool"]
        after = items[1]
        assert after["tool_call_id"] and after["step_id"]
        assert after["file_count"] == 4
        detail = _detail(operator, headers, after["id"])
        assert "shell.txt" in [entry["path"] for entry in detail["files"]]
        # Rewind all'iniziale: rimuove shell.txt (creato dopo)
        rewound = _rewind(operator, headers, run_id, items[0]["id"])
        assert rewound.status_code == 200, rewound.text
        assert rewound.json()["deleted_files"] == ["shell.txt"]
        assert rewound.json()["restored_files"] == []
        assert not (ws / "shell.txt").exists()
        # Run cancellato (terminale) → rewind consentito
        run2 = _start_run(operator, headers, project["id"], task="Annulla", autonomy="assisted")
        _wait(operator, headers, run2, target="waiting_approval")
        assert operator.post(f"/api/v1/runs/{run2}/cancel", headers=headers).status_code == 202
        items2 = _checkpoints(operator, headers, run2)
        cancelled_rewind = _rewind(operator, headers, run2, items2[0]["id"])
        assert cancelled_rewind.status_code == 200
        assert cancelled_rewind.json()["restored_files"] == []


# ===================================================================== tool fallito, R0, R1
def test_failed_modifying_tool_still_snapshots_and_r0_does_not(tmp_path: Path) -> None:
    with _env(tmp_path, **TIMING) as (_container, admin, operator, headers, ws):
        project = _make_project(operator, headers, ws)
        _provider(
            admin,
            headers,
            tool_plan=[
                {"tool": "fs.patch", "arguments": {"path": "notes.txt", "old": "inesistente", "new": "x"}},
                {"tool": "fs.read", "arguments": {"path": "README.md"}},
            ],
            final_text="Fatto.",
        )
        run_id = _run(operator, headers, project["id"])
        run = _wait(operator, headers, run_id)
        assert run["status"] == "completed", run
        tool_steps = [step for step in run["steps"] if step["type"] == "tool"]
        assert [step["status"] for step in tool_steps] == ["failed", "completed"]
        items = _checkpoints(operator, headers, run_id)
        # init + after_tool per fs.patch (fallito, R1); nessun after_tool per fs.read (R0)
        assert [item["kind"] for item in items] == ["initial", "after_tool"]
        assert items[1]["status"] == "complete"
        assert items[1]["file_count"] == 3
        assert (ws / "notes.txt").read_text(encoding="utf-8") == "nota uno\n"


# ===================================================================== retention, GC, disabilitato
def test_retention_prunes_oldest_and_gc_blobs(tmp_path: Path) -> None:
    with _env(tmp_path, workspace_checkpoints_keep_per_run=2, **TIMING) as (
        container,
        admin,
        operator,
        headers,
        ws,
    ):
        project = _make_project(operator, headers, ws)
        _provider(
            admin,
            headers,
            tool_plan=[
                {"tool": "fs.write", "arguments": {"path": "notes.txt", "content": "uno\n"}},
                {"tool": "fs.write", "arguments": {"path": "notes.txt", "content": "due\n"}},
            ],
            final_text="Fatto.",
        )
        run_id = _run(operator, headers, project["id"])
        assert _wait(operator, headers, run_id)["status"] == "completed"
        items = _checkpoints(operator, headers, run_id)
        assert len(items) == 2
        assert [item["ordinal"] for item in items] == [2, 3]
        assert [item["kind"] for item in items] == ["after_tool", "after_tool"]
        store = container.checkpoints.store
        # Il blob del contenuto iniziale di notes.txt ("nota uno\n") era solo nel
        # checkpoint iniziale rimosso → GC lo elimina; i blob ancora referenziati restano.
        initial_notes_sha = hashlib.sha256(b"nota uno\n").hexdigest()
        assert not store.has_blob(initial_notes_sha)
        assert store.has_blob(hashlib.sha256(b"due\n").hexdigest())
        assert store.has_blob(hashlib.sha256(b"# Demo\ncontenuto di prova\n").hexdigest())
        # Eventi storici restano (3 created), audit 3 created
        events = _of_type(_events(container, run_id), "checkpoint.created")
        assert len(events) == 3
        with container.db.session() as session:
            rows = list(session.scalars(select(WorkspaceCheckpoint)))
        assert len(rows) == 2
        assert not next(iter(store.manifests_dir.glob("*.json"))).name.endswith("missing.json")
    # Disabilitato: nessuno snapshot, rewind non trova checkpoint
    with _env(tmp_path / "off", workspace_checkpoints_enabled=False, **TIMING) as (
        container,
        admin,
        operator,
        headers,
        ws,
    ):
        project = _make_project(operator, headers, ws)
        _provider(
            admin,
            headers,
            tool_plan=[{"tool": "fs.write", "arguments": {"path": "notes.txt", "content": "x\n"}}],
            final_text="Ok.",
        )
        run_id = _run(operator, headers, project["id"])
        assert _wait(operator, headers, run_id)["status"] == "completed"
        assert _checkpoints(operator, headers, run_id) == []
        assert not _of_type(_events(container, run_id), "checkpoint.created")
        response = _rewind(operator, headers, run_id, "ckpt_inesistente")
        assert response.status_code == 404
        assert not (container.paths.data_dir / "workspace_checkpoints").exists()


# ===================================================================== auth, redazione log, git intatto
def test_auth_redaction_and_no_git_commit(tmp_path: Path, caplog: Any) -> None:
    with _env(tmp_path, **TIMING) as (container, admin, operator, headers, ws):
        git_available = shutil.which("git") is not None
        if git_available:
            subprocess.run(["git", "init", "-q"], cwd=ws, check=True)
            subprocess.run(["git", "add", "-A"], cwd=ws, check=True)
            subprocess.run(
                ["git", "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "iniziale"],
                cwd=ws,
                check=True,
            )
        project = _make_project(operator, headers, ws)
        _provider(
            admin,
            headers,
            tool_plan=[{"tool": "fs.write", "arguments": {"path": "notes.txt", "content": "cambiato\n"}}],
            final_text="Fatto.",
        )
        with caplog.at_level(logging.INFO):
            run_id = _run(operator, headers, project["id"])
            assert _wait(operator, headers, run_id)["status"] == "completed"
            items = _checkpoints(operator, headers, run_id)
            detail = _detail(operator, headers, items[0]["id"])
            rewound = _rewind(operator, headers, run_id, items[0]["id"])
            assert rewound.status_code == 200
        # Auth: 401 senza token; token dispositivo operatore (write scope) sufficiente
        assert operator.get(f"/api/v1/runs/{run_id}/checkpoints").status_code == 401
        assert operator.get(f"/api/v1/checkpoints/{items[0]['id']}").status_code == 401
        assert (
            operator.post(
                f"/api/v1/runs/{run_id}/rewind", json={"checkpoint_id": items[0]["id"], "confirm": True}
            ).status_code
            == 401
        )
        op_tokens = _pair_operator(admin, operator, headers)
        op_headers = {"Authorization": f"Bearer {op_tokens['access_token']}"}
        assert operator.get(f"/api/v1/runs/{run_id}/checkpoints", headers=op_headers).status_code == 200
        assert operator.get(f"/api/v1/checkpoints/{items[0]['id']}", headers=op_headers).status_code == 200
        rewind_op = _rewind(operator, op_headers, run_id, items[0]["id"])
        assert (
            rewind_op.status_code == 200 or rewind_op.status_code == 409
        )  # già ripristinato/nessun conflitto
        # Dettaglio senza contenuti; eventi/audit senza percorsi né contenuti
        assert "content" not in detail["files"][0]
        created = _of_type(_events(container, run_id), "checkpoint.created")
        for data in created:
            assert "notes.txt" not in str(data) and "cambiato" not in str(data)
        restored = _of_type(_events(container, run_id), "checkpoint.restored")
        for data in restored:
            assert set(data) == {
                "checkpoint_id",
                "run_id",
                "restored_count",
                "deleted_count",
                "skipped_count",
                "overwritten_count",
            }
        for record in caplog.records:
            if record.name.startswith("myagentd.checkpoints"):
                blob = str(record.__dict__)
                assert "notes.txt" not in blob and "cambiato" not in blob and "nota uno" not in blob
        # Il rewind non crea commit/stash nel Git del progetto (e .git è escluso dallo snapshot)
        if git_available:
            count = subprocess.run(
                ["git", "rev-list", "--count", "HEAD"], cwd=ws, check=True, capture_output=True, text=True
            ).stdout.strip()
            assert count == "1"
            manifest_paths = [entry["path"] for entry in detail["files"]]
            assert not any(path.startswith(".git/") for path in manifest_paths)
            stash = subprocess.run(
                ["git", "stash", "list"], cwd=ws, check=True, capture_output=True, text=True
            ).stdout.strip()
            assert stash == ""
            assert (ws / "notes.txt").read_text(encoding="utf-8") == "nota uno\n"
        _ = os
        _ = Run
