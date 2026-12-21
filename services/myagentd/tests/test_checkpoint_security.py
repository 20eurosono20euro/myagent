"""Sicurezza dei checkpoint (F-08/F-09): i segreti non entrano nello store né nei manifest."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from myagentd.checkpoints.store import (
    DEFAULT_EXCLUDED_DIRS,
    DEFAULT_EXCLUDED_PATTERNS,
    ShadowStore,
    scan_workspace,
)
from myagentd.db.models import Run, WorkspaceCheckpoint
from sqlalchemy import select

from test_harness import _env, _make_project, _start_run, _wait
from test_plan_review import _provider

TIMING = {"event_poll_seconds": 0.03, "event_stream_max_seconds": 0.6, "event_heartbeat_seconds": 1.0}

# Percorsi sensibili che non devono mai finire in store/manifest.
SENSITIVE_PATHS = (
    ".env",
    ".env.local",
    ".env.production",
    "key.pem",
    "server.key",
    "id_rsa",
    "id_rsa.pub",
    "id_ed25519",
    "id_ed25519.pub",
    ".netrc",
    ".npmrc",
    ".pypirc",
    ".gitconfig",
    ".git-credentials",
    "cert.p12",
    "cert.pfx",
    "vault.kdbx",
    "credentials.json",
    "api.token",
    ".ssh/id_rsa",
    ".ssh/authorized_keys",
    ".aws/credentials",
    ".gnupg/secring.gpg",
    ".git/config",
    ".git/hooks/pre-commit",
    "sub/.ssh/id_ed25519",
    "sub/.env",
    "sub/credentials.json",
)


def _make_tree(root: Path) -> None:
    (root / "README.md").write_text("# Demo\ncontenuto normale\n", encoding="utf-8")
    (root / "src").mkdir(parents=True, exist_ok=True)
    (root / "src" / "app.py").write_text("print('ok')\n", encoding="utf-8")
    for index, rel in enumerate(SENSITIVE_PATHS):
        target = root / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(f"CHECKPOINT-SECRET-MARKER-{index}\n", encoding="utf-8")


def _covered(excluded_paths: set[str], rel: str) -> bool:
    """True se `rel` o una sua directory antenata è esclusa (le dir esclude non vengono percorse)."""

    parts = rel.split("/")
    return any("/".join(parts[: index + 1]) in excluded_paths for index in range(len(parts)))


def test_default_exclusions_cover_sensitive_paths() -> None:
    for directory in (".git", ".ssh", ".aws", ".gnupg"):
        assert directory in DEFAULT_EXCLUDED_DIRS
    for pattern in (
        ".env",
        ".env.*",
        "*.pem",
        "*.key",
        "*.p12",
        "*.pfx",
        "*.kdbx",
        "id_rsa*",
        "id_ed25519*",
        ".netrc",
        ".npmrc",
        ".pypirc",
        ".gitconfig",
        ".git-credentials",
        "credentials",
        "credentials.*",
    ):
        assert pattern in DEFAULT_EXCLUDED_PATTERNS


def test_scan_workspace_excludes_secrets_from_store(tmp_path: Path) -> None:
    root = tmp_path / "ws"
    root.mkdir()
    _make_tree(root)
    store = ShadowStore(tmp_path / "store")
    scan = scan_workspace(
        root,
        store=store,
        max_file_bytes=2 * 1024 * 1024,
        max_files=1000,
        max_total_bytes=10 * 1024 * 1024,
    )
    assert [item.path for item in scan.files] == ["README.md", "src/app.py"]
    excluded_paths = {entry["path"] for entry in scan.excluded}
    for rel in SENSITIVE_PATHS:
        assert _covered(excluded_paths, rel), (rel, sorted(excluded_paths))
    assert scan.omitted == []
    assert scan.partial is False

    # Lo store contiene solo i blob dei file normali, nessun marker segreto.
    hashes = list(store.iter_blob_hashes())
    assert set(hashes) == {
        hashlib.sha256(b"# Demo\ncontenuto normale\n").hexdigest(),
        hashlib.sha256(b"print('ok')\n").hexdigest(),
    }
    for sha in hashes:
        assert b"SENSITIVE-MARKER" not in store.read_blob(sha)
        assert b"CHECKPOINT-SECRET-MARKER" not in store.read_blob(sha)


def _rewind(operator: Any, headers: dict[str, str], run_id: str, checkpoint_id: str) -> Any:
    return operator.post(
        f"/api/v1/runs/{run_id}/rewind",
        json={"checkpoint_id": checkpoint_id, "confirm": True},
        headers=headers,
    )


def test_checkpoint_manifest_and_store_never_contain_secrets(tmp_path: Path) -> None:
    with _env(tmp_path, **TIMING) as (container, admin, operator, headers, ws):
        _make_tree(ws)
        (ws / "AGENTS.md").write_text("regole\n", encoding="utf-8")
        project = _make_project(operator, headers, ws)
        _provider(
            admin,
            headers,
            tool_plan=[{"tool": "fs.read", "arguments": {"path": "README.md"}}],
            final_text="Fatto.",
        )
        run_id = _start_run(
            operator,
            headers,
            project["id"],
            task="Leggi README.md",
            autonomy="autonomous",
        )
        assert _wait(operator, headers, run_id)["status"] == "completed"

        items = operator.get(f"/api/v1/runs/{run_id}/checkpoints", headers=headers).json()["items"]
        assert len(items) == 1
        detail = operator.get(f"/api/v1/checkpoints/{items[0]['id']}", headers=headers).json()
        manifest_paths = {entry["path"] for entry in detail["files"]}
        expected_files = {"README.md", "notes.txt", "sub/dato.txt", "AGENTS.md", "src/app.py"}
        assert manifest_paths == expected_files, manifest_paths
        assert not any(
            path in SENSITIVE_PATHS or path.startswith((".git/", ".ssh/", ".aws/", ".gnupg/"))
            for path in manifest_paths
        )
        excluded_paths = set(detail["excluded_paths"])
        for rel in SENSITIVE_PATHS:
            assert _covered(excluded_paths, rel), (rel, sorted(excluded_paths))

        # Manifest SQL: nessun percorso sensibile (solo file normali + excluded).
        with container.db.session() as session:
            rows = list(session.scalars(select(WorkspaceCheckpoint)))
        assert len(rows) == 1
        manifest = rows[0].manifest
        assert isinstance(manifest, dict)
        manifest_files = {entry["path"] for entry in manifest["files"]}
        assert manifest_files == expected_files
        serialized = json.dumps(manifest, ensure_ascii=False)
        assert "CHECKPOINT-SECRET-MARKER" not in serialized

        # Manifest su disco nello store: stessi path, nessun segreto.
        manifest_files_on_disk = list(container.checkpoints.store.manifests_dir.glob("*.json"))
        assert len(manifest_files_on_disk) == 1
        on_disk = manifest_files_on_disk[0].read_text(encoding="utf-8")
        assert "CHECKPOINT-SECRET-MARKER" not in on_disk
        disk_data = json.loads(on_disk)
        assert {entry["path"] for entry in disk_data["files"]} == manifest_files

        # Blob: nessun contenuto segreto.
        store = container.checkpoints.store
        hashes = list(store.iter_blob_hashes())
        assert len(hashes) == len(expected_files)
        for sha in hashes:
            data = store.read_blob(sha)
            assert b"CHECKPOINT-SECRET-MARKER" not in data
            assert b"SENSITIVE-MARKER" not in data


def test_rewind_refused_while_another_run_is_active(tmp_path: Path) -> None:
    with _env(tmp_path, **TIMING) as (container, admin, operator, headers, ws):
        project = _make_project(operator, headers, ws)
        _provider(
            admin,
            headers,
            tool_plan=[{"tool": "fs.read", "arguments": {"path": "README.md"}}],
            final_text="Fatto.",
        )
        run_id = _start_run(operator, headers, project["id"], task="Leggi README.md", autonomy="autonomous")
        assert _wait(operator, headers, run_id)["status"] == "completed"
        items = operator.get(f"/api/v1/runs/{run_id}/checkpoints", headers=headers).json()["items"]
        assert len(items) == 1 and items[0]["kind"] == "initial"
        checkpoint_id = items[0]["id"]

        with container.db.session() as session:
            completed = session.get(Run, run_id)
            assert completed is not None
            active = Run(
                id="run_attivo_di_test",
                workspace_id=completed.workspace_id,
                project_id=completed.project_id,
                status="running",
            )
            session.add(active)
            session.commit()

        blocked = _rewind(operator, headers, run_id, checkpoint_id)
        assert blocked.status_code == 409, blocked.text
        assert blocked.json()["code"] == "invalid_state"
        assert "altro run" in blocked.json()["detail"]

        with container.db.session() as session:
            active = session.get(Run, "run_attivo_di_test")
            assert active is not None
            active.status = "cancelled"
            session.commit()

        allowed = _rewind(operator, headers, run_id, checkpoint_id)
        assert allowed.status_code == 200, allowed.text
        assert (ws / "README.md").read_text(encoding="utf-8") == "# Demo\ncontenuto di prova\n"
