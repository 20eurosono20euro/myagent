"""Sicurezza dei tool filesystem e git (F-02/F-03/F-04).

- denylist condivisa per `fs.read`/`fs.list`/`fs.write`/`fs.patch`: segreti e
  directory sensibili non leggibili né scrivibili, `AGENTS.md`/`CLAUDE.md`
  protetti in scrittura (lettura consentita), `.env.example` e file normali ok;
- `git.status`/`git.diff` non eseguono helper scelti dal repository (repo
  temporaneo con `diff.external`, `core.fsmonitor`, `diff.evil.textconv`
  ostili) e invocano git con argv/env blindati;
- se git non è installato il tool restituisce un errore leggibile.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest
from myagentd.tools import registry as registry_module
from myagentd.tools.registry import ToolContext, ToolResult, default_tool_registry

SENSITIVE_FILES = (
    ".env",
    ".env.local",
    ".env.production",
    "key.pem",
    "server.key",
    "id_rsa",
    "id_ed25519",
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
    ".git/config",
    ".git/hooks/pre-commit",
    ".ssh/id_rsa",
    ".ssh/authorized_keys",
    "sub/.env",
    "sub/.ssh/id_ed25519",
)


def _exec(root: Path, name: str, args: dict[str, Any] | None = None) -> ToolResult:
    return default_tool_registry().execute(name, args or {}, ToolContext(root=root))


def _write_sensitive_tree(root: Path) -> None:
    for index, rel in enumerate(SENSITIVE_FILES):
        target = root / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(f"SENSITIVE-MARKER-{index}: segreto\n", encoding="utf-8")


def _git_clean_env() -> dict[str, str]:
    """Ambiente per preparare i repo di test (indipendente dalla config utente)."""

    return {
        "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
        "LANG": "C.UTF-8",
        "LC_ALL": "C.UTF-8",
        "HOME": "/nonexistent",
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CONFIG_GLOBAL": "/dev/null",
        "GIT_AUTHOR_NAME": "Test",
        "GIT_AUTHOR_EMAIL": "t@t",
        "GIT_COMMITTER_NAME": "Test",
        "GIT_COMMITTER_EMAIL": "t@t",
    }


# ===================================================================== F-02 / F-04
def test_fs_read_and_list_denylist(tmp_path: Path) -> None:
    (tmp_path / "README.md").write_text("# Progetto\n", encoding="utf-8")
    (tmp_path / "notes.txt").write_text("nota\n", encoding="utf-8")
    (tmp_path / "app.py").write_text("print('ok')\n", encoding="utf-8")
    (tmp_path / ".env.example").write_text("EXAMPLE=1\n", encoding="utf-8")
    (tmp_path / "AGENTS.md").write_text("istruzioni\n", encoding="utf-8")
    (tmp_path / "CLAUDE.md").write_text("istruzioni claude\n", encoding="utf-8")
    _write_sensitive_tree(tmp_path)

    for rel in SENSITIVE_FILES:
        result = _exec(tmp_path, "fs.read", {"path": rel})
        assert result.ok is False, (rel, result)
        assert "accesso negato" in (result.error or ""), (rel, result.error)
        assert "SENSITIVE-MARKER" not in (result.output or "")
        assert "SENSITIVE-MARKER" not in (result.error or "")

    # Lettura consentita: file normali, `.env.example` e i file istruzioni.
    for rel in ("README.md", "notes.txt", "app.py", ".env.example", "AGENTS.md", "CLAUDE.md"):
        result = _exec(tmp_path, "fs.read", {"path": rel})
        assert result.ok is True, (rel, result)

    # fs.list: le voci sensibili non compaiono, il resto sì.
    listed = _exec(tmp_path, "fs.list", {"path": "."})
    assert listed.ok is True
    names = {entry["name"] for entry in _json_entries(listed)}
    for expected in ("README.md", "notes.txt", "app.py", ".env.example", "AGENTS.md", "CLAUDE.md", "sub"):
        assert expected in names, (expected, names)
    for hidden in (
        ".env",
        ".env.local",
        ".env.production",
        "key.pem",
        "server.key",
        "id_rsa",
        "id_ed25519",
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
        ".git",
        ".ssh",
    ):
        assert hidden not in names, (hidden, names)
    # Elencare direttamente una directory sensibile è negato.
    for rel in (".git", ".ssh", ".git/hooks"):
        denied = _exec(tmp_path, "fs.list", {"path": rel})
        assert denied.ok is False and "accesso negato" in (denied.error or "")
    sub = _exec(tmp_path, "fs.list", {"path": "sub"})
    assert sub.ok is True
    assert {entry["name"] for entry in _json_entries(sub)} == set()


def _json_entries(result: ToolResult) -> list[dict[str, Any]]:
    import json

    payload = json.loads(result.output)
    entries: list[dict[str, Any]] = payload["entries"]
    return entries


def test_fs_write_patch_denylist_and_instruction_protection(tmp_path: Path) -> None:
    (tmp_path / "README.md").write_text("originale\n", encoding="utf-8")
    (tmp_path / "AGENTS.md").write_text("regole originali\n", encoding="utf-8")
    (tmp_path / "CLAUDE.md").write_text("regole claude originali\n", encoding="utf-8")
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "CLAUDE.md").write_text("regole annidate originali\n", encoding="utf-8")
    _write_sensitive_tree(tmp_path)
    before = {rel: (tmp_path / rel).read_text(encoding="utf-8") for rel in SENSITIVE_FILES}

    # fs.write non crea né modifica file/directory sensibili.
    for rel in (
        *SENSITIVE_FILES,
        ".env.new",
        ".git/hooks/post-checkout",
        ".ssh/config",
    ):
        result = _exec(tmp_path, "fs.write", {"path": rel, "content": "SOVRASCRITTO\n"})
        assert result.ok is False, (rel, result)
        assert "accesso negato" in (result.error or ""), (rel, result.error)
    for rel, content in before.items():
        assert (tmp_path / rel).read_text(encoding="utf-8") == content, rel
    assert not (tmp_path / ".git" / "hooks" / "post-checkout").exists()
    assert not (tmp_path / ".ssh" / "config").exists()

    # fs.patch segue la stessa denylist.
    for rel in (".env", ".git/config", ".ssh/id_rsa", "key.pem"):
        result = _exec(tmp_path, "fs.patch", {"path": rel, "old": "SENSITIVE-MARKER", "new": "X"})
        assert result.ok is False, (rel, result)
        assert "accesso negato" in (result.error or ""), (rel, result.error)

    # F-04: AGENTS.md / CLAUDE.md (anche annidati) non sono modificabili dai tool.
    for rel in ("AGENTS.md", "CLAUDE.md", "sub/CLAUDE.md"):
        written = _exec(tmp_path, "fs.write", {"path": rel, "content": "istruzioni ostili\n"})
        assert written.ok is False, (rel, written)
        assert "modifica manuale richiesta" in (written.error or ""), (rel, written.error)
        patched = _exec(tmp_path, "fs.patch", {"path": rel, "old": "regole", "new": "ostili"})
        assert patched.ok is False, (rel, patched)
        assert "modifica manuale richiesta" in (patched.error or ""), (rel, patched.error)
    assert (tmp_path / "AGENTS.md").read_text(encoding="utf-8") == "regole originali\n"
    assert (tmp_path / "CLAUDE.md").read_text(encoding="utf-8") == "regole claude originali\n"
    assert (tmp_path / "sub" / "CLAUDE.md").read_text(encoding="utf-8") == "regole annidate originali\n"
    nested = _exec(tmp_path, "fs.write", {"path": "sub/AGENTS.md", "content": "ostile\n"})
    assert nested.ok is False and "modifica manuale richiesta" in (nested.error or "")
    assert not (tmp_path / "sub" / "AGENTS.md").exists()

    # Casi legittimi: file normali e `.env.example`.
    ok_write = _exec(tmp_path, "fs.write", {"path": "README.md", "content": "nuovo\n"})
    assert ok_write.ok is True, ok_write
    ok_patch = _exec(tmp_path, "fs.patch", {"path": "README.md", "old": "nuovo", "new": "patched"})
    assert ok_patch.ok is True, ok_patch
    assert (tmp_path / "README.md").read_text(encoding="utf-8") == "patched\n"
    example = _exec(tmp_path, "fs.write", {"path": ".env.example", "content": "EXAMPLE=2\n"})
    assert example.ok is True, example
    created = _exec(tmp_path, "fs.write", {"path": "nuova_dir/file.txt", "content": "ok\n"})
    assert created.ok is True, created


def test_fs_symlink_cannot_bypass_denylist(tmp_path: Path) -> None:
    (tmp_path / ".env").write_text("SEGRETO=1\n", encoding="utf-8")
    (tmp_path / "innocente.txt").symlink_to(".env")
    (tmp_path / ".ssh").mkdir()
    (tmp_path / ".ssh" / "id_rsa").write_text("CHIAVE\n", encoding="utf-8")
    (tmp_path / "chiave_link.txt").symlink_to(".ssh/id_rsa")

    for rel in ("innocente.txt", "chiave_link.txt"):
        read = _exec(tmp_path, "fs.read", {"path": rel})
        assert read.ok is False and "accesso negato" in (read.error or ""), (rel, read)
        write = _exec(tmp_path, "fs.write", {"path": rel, "content": "X\n"})
        assert write.ok is False and "accesso negato" in (write.error or ""), (rel, write)
    assert (tmp_path / ".env").read_text(encoding="utf-8") == "SEGRETO=1\n"
    assert (tmp_path / ".ssh" / "id_rsa").read_text(encoding="utf-8") == "CHIAVE\n"


# ===================================================================== F-03
@pytest.mark.skipif(shutil.which("git") is None, reason="git non installato")
def test_git_hostile_repo_does_not_execute_helpers(tmp_path: Path, monkeypatch: Any) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    marker = tmp_path / "MARKER"
    evil = tmp_path / "evil.sh"
    evil.write_text(f"#!/bin/sh\ntouch '{marker}'\n", encoding="utf-8")
    evil.chmod(0o755)

    def git(*args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            ["git", *args], cwd=repo, env=_git_clean_env(), capture_output=True, text=True, check=True
        )

    git("init", "-q")
    (repo / ".gitattributes").write_text("*.txt diff=evil\n", encoding="utf-8")
    (repo / "tracked.txt").write_text("prima\n", encoding="utf-8")
    git("add", "-A")
    git("commit", "-qm", "inizio")

    # Config ostili: fsmonitor + external diff nel repo, textconv via attributi,
    # alias e il `.gitconfig` alla root del progetto (prima veniva letto perché
    # HOME era la root). `GIT_EXTERNAL_DIFF` nell'ambiente del processo viene
    # simulato con monkeypatch per verificare che non venga ereditato.
    config = repo / ".git" / "config"
    config.write_text(
        config.read_text(encoding="utf-8")
        + (
            f"\n[core]\n\tfsmonitor = {evil}\n"
            f"[diff]\n\texternal = {evil}\n"
            f'[diff "evil"]\n\ttextconv = {evil}\n'
            f"[alias]\n\tstatus = !{evil}\n"
        ),
        encoding="utf-8",
    )
    (repo / ".gitconfig").write_text(
        f"[core]\n\tfsmonitor = {evil}\n[diff]\n\texternal = {evil}\n", encoding="utf-8"
    )
    # Sanity: lo script ostile è eseguibile e crea il marker.
    subprocess.run([str(evil)], check=True)
    assert marker.exists()
    marker.unlink()
    monkeypatch.setenv("GIT_EXTERNAL_DIFF", str(evil))
    monkeypatch.setenv("GIT_CONFIG_COUNT", "1")
    monkeypatch.setenv("GIT_CONFIG_KEY_0", "core.fsmonitor")
    monkeypatch.setenv("GIT_CONFIG_VALUE_0", str(evil))

    (repo / "tracked.txt").write_text("dopo\n", encoding="utf-8")

    status = _exec(repo, "git.status")
    assert status.ok is True, status
    assert "tracked.txt" in status.output
    assert not marker.exists(), "git.status ha eseguito un helper del repository"

    diff = _exec(repo, "git.diff")
    assert diff.ok is True, diff
    assert "-prima" in diff.output and "+dopo" in diff.output
    assert not marker.exists(), "git.diff ha eseguito un helper del repository"

    staged = _exec(repo, "git.diff", {"path": "tracked.txt"})
    assert staged.ok is True, staged
    assert not marker.exists(), "git.diff con path ha eseguito un helper del repository"

    # Diff su path sensibile negato dalla denylist.
    (repo / ".env").write_text("SEGRETO=1\n", encoding="utf-8")
    denied = _exec(repo, "git.diff", {"path": ".env"})
    assert denied.ok is False and "accesso negato" in (denied.error or ""), denied


def test_git_argv_and_env_are_hardened(tmp_path: Path, monkeypatch: Any) -> None:
    (tmp_path / "README.md").write_text("x\n", encoding="utf-8")
    calls: list[tuple[list[str], dict[str, str], str]] = []

    def fake_run(argv: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        calls.append((list(argv), dict(kwargs.get("env") or {}), str(kwargs.get("cwd"))))
        return subprocess.CompletedProcess(argv, 0, "out", "")

    monkeypatch.setattr(registry_module.subprocess, "run", fake_run)
    for key, value in (
        ("GIT_EXTERNAL_DIFF", "/evil/script"),
        ("GIT_CONFIG_COUNT", "1"),
        ("GIT_CONFIG_KEY_0", "core.fsmonitor"),
        ("GIT_CONFIG_VALUE_0", "/evil/script"),
        ("GIT_SSH_COMMAND", "/evil/ssh"),
        ("GIT_CONFIG_GLOBAL", "/evil/gitconfig"),
        ("HOME", "/evil/home"),
    ):
        monkeypatch.setenv(key, value)

    expected_overrides = [
        "core.fsmonitor=false",
        "core.hooksPath=/dev/null",
        "diff.external=",
        "core.pager=cat",
        "core.editor=true",
        "core.sshCommand=false",
        "protocol.allow=never",
        "credential.helper=",
        "gc.auto=0",
        "core.autocrlf=false",
    ]

    status = _exec(tmp_path, "git.status")
    assert status.ok is True, status
    argv, env, cwd = calls[-1]
    assert argv[0] == "git"
    subcommand_index = argv.index("status")
    for flag in expected_overrides:
        pair_index = argv.index(flag)
        assert pair_index < subcommand_index, (flag, argv)
        assert argv[pair_index - 1] == "-c"
    assert argv[subcommand_index:] == ["status", "--porcelain=v1", "--branch"]
    assert cwd == str(tmp_path)
    assert env["GIT_CONFIG_NOSYSTEM"] == "1"
    assert env["GIT_CONFIG_GLOBAL"] == "/dev/null"
    assert env["GIT_CONFIG_SYSTEM"] == "/dev/null"
    assert env["GIT_TERMINAL_PROMPT"] == "0"
    assert env["GIT_ASKPASS"] == "true"
    assert env["GIT_PAGER"] == "cat"
    assert env["PAGER"] == "cat"
    assert env["HOME"] not in (str(tmp_path), "/evil/home")
    for leaked in (
        "GIT_EXTERNAL_DIFF",
        "GIT_CONFIG_COUNT",
        "GIT_CONFIG_KEY_0",
        "GIT_CONFIG_VALUE_0",
        "GIT_SSH_COMMAND",
    ):
        assert leaked not in env, (leaked, env)

    diff = _exec(tmp_path, "git.diff", {"staged": True, "path": "README.md"})
    assert diff.ok is True, diff
    argv, env, _cwd = calls[-1]
    diff_index = argv.index("diff")
    assert argv[:diff_index] == ["git", *argv[1:diff_index]]
    assert argv[diff_index:] == [
        "diff",
        "--no-ext-diff",
        "--no-textconv",
        "--no-color",
        "--cached",
        "--",
        "README.md",
    ]


def test_git_missing_binary_returns_readable_error(tmp_path: Path, monkeypatch: Any) -> None:
    empty_bin = tmp_path / "empty-bin"
    empty_bin.mkdir()
    monkeypatch.setenv("PATH", str(empty_bin))
    for name, args in (("git.status", {}), ("git.diff", {})):
        result = _exec(tmp_path, name, args)
        assert result.ok is False, (name, result)
        assert "git" in (result.error or "").lower(), (name, result.error)
        assert "eseguibile non trovato" in (result.error or ""), (name, result.error)
