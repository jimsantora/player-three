"""The HTTP application served by `player-three serve`.

M0 serves only the liveness probe. The MCP endpoint, protected-resource metadata and
`/readyz` arrive with the auth layer in M1.
"""

from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Route


async def healthz(_: Request) -> JSONResponse:
    """Liveness: the process is up and serving. Deliberately touches nothing else."""
    return JSONResponse({"status": "ok"})


def create_app() -> Starlette:
    return Starlette(routes=[Route("/healthz", healthz, methods=["GET"])])
