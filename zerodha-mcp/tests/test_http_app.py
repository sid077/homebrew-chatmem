import pytest

from zerodha_mcp import http_app
from zerodha_mcp.server import build_server


@pytest.fixture
def server():
    return build_server()


def test_non_loopback_bind_without_a_token_is_refused(server, monkeypatch):
    monkeypatch.delenv("ZERODHA_MCP_BEARER_TOKEN", raising=False)
    with pytest.raises(http_app.HttpConfigError) as excinfo:
        http_app.build_app(server, host="0.0.0.0")
    assert "ZERODHA_MCP_BEARER_TOKEN" in str(excinfo.value)


def test_loopback_bind_without_a_token_is_allowed(server, monkeypatch):
    monkeypatch.delenv("ZERODHA_MCP_BEARER_TOKEN", raising=False)
    assert http_app.build_app(server, host="127.0.0.1") is not None


def test_bearer_token_is_enforced(server, monkeypatch):
    from starlette.testclient import TestClient

    monkeypatch.setenv("ZERODHA_MCP_BEARER_TOKEN", "s3cret")
    app = http_app.build_app(server, host="0.0.0.0")
    client = TestClient(app)

    unauthorized = client.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "ping"})
    assert unauthorized.status_code == 401

    wrong = client.post(
        "/mcp",
        json={"jsonrpc": "2.0", "id": 1, "method": "ping"},
        headers={"Authorization": "Bearer nope"},
    )
    assert wrong.status_code == 401
