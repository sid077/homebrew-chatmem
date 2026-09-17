import httpx
import pytest

import fixtures
from zerodha_mcp.kite import KiteClient, KiteError, TokenExpired, normalise_instruments


def _client(handler) -> KiteClient:
    return KiteClient("apikey", "token", transport=httpx.MockTransport(handler))


async def test_holdings_sends_kite_auth_headers():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["auth"] = request.headers.get("authorization")
        seen["version"] = request.headers.get("x-kite-version")
        return httpx.Response(200, json={"status": "success", "data": fixtures.HOLDINGS})

    async with _client(handler) as client:
        data = await client.holdings()

    assert data == fixtures.HOLDINGS
    assert seen["url"] == "https://api.kite.trade/portfolio/holdings"
    assert seen["auth"] == "token apikey:token"
    assert seen["version"] == "3"


async def test_mf_holdings_hits_the_coin_endpoint():
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/mf/holdings"
        return httpx.Response(200, json={"status": "success", "data": fixtures.MF_HOLDINGS})

    async with _client(handler) as client:
        assert await client.mf_holdings() == fixtures.MF_HOLDINGS


async def test_expired_token_raises_a_token_error_with_a_next_step():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            403,
            json={"status": "error", "error_type": "TokenException", "message": "Invalid `api_key` or `access_token`."},
        )

    async with _client(handler) as client:
        with pytest.raises(TokenExpired) as excinfo:
            await client.holdings()

    assert "zerodha-mcp login" in str(excinfo.value)


async def test_other_api_errors_keep_their_message():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            400, json={"status": "error", "error_type": "InputException", "message": "bad input"}
        )

    async with _client(handler) as client:
        with pytest.raises(KiteError) as excinfo:
            await client.positions()

    assert excinfo.value.error_type == "InputException"
    assert "bad input" in str(excinfo.value)


async def test_non_json_response_is_reported_clearly():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(502, text="<html>gateway</html>", headers={"content-type": "text/html"})

    async with _client(handler) as client:
        with pytest.raises(KiteError) as excinfo:
            await client.margins()

    assert "502" in str(excinfo.value)


async def test_network_failures_are_wrapped():
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("no route to host")

    async with _client(handler) as client:
        with pytest.raises(KiteError) as excinfo:
            await client.profile()

    assert "Could not reach the Kite API" in str(excinfo.value)


async def test_quote_passes_each_instrument_as_a_repeated_param():
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.params.get_list("i") == ["NSE:INFY", "BSE:TCS"]
        return httpx.Response(200, json={"status": "success", "data": {}})

    async with _client(handler) as client:
        await client.quote(["NSE:INFY", "BSE:TCS"])


def test_bare_symbols_default_to_nse():
    assert normalise_instruments([" infy ", "BSE:TCS", ""]) == ["NSE:INFY", "BSE:TCS"]
