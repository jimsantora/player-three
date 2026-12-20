"""SQLite connections and the migration runner (spec §9, CLAUDE.md rule 12).

Connections run in autocommit mode (`isolation_level=None`); code that writes opens short
explicit transactions. Every connection gets WAL, a busy timeout and foreign keys.
"""

import re
import sqlite3
from dataclasses import dataclass
from importlib import resources
from importlib.resources.abc import Traversable
from pathlib import Path

BUSY_TIMEOUT_MS = 5000

_MIGRATION_NAME = re.compile(r"^(\d{4})_([a-z0-9_]+)\.sql$")

_SCHEMA_VERSION_DDL = """
CREATE TABLE IF NOT EXISTS schema_version (
    version    INTEGER PRIMARY KEY,
    name       TEXT    NOT NULL,
    applied_at TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
) STRICT
"""


class MigrationError(RuntimeError):
    """The database and the migrations shipped in this image disagree, or one failed."""


@dataclass(frozen=True)
class Migration:
    version: int
    name: str
    sql: str


def connect(path: str | Path) -> sqlite3.Connection:
    """Open the database with the settings every process must use."""
    conn = sqlite3.connect(path, timeout=BUSY_TIMEOUT_MS / 1000, isolation_level=None)
    conn.execute(f"PRAGMA busy_timeout = {BUSY_TIMEOUT_MS}")
    mode = conn.execute("PRAGMA journal_mode = WAL").fetchone()[0]
    if mode != "wal":
        conn.close()
        raise MigrationError(f"could not enable WAL on {path} (journal_mode={mode})")
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA synchronous = NORMAL")
    return conn


def bundled_migrations() -> Traversable:
    return resources.files("player_three.store.migrations")


def load_migrations(source: Traversable | Path | None = None) -> list[Migration]:
    """Read `NNNN_name.sql` files in version order. Other files are ignored."""
    directory = bundled_migrations() if source is None else source
    found: dict[int, Migration] = {}
    for entry in directory.iterdir():
        match = _MIGRATION_NAME.match(entry.name)
        if match is None or not entry.is_file():
            continue
        version = int(match.group(1))
        if version == 0:
            raise MigrationError(f"{entry.name}: versions start at 0001")
        if version in found:
            raise MigrationError(f"two migrations share version {version:04d}")
        found[version] = Migration(version, match.group(2), entry.read_text(encoding="utf-8"))
    return [found[v] for v in sorted(found)]


def current_version(conn: sqlite3.Connection) -> int:
    """Highest applied version, or 0 for a database with no migrations applied."""
    row = conn.execute("SELECT max(version) FROM schema_version").fetchone()
    return int(row[0] or 0)


def migrate(conn: sqlite3.Connection, migrations: list[Migration] | None = None) -> list[int]:
    """Create `schema_version` if needed and apply pending migrations, each in one transaction.

    Returns the versions applied. Refuses a database that is newer than this image.
    """
    pending_source = load_migrations() if migrations is None else migrations
    conn.execute(_SCHEMA_VERSION_DDL)
    current = current_version(conn)
    latest = pending_source[-1].version if pending_source else 0
    if current > latest:
        raise MigrationError(
            f"database is at schema version {current}, newer than this image ({latest})"
        )

    applied: list[int] = []
    for migration in pending_source:
        if migration.version <= current:
            continue
        # executescript() commits any open transaction first, so BEGIN/COMMIT live in the
        # script itself. Version and name come from the validated file name, never user input.
        script = (
            "BEGIN IMMEDIATE;\n"
            f"{migration.sql}\n;\n"
            "INSERT INTO schema_version (version, name) "
            f"VALUES ({migration.version}, '{migration.name}');\n"
            "COMMIT;"
        )
        try:
            conn.executescript(script)
        except sqlite3.Error as exc:
            if conn.in_transaction:
                conn.execute("ROLLBACK")
            raise MigrationError(
                f"migration {migration.version:04d}_{migration.name} failed: {exc}"
            ) from exc
        applied.append(migration.version)
    return applied
