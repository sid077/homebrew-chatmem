import json
import os
import stat

import pytest

from zerodha_mcp import config


@pytest.fixture(autouse=True)
def isolated_home(tmp_path, monkeypatch):
    monkeypatch.setenv("ZERODHA_MCP_HOME", str(tmp_path / "zerodha"))
    monkeypatch.delenv("KITE_API_KEY", raising=False)
    monkeypatch.delenv("KITE_API_SECRET", raising=False)
    return tmp_path


def test_environment_credentials_win_over_the_config_file(monkeypatch):
    config.config_file().parent.mkdir(parents=True, exist_ok=True)
    config.config_file().write_text(json.dumps({"api_key": "from-file", "api_secret": "file-secret"}))

    assert config.load_credentials().api_key == "from-file"

    monkeypatch.setenv("KITE_API_KEY", "from-env")
    assert config.load_credentials().api_key == "from-env"
    assert config.load_credentials().api_secret == "file-secret"


def test_missing_credentials_point_at_the_fix():
    with pytest.raises(config.ConfigError) as excinfo:
        config.load_credentials()
    assert "KITE_API_KEY" in str(excinfo.value)


def test_token_round_trips_and_is_written_private():
    record = config.TokenRecord("secret-token", "key", user_id="AB1234", user_name="Test User")
    path = config.save_token(record)

    mode = stat.S_IMODE(os.stat(path).st_mode)
    assert mode == 0o600, f"token file should not be readable by others, got {oct(mode)}"

    loaded = config.load_token()
    assert loaded.access_token == "secret-token"
    assert loaded.user_id == "AB1234"


def test_load_token_returns_none_when_absent():
    assert config.load_token() is None


def test_logout_removes_the_token():
    config.save_token(config.TokenRecord("tok", "key"))
    assert config.clear_token() is True
    assert config.load_token() is None
    assert config.clear_token() is False


def test_corrupt_config_is_reported_not_swallowed():
    config.config_file().parent.mkdir(parents=True, exist_ok=True)
    config.config_file().write_text("{not json")
    with pytest.raises(config.ConfigError):
        config.load_credentials()
