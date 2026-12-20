import sqlite3
from pathlib import Path

import pytest

from player_three import cli


def test_migrate_creates_database(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    path = tmp_path / "p3.db"
    assert cli.main(["migrate", "--db", str(path)]) == 0
    assert "version 0" in capsys.readouterr().out
    conn = sqlite3.connect(path)
    assert conn.execute("SELECT count(*) FROM schema_version").fetchone() == (0,)
    conn.close()


def test_migrate_reads_db_from_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = tmp_path / "env.db"
    monkeypatch.setenv("P3_DB", str(path))
    assert cli.main(["migrate"]) == 0
    assert path.exists()


def test_migrate_requires_a_path(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("P3_DB", raising=False)
    with pytest.raises(SystemExit, match="P3_DB"):
        cli.main(["migrate"])


def test_command_is_required() -> None:
    with pytest.raises(SystemExit):
        cli.main([])


def test_serve_defaults() -> None:
    args = cli.build_parser().parse_args(["serve"])
    assert (args.host, args.port) == ("127.0.0.1", 8080)
