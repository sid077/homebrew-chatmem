import pytest

from zerodha_mcp import auth, cli, config


@pytest.fixture(autouse=True)
def isolated_home(tmp_path, monkeypatch):
    monkeypatch.setenv("ZERODHA_MCP_HOME", str(tmp_path / "zerodha"))
    monkeypatch.setenv("KITE_API_KEY", "demo-key")
    monkeypatch.setenv("KITE_API_SECRET", "demo-secret")


def test_bare_invocation_starts_the_stdio_server(monkeypatch):
    started = {}

    class FakeServer:
        def run(self, transport="stdio", **kwargs):
            started["transport"] = transport

    monkeypatch.setattr("zerodha_mcp.server.build_server", lambda: FakeServer())
    assert cli.main([]) == 0
    assert started == {"transport": "stdio"}


def test_status_reports_a_missing_session(capsys):
    assert cli.main(["status"]) == 1
    out = capsys.readouterr().out
    assert "not logged in" in out
    assert "demo-secret" not in out  # never print the secret


def test_status_reports_an_active_session(capsys):
    config.save_token(config.TokenRecord("tok", "demo-key", user_id="AB1234"))
    assert cli.main(["status"]) == 0
    assert "AB1234" in capsys.readouterr().out


def test_login_with_a_request_token_stores_the_session(monkeypatch, capsys):
    def fake_exchange(credentials, request_token, **kwargs):
        assert request_token == "abc123"
        return config.TokenRecord("fresh", credentials.api_key, user_id="AB1234", user_name="Test User")

    monkeypatch.setattr(auth, "exchange_request_token", fake_exchange)
    assert cli.main(["login", "--request-token", "http://127.0.0.1:8765/?request_token=abc123"]) == 0
    assert config.load_token().access_token == "fresh"
    assert "Logged in as Test User" in capsys.readouterr().out


def test_logout_clears_the_token(capsys):
    config.save_token(config.TokenRecord("tok", "demo-key"))
    assert cli.main(["logout"]) == 0
    assert config.load_token() is None


def test_missing_credentials_exit_with_an_error(monkeypatch, capsys):
    monkeypatch.delenv("KITE_API_KEY", raising=False)
    assert cli.main(["login"]) == 1
    assert "KITE_API_KEY" in capsys.readouterr().err
