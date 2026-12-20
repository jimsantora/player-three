import sqlite3
from pathlib import Path

import pytest

from player_three.store import db


def write(directory: Path, name: str, sql: str) -> None:
    (directory / name).write_text(sql, encoding="utf-8")


def test_connect_sets_required_pragmas(tmp_path: Path) -> None:
    conn = db.connect(tmp_path / "p3.db")
    assert conn.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
    assert conn.execute("PRAGMA busy_timeout").fetchone()[0] == db.BUSY_TIMEOUT_MS
    assert conn.execute("PRAGMA foreign_keys").fetchone()[0] == 1
    conn.close()


def test_migrate_creates_database_and_schema_version(tmp_path: Path) -> None:
    path = tmp_path / "new.db"
    conn = db.connect(path)
    assert db.migrate(conn) == []  # this image ships no migrations yet
    assert path.exists()
    assert db.current_version(conn) == 0
    tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert "schema_version" in tables
    conn.close()


def test_applies_pending_in_order_once(tmp_path: Path) -> None:
    write(tmp_path, "0002_b.sql", "CREATE TABLE b (id INTEGER PRIMARY KEY);")
    write(tmp_path, "0001_a.sql", "CREATE TABLE a (id INTEGER PRIMARY KEY);")
    write(tmp_path, "README.md", "ignored")
    migrations = db.load_migrations(tmp_path)
    assert [m.version for m in migrations] == [1, 2]

    conn = db.connect(tmp_path / "p3.db")
    assert db.migrate(conn, migrations) == [1, 2]
    assert db.migrate(conn, migrations) == []
    rows = conn.execute("SELECT version, name FROM schema_version ORDER BY version").fetchall()
    assert rows == [(1, "a"), (2, "b")]
    conn.close()


def test_failed_migration_rolls_back_entirely(tmp_path: Path) -> None:
    write(tmp_path, "0001_ok.sql", "CREATE TABLE ok (id INTEGER PRIMARY KEY);")
    write(tmp_path, "0002_bad.sql", "CREATE TABLE half (id INTEGER); THIS IS NOT SQL;")
    conn = db.connect(tmp_path / "p3.db")
    with pytest.raises(db.MigrationError, match="0002_bad"):
        db.migrate(conn, db.load_migrations(tmp_path))
    assert db.current_version(conn) == 1
    assert not conn.in_transaction
    tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert "half" not in tables
    conn.close()


def test_refuses_database_newer_than_image(tmp_path: Path) -> None:
    write(tmp_path, "0001_a.sql", "CREATE TABLE a (id INTEGER);")
    conn = db.connect(tmp_path / "p3.db")
    db.migrate(conn, db.load_migrations(tmp_path))
    with pytest.raises(db.MigrationError, match="newer than this image"):
        db.migrate(conn, [])
    conn.close()


@pytest.mark.parametrize(
    ("files", "message"),
    [
        (["0001_a.sql", "0001_b.sql"], "share version"),
        (["0000_a.sql"], "start at 0001"),
    ],
)
def test_rejects_bad_migration_sets(tmp_path: Path, files: list[str], message: str) -> None:
    for name in files:
        write(tmp_path, name, "SELECT 1;")
    with pytest.raises(db.MigrationError, match=message):
        db.load_migrations(tmp_path)


def test_bundled_migrations_are_well_formed() -> None:
    migrations = db.load_migrations()
    versions = [m.version for m in migrations]
    assert versions == list(range(1, len(versions) + 1)), "versions must be contiguous from 0001"
    for migration in migrations:
        sqlite3.connect(":memory:").executescript(migration.sql)
