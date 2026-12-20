"""`player-three` command line: `serve` and `migrate`.

`sync --due` and `users …` arrive in M2.
"""

import argparse
import os
import sys
from importlib.metadata import version
from pathlib import Path

from player_three.store import db


def _db_path(value: str | None) -> Path:
    path = value or os.environ.get("P3_DB")
    if not path:
        raise SystemExit("error: give --db or set P3_DB")
    return Path(path)


def cmd_serve(args: argparse.Namespace) -> int:
    import uvicorn

    from player_three.http import create_app

    uvicorn.run(
        create_app(),
        host=args.host,
        port=args.port,
        log_level=args.log_level,
        server_header=False,
        date_header=False,
    )
    return 0


def cmd_migrate(args: argparse.Namespace) -> int:
    path = _db_path(args.db)
    conn = db.connect(path)
    try:
        applied = db.migrate(conn)
        now = db.current_version(conn)
    except db.MigrationError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    finally:
        conn.close()
    if applied:
        print(f"{path}: applied {', '.join(f'{v:04d}' for v in applied)}; now at version {now}")
    else:
        print(f"{path}: up to date at version {now}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="player-three", description=__doc__)
    parser.add_argument("--version", action="version", version=version("player-three"))
    sub = parser.add_subparsers(dest="command", required=True)

    serve = sub.add_parser("serve", help="serve HTTP (/healthz)")
    serve.add_argument("--host", default="127.0.0.1", help="bind address (default 127.0.0.1)")
    serve.add_argument("--port", type=int, default=8080, help="port (default 8080)")
    serve.add_argument(
        "--log-level", default="info", choices=["critical", "error", "warning", "info", "debug"]
    )
    serve.set_defaults(func=cmd_serve)

    migrate = sub.add_parser("migrate", help="create the database and apply migrations")
    migrate.add_argument("--db", help="SQLite file (default: $P3_DB)")
    migrate.set_defaults(func=cmd_migrate)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
