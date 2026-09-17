import pytest
from mcp.server.mcpserver.exceptions import ToolError

import fixtures
from zerodha_mcp import server as server_module
from zerodha_mcp.kite import TokenExpired


class FakeKite:
    api_key = "key"
    access_token = "token"

    def __init__(self):
        self.calls = []

    async def holdings(self):
        self.calls.append("holdings")
        return fixtures.HOLDINGS

    async def mf_holdings(self):
        self.calls.append("mf_holdings")
        return fixtures.MF_HOLDINGS

    async def mf_sips(self):
        return fixtures.MF_SIPS

    async def mf_orders(self):
        return fixtures.MF_ORDERS

    async def margins(self):
        self.calls.append("margins")
        return fixtures.MARGINS

    async def positions(self):
        return fixtures.POSITIONS

    async def profile(self):
        return {"user_id": "AB1234", "user_name": "Test User", "email": "t@example.com", "broker": "ZERODHA"}

    async def quote(self, instruments):
        return {
            "NSE:INFY": {
                "last_price": 1100.0,
                "net_change": 20.0,
                "volume": 1234,
                "ohlc": {"open": 1080.0, "high": 1105.0, "low": 1075.0, "close": 1080.0},
            }
        }


class FakeSession:
    def __init__(self, client=None, error=None):
        self._client = client or FakeKite()
        self._error = error

    async def client(self):
        if self._error:
            raise self._error
        return self._client


@pytest.fixture
def mcp_server(monkeypatch):
    monkeypatch.setattr(server_module, "session", FakeSession())
    return server_module.build_server()


async def _call(server, name, arguments=None):
    return await server.call_tool(name, arguments or {})


async def test_every_tool_is_advertised_read_only(mcp_server):
    tools = await mcp_server.list_tools()
    names = {tool.name for tool in tools}
    assert names == {
        "get_auth_status",
        "get_portfolio_summary",
        "get_equity_holdings",
        "get_mutual_fund_holdings",
        "get_mutual_fund_sips",
        "get_mutual_fund_orders",
        "get_positions",
        "get_funds",
        "get_quotes",
        "get_profile",
    }
    assert not any(name.startswith(("place", "cancel", "modify")) for name in names)
    for tool in tools:
        if tool.name == "get_auth_status":
            continue
        assert tool.annotations and tool.annotations.read_only_hint is True
    assert all(tool.description for tool in tools)


async def test_portfolio_summary_merges_stocks_and_mutual_funds(mcp_server):
    result = await _call(mcp_server, "get_portfolio_summary")
    data = result.structured_content
    assert data["current_value"] == 54200.0
    assert data["split"]["mutual_funds"]["count"] == 2
    assert data["available_cash"] == 25000.0


async def test_portfolio_summary_can_skip_the_funds_call(monkeypatch):
    client = FakeKite()
    monkeypatch.setattr(server_module, "session", FakeSession(client))
    server = server_module.build_server()

    await _call(server, "get_portfolio_summary", {"include_cash": False})
    assert "margins" not in client.calls


async def test_equity_and_mutual_fund_tools_return_their_own_slices(mcp_server):
    equity = (await _call(mcp_server, "get_equity_holdings")).structured_content
    assert [row["symbol"] for row in equity["holdings"]] == ["TCS", "INFY"]

    funds = (await _call(mcp_server, "get_mutual_fund_holdings")).structured_content
    assert funds["totals"]["current_value"] == 22000.0

    sips = (await _call(mcp_server, "get_mutual_fund_sips")).structured_content
    assert sips["totals"]["monthly_commitment"] == 10000.0

    orders = (await _call(mcp_server, "get_mutual_fund_orders", {"limit": 1})).structured_content
    assert orders["truncated"] is True


async def test_quotes_reject_an_empty_symbol_list(mcp_server):
    with pytest.raises(ToolError) as excinfo:
        await _call(mcp_server, "get_quotes", {"symbols": []})
    assert "at least one symbol" in str(excinfo.value)


async def test_quotes_report_symbols_kite_did_not_return(mcp_server):
    data = (await _call(mcp_server, "get_quotes", {"symbols": ["infy", "NSE:NOSUCH"]})).structured_content
    assert data["quotes"]["NSE:INFY"]["last_price"] == 1100.0
    assert data["not_found"] == ["NSE:NOSUCH"]


async def test_expired_session_becomes_an_actionable_tool_error(monkeypatch):
    monkeypatch.setattr(
        server_module,
        "session",
        FakeSession(error=TokenExpired("No Kite access token stored. Run `zerodha-mcp login`.")),
    )
    server = server_module.build_server()

    with pytest.raises(ToolError) as excinfo:
        await _call(server, "get_equity_holdings")
    assert "zerodha-mcp login" in str(excinfo.value)
