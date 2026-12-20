import json
from pathlib import Path

from player_three.tools.registry import TOOLS, tool_schemas

COMMITTED = Path(__file__).resolve().parent.parent / "build" / "tool_schemas.json"


def test_committed_schemas_match_models() -> None:
    assert json.loads(COMMITTED.read_text(encoding="utf-8")) == tool_schemas()


def test_tool_names_unique() -> None:
    names = [spec.name for spec in TOOLS]
    assert len(names) == len(set(names))
