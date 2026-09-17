"""Credential and access-token storage for the Zerodha MCP server.

Kite Connect access tokens are short lived: one is minted per login and stops
working the next morning, so the token is kept in a small JSON file that the
``login`` command rewrites and the server reads on every call.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

IST = timezone(timedelta(hours=5, minutes=30))

# Kite invalidates access tokens every morning. The exact moment is not part of
# the API contract, so this is used only for advisory "looks expired" hints --
# a TokenException from the API is always the authoritative answer.
TOKEN_EXPIRY_IST_HOUR = 7
TOKEN_EXPIRY_IST_MINUTE = 30


class ConfigError(RuntimeError):
    """Raised when credentials are missing or unreadable."""


def config_dir() -> Path:
    override = os.environ.get("ZERODHA_MCP_HOME")
    if override:
        return Path(override).expanduser()
    return Path.home() / ".config" / "zerodha-mcp"


def config_file() -> Path:
    return config_dir() / "config.json"


def token_file() -> Path:
    return config_dir() / "token.json"


@dataclass(frozen=True)
class Credentials:
    api_key: str
    api_secret: str | None = None

    def require_secret(self) -> str:
        if not self.api_secret:
            raise ConfigError(
                "KITE_API_SECRET is not set. Add it to the environment or to "
                f"{config_file()} (key: api_secret) before logging in."
            )
        return self.api_secret


def _read_json(path: Path) -> dict:
    try:
        with path.open("r", encoding="utf-8") as handle:
            data = json.load(handle)
    except FileNotFoundError:
        return {}
    except (OSError, json.JSONDecodeError) as exc:
        raise ConfigError(f"Could not read {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise ConfigError(f"Expected a JSON object in {path}")
    return data


def _write_json_private(path: Path, payload: dict) -> None:
    """Write JSON readable only by the current user."""
    path.parent.mkdir(parents=True, exist_ok=True)
    os.chmod(path.parent, 0o700)
    tmp = path.with_suffix(path.suffix + ".tmp")
    # Create with 0600 from the start so the secret is never world readable.
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, sort_keys=True)
        handle.write("\n")
    os.replace(tmp, path)


def load_credentials() -> Credentials:
    """Load API credentials from the environment, falling back to config.json."""
    stored = _read_json(config_file())
    api_key = os.environ.get("KITE_API_KEY") or stored.get("api_key")
    api_secret = os.environ.get("KITE_API_SECRET") or stored.get("api_secret")
    if not api_key:
        raise ConfigError(
            "No Kite API key found. Set KITE_API_KEY (and KITE_API_SECRET), or "
            f"write them to {config_file()}. Create an app at "
            "https://developers.kite.trade to get them."
        )
    return Credentials(api_key=str(api_key), api_secret=str(api_secret) if api_secret else None)


@dataclass(frozen=True)
class TokenRecord:
    access_token: str
    api_key: str
    login_time: datetime | None = None
    user_id: str | None = None
    user_name: str | None = None

    def to_json(self) -> dict:
        return {
            "access_token": self.access_token,
            "api_key": self.api_key,
            "login_time": self.login_time.isoformat() if self.login_time else None,
            "user_id": self.user_id,
            "user_name": self.user_name,
        }

    @classmethod
    def from_json(cls, data: dict) -> "TokenRecord":
        login_time = data.get("login_time")
        parsed: datetime | None = None
        if login_time:
            try:
                parsed = datetime.fromisoformat(login_time)
            except ValueError:
                parsed = None
        return cls(
            access_token=str(data["access_token"]),
            api_key=str(data.get("api_key", "")),
            login_time=parsed,
            user_id=data.get("user_id"),
            user_name=data.get("user_name"),
        )

    def expires_at(self) -> datetime | None:
        """Approximate expiry: the first 07:30 IST strictly after login."""
        if not self.login_time:
            return None
        login_ist = self.login_time.astimezone(IST) if self.login_time.tzinfo else self.login_time.replace(tzinfo=IST)
        expiry = login_ist.replace(
            hour=TOKEN_EXPIRY_IST_HOUR,
            minute=TOKEN_EXPIRY_IST_MINUTE,
            second=0,
            microsecond=0,
        )
        if expiry <= login_ist:
            expiry += timedelta(days=1)
        return expiry

    def looks_expired(self, now: datetime | None = None) -> bool:
        expiry = self.expires_at()
        if expiry is None:
            return False
        now = now or datetime.now(timezone.utc)
        return now.astimezone(IST) >= expiry


def load_token() -> TokenRecord | None:
    data = _read_json(token_file())
    if not data.get("access_token"):
        return None
    return TokenRecord.from_json(data)


def save_token(record: TokenRecord) -> Path:
    path = token_file()
    _write_json_private(path, record.to_json())
    return path


def clear_token() -> bool:
    try:
        token_file().unlink()
        return True
    except FileNotFoundError:
        return False
