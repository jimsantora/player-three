from starlette.testclient import TestClient

from player_three.http import create_app


def test_healthz() -> None:
    with TestClient(create_app()) as client:
        response = client.get("/healthz")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_healthz_is_get_only() -> None:
    with TestClient(create_app()) as client:
        assert client.post("/healthz").status_code == 405


def test_no_other_routes_yet() -> None:
    with TestClient(create_app()) as client:
        assert client.get("/mcp").status_code == 404
