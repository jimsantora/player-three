"""Write build/tool_schemas.json from the Pydantic models in player_three.tools.

uv run python scripts/gen_tool_schemas.py           # regenerate
uv run python scripts/gen_tool_schemas.py --check   # CI: fail if the file is stale
"""

import argparse
import json
import sys
from pathlib import Path

from player_three.tools.registry import tool_schemas

OUTPUT = Path(__file__).resolve().parent.parent / "build" / "tool_schemas.json"


def render() -> str:
    return json.dumps(tool_schemas(), indent=2, sort_keys=True) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="fail if the file is out of date")
    args = parser.parse_args()

    expected = render()
    if args.check:
        actual = OUTPUT.read_text(encoding="utf-8") if OUTPUT.exists() else ""
        if actual != expected:
            print(
                f"{OUTPUT.name} is out of date; run scripts/gen_tool_schemas.py and commit it",
                file=sys.stderr,
            )
            return 1
        print(f"{OUTPUT.name} is current")
        return 0

    OUTPUT.parent.mkdir(exist_ok=True)
    OUTPUT.write_text(expected, encoding="utf-8")
    print(f"wrote {OUTPUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
