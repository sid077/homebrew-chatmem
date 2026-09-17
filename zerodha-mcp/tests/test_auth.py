from datetime import datetime, timedelta, timezone

import httpx
import pytest

from zerodha_mcp import auth, config
from zerodha_mcp.config import IST, Credentials, TokenRecord
from zerodha_mcp.kite import KiteError


def test_checksum_matches_the_documented_recipe():
    import hashlib

    expected = hashlib.sha256(b"keyrequestsecret").hexdigest()
    assert auth.checksum("key", "request", "secret") == expected


@pytest.mark.parametrize(
    "value",
    [
        "abc123",
        "https://example.com/redirect?request_token=abc123&action=login&status=success",
        "http://127.0.0.1:8765/?action=login&request_token=abc123",
    ],
)
def test_parse_request_token_accepts_tokens_and_redirect_urls(value):
    assert auth.parse_request_token(value) == "abc123"


@pytest.mark.parametrize("value", ["", "   ", "https://example.com/redirect?status=success"])
def test_parse_request_token_rejects_junk(value):
    with pytest.raises(ValueError):
        auth.parse_request_token(value)


def test_exchange_request_token_posts_a_signed_payload():
    captured = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["path"] = request.url.path
        captured["body"] = dict(httpx.QueryParams(request.content.decode()))
        return httpx.Response(
            200,
            json={
                "status": "success",
                "data": {
                    "access_token": "fresh-token",
                    "user_id": "AB1234",
                    "user_name": "Test User",
                    "login_time": "2026-09-17 09:15:00",
                },
            },
        )

    record = auth.exchange_request_token(
        Credentials("key", "secret"), "reqtok", transport=httpx.MockTransport(handler)
    )

    assert captured["path"] == "/session/token"
    assert captured["body"]["checksum"] == auth.checksum("key", "reqtok", "secret")
    assert "secret" not in captured["body"].values()
    assert record.access_token == "fresh-token"
    assert record.user_id == "AB1234"


def test_exchange_request_token_surfaces_api_errors():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            403,
            json={"status": "error", "error_type": "TokenException", "message": "Invalid `checksum`."},
        )

    with pytest.raises(KiteError) as excinfo:
        auth.exchange_request_token(
            Credentials("key", "secret"), "reqtok", transport=httpx.MockTransport(handler)
        )

    assert "Invalid `checksum`" in str(excinfo.value)


def test_login_without_a_secret_explains_what_is_missing():
    with pytest.raises(config.ConfigError):
        Credentials("key", None).require_secret()


def test_token_expiry_is_the_next_seven_thirty_ist():
    record = TokenRecord("tok", "key", login_time=datetime(2026, 9, 17, 9, 15, tzinfo=IST))
    assert record.expires_at() == datetime(2026, 9, 18, 7, 30, tzinfo=IST)

    early = TokenRecord("tok", "key", login_time=datetime(2026, 9, 17, 6, 0, tzinfo=IST))
    assert early.expires_at() == datetime(2026, 9, 17, 7, 30, tzinfo=IST)


def test_looks_expired_tracks_the_clock():
    record = TokenRecord("tok", "key", login_time=datetime(2026, 9, 17, 9, 15, tzinfo=IST))
    assert not record.looks_expired(now=datetime(2026, 9, 17, 18, 0, tzinfo=IST))
    assert record.looks_expired(now=datetime(2026, 9, 18, 8, 0, tzinfo=IST))


def test_token_without_a_login_time_is_not_assumed_expired():
    assert TokenRecord("tok", "key").looks_expired() is False
