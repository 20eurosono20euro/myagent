"""CLI: version, doctor, validazione configurazione, file passphrase."""

from __future__ import annotations

import json
import stat
from pathlib import Path

import pytest
from myagentd.cli.main import EXIT_ERROR, EXIT_OK, EXIT_USAGE, main, read_passphrase_file
from myagentd.db.migrate import head_revision


def test_version_command(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["version"]) == EXIT_OK
    out = capsys.readouterr().out
    assert "myagentd" in out
    assert "API v1" in out


def test_doctor_without_db_reports_problem(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    data_dir = tmp_path / "nuovi-dati"
    code = main(["doctor", "--data-dir", str(data_dir)])
    assert code == EXIT_ERROR
    report = json.loads(capsys.readouterr().out)
    assert report["ok"] is False
    assert report["database"]["exists"] is False
    assert any("non inizializzato" in problem for problem in report["problems"])
    assert report["vault"]["initialized"] is False


def test_doctor_after_container_init(
    container: object, settings: object, capsys: pytest.CaptureFixture[str]
) -> None:
    code = main(["doctor", "--data-dir", str(settings.data_dir)])  # type: ignore[attr-defined]
    assert code == EXIT_OK
    report = json.loads(capsys.readouterr().out)
    assert report["ok"] is True
    assert report["database"]["revision"] == head_revision()
    assert report["vault"]["initialized"] is True
    assert report["vault"]["provider"] == "passphrase"
    assert report["listeners"]["operator"] == "127.0.0.1:8765"
    assert report["listeners"]["admin"] == "127.0.0.1:8766"
    # Nessun segreto né passphrase nel report
    assert "passphrase-di-test" not in json.dumps(report)
    assert "active_kek_id" in report["vault"]


def test_serve_rejects_non_loopback_admin(capsys: pytest.CaptureFixture[str]) -> None:
    code = main(["serve", "--admin-host", "0.0.0.0"])
    assert code == EXIT_USAGE
    err = capsys.readouterr().err
    assert "loopback" in err
    assert "ADMIN_HOST" in err


def test_serve_rejects_non_loopback_operator(capsys: pytest.CaptureFixture[str]) -> None:
    code = main(["serve", "--operator-host", "192.168.1.5"])
    assert code == EXIT_USAGE
    assert "loopback" in capsys.readouterr().err


def test_serve_rejects_same_ports(capsys: pytest.CaptureFixture[str]) -> None:
    code = main(["serve", "--operator-port", "8765", "--admin-port", "8765"])
    assert code == EXIT_USAGE
    assert "diversi" in capsys.readouterr().err


def test_serve_rejects_missing_passphrase_file(capsys: pytest.CaptureFixture[str]) -> None:
    code = main(["serve", "--passphrase-file", "/percorso/inesistente/pass.txt"])
    assert code == EXIT_USAGE
    assert "passphrase" in capsys.readouterr().err


def test_read_passphrase_file(capsys: pytest.CaptureFixture[str], tmp_path: Path) -> None:
    path = tmp_path / "pass.txt"
    path.write_text("  passphrase-di-prova  \n", encoding="utf-8")
    path.chmod(0o600)
    assert read_passphrase_file(path) == "passphrase-di-prova"
    assert capsys.readouterr().err == ""

    # Permessi troppo aperti: avviso su stderr ma lettura consentita
    path.chmod(0o644)
    assert read_passphrase_file(path) == "passphrase-di-prova"
    assert "0600" in capsys.readouterr().err

    empty = tmp_path / "vuoto.txt"
    empty.write_text("\n", encoding="utf-8")
    with pytest.raises(ValueError, match="vuoto"):
        read_passphrase_file(empty)


def test_read_passphrase_file_missing(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="impossibile"):
        read_passphrase_file(tmp_path / "nope.txt")


def test_no_command_exits_usage() -> None:
    with pytest.raises(SystemExit) as excinfo:
        main([])
    assert excinfo.value.code == 2


def test_passphrase_not_in_argv() -> None:
    """La passphrase non deve essere accettata come argomento da riga di comando."""

    from myagentd.cli.main import build_parser

    parser = build_parser()
    with pytest.raises(SystemExit):
        parser.parse_args(["serve", "--passphrase", "segreta"])


def test_bootstrap_token_command(
    container: object, settings: object, capsys: pytest.CaptureFixture[str]
) -> None:
    code = main(["bootstrap-token", "--runtime-dir", str(settings.runtime_dir)])  # type: ignore[attr-defined]
    assert code == EXIT_OK
    captured = capsys.readouterr()
    assert captured.out.strip().startswith("bts_")
    assert "scade il" in captured.err
    assert captured.out.strip() != "bts_"


def test_bootstrap_token_command_without_secret(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    code = main(["bootstrap-token", "--runtime-dir", str(tmp_path / "runtime-vuoto")])
    assert code == EXIT_ERROR
    assert capsys.readouterr().out == ""


def test_scripts_executable() -> None:
    base = Path(__file__).resolve().parents[1] / "scripts"
    for script in ("check.sh", "test.sh"):
        path = base / script
        assert path.exists()
        assert stat.S_IMODE(path.stat().st_mode) & 0o111


def test_admin_token_command(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    runtime_dir = tmp_path / "run"
    code = main(["admin-token", "--runtime-dir", str(runtime_dir)])
    assert code == EXIT_OK
    captured = capsys.readouterr()
    token = captured.out.strip()
    assert token.startswith("rts_")
    assert "admin-token" in captured.err
    path = runtime_dir / "admin-token.json"
    assert path.exists()
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["token"] == token
    assert "expires_at" in data


def test_cli_help_lists_admin_token(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as excinfo:
        main(["--help"])
    assert excinfo.value.code == 0
    out = capsys.readouterr().out
    assert "admin-token" in out
    assert "bootstrap-token" in out
