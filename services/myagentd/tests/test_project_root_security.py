"""F-01: la root di progetto non può essere `/`, una directory di sistema o la home."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from myagentd.db.models import Project
from sqlalchemy import select

from conftest import idem_headers
from test_harness import _env, _start_run, _wait

FORBIDDEN = ["/", "/proc", "/sys", "/dev", "/etc", "/usr", "/var", "/home", "/tmp", "/root", "/run"]


def _create_project(operator: TestClient, headers: dict[str, str], root: Path | str) -> Any:
    return operator.post(
        "/api/v1/projects",
        json={"name": "Progetto test", "root_path": str(root)},
        headers=headers,
    )


@pytest.mark.parametrize("root", FORBIDDEN)
def test_forbidden_system_roots_are_rejected(tmp_path: Path, root: str) -> None:
    if not Path(root).exists():
        pytest.skip(f"{root} non esiste in questo ambiente")
    with _env(tmp_path) as (_container, _admin, operator, headers, _ws):
        response = _create_project(operator, headers, root)
        assert response.status_code == 400, response.text
        body = response.json()
        assert body["code"] == "validation_error"
        # Il messaggio non rivela il path risolto né la regola esatta.
        assert root not in body["detail"] or root == "/"


def test_home_and_its_ancestors_are_rejected(tmp_path: Path) -> None:
    home = Path.home().resolve()
    candidates = [home, *home.parents]
    with _env(tmp_path) as (_container, _admin, operator, headers, _ws):
        for root in candidates:
            response = _create_project(operator, headers, root)
            assert response.status_code == 400, (str(root), response.text)
            assert response.json()["code"] == "validation_error"
        # Una directory di progetto normale (fuori dalla home dell'utente) resta permessa.
        allowed_dir = tmp_path / "progetto"
        allowed_dir.mkdir()
        response = _create_project(operator, headers, allowed_dir)
        assert response.status_code == 201, response.text


def test_invalid_roots_and_symlinks(tmp_path: Path) -> None:
    file_path = tmp_path / "file.txt"
    file_path.write_text("x", encoding="utf-8")
    symlink_to_etc = tmp_path / "etc-link"
    symlink_to_etc.symlink_to("/etc", target_is_directory=True)
    valid_target = tmp_path / "target"
    valid_target.mkdir()
    symlink_to_valid = tmp_path / "valid-link"
    symlink_to_valid.symlink_to(valid_target, target_is_directory=True)
    home_link = tmp_path / "home-link"
    home_link.symlink_to(Path.home().resolve(), target_is_directory=True)

    with _env(tmp_path) as (_container, _admin, operator, headers, _ws):
        for root in (
            tmp_path / "missing",
            file_path,
            "relativo/progetto",
            "~/progetto-inesistente-xyz",
            symlink_to_etc,
            home_link,
        ):
            response = _create_project(operator, headers, root)
            assert response.status_code == 400, (str(root), response.text)
        response = _create_project(operator, headers, symlink_to_valid)
        assert response.status_code == 201, response.text
        assert Path(response.json()["root_path"]) == valid_target.resolve()


def test_projects_base_is_enforced(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    base = tmp_path / "projects"
    inside = base / "dentro"
    outside = tmp_path / "fuori"
    escape = base / "escape-link"
    inside.mkdir(parents=True)
    outside.mkdir()
    escape.symlink_to(outside, target_is_directory=True)

    with _env(tmp_path) as (_container, _admin, operator, headers, _ws):
        monkeypatch.setenv("MYAGENTD_PROJECTS_BASE", str(base))
        assert _create_project(operator, headers, inside).status_code == 201
        assert _create_project(operator, headers, base).status_code == 400
        assert _create_project(operator, headers, outside).status_code == 400
        assert _create_project(operator, headers, escape).status_code == 400

        monkeypatch.setenv("MYAGENTD_PROJECTS_BASE", str(tmp_path / "non-esiste"))
        response = _create_project(operator, headers, inside)
        assert response.status_code == 400, response.text
        assert "MYAGENTD_PROJECTS_BASE" in response.json()["detail"]


def test_run_refuses_legacy_project_with_forbidden_root(tmp_path: Path) -> None:
    with _env(tmp_path) as (container, _admin, operator, headers, _ws):
        project = operator.post(
            "/api/v1/projects",
            json={"name": "Legacy", "root_path": str(tmp_path / "ws")},
            headers=headers,
        )
        assert project.status_code == 201, project.text
        project_id = project.json()["id"]
        with container.db.session() as session:
            row = session.scalar(select(Project).where(Project.id == project_id))
            assert row is not None
            row.root_path = "/etc"
        response = operator.post(
            "/api/v1/runs",
            json={"kind": "agent", "project_id": project_id, "input": {"task": "Leggi"}},
            headers=idem_headers(headers),
        )
        assert response.status_code == 400, response.text
        assert response.json()["code"] == "validation_error"


def test_valid_project_and_run_still_work(tmp_path: Path) -> None:
    with _env(tmp_path) as (_container, admin, operator, headers, ws):
        project = _create_project(operator, headers, ws)
        assert project.status_code == 201, project.text
        from test_harness import _make_fake_provider

        _make_fake_provider(admin, headers, final_text="Fatto.", secret="sk-fake-root-ok")
        run_id = _start_run(operator, headers, project.json()["id"], task="Leggi README.md")
        run = _wait(operator, headers, run_id)
        assert run["status"] == "completed", run
