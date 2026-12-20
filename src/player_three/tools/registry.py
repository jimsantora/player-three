"""The one list of tools the server exposes; `scripts/gen_tool_schemas.py` reads it.

Schemas come only from these Pydantic models (CLAUDE.md rule 9). The first tools, `whoami`
and `sync_status`, arrive in M1.
"""

from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    input_model: type[BaseModel]
    output_model: type[BaseModel]
    admin: bool = False

    def schema(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "description": self.description,
            "admin": self.admin,
            "inputSchema": self.input_model.model_json_schema(),
            "outputSchema": self.output_model.model_json_schema(),
        }


TOOLS: tuple[ToolSpec, ...] = ()


def tool_schemas() -> dict[str, Any]:
    return {"tools": [spec.schema() for spec in sorted(TOOLS, key=lambda s: s.name)]}
