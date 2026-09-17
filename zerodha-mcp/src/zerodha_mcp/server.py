"""MCP server exposing Zerodha Kite and Coin holdings as read-only tools."""

from __future__ import annotations

import asyncio
import functools
from datetime import datetime, timezone
from typing import Any, Awaitable, Callable, TypeVar

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations

from . import portfolio
from .config import ConfigError, TokenRecord, load_credentials, load_token
from .kite import KiteClient, KiteError, TokenExpired, normalise_instruments

INSTRUCTIONS = """\
Read-only access to the user's Zerodha account via the Kite Connect API.

- `get_portfolio_summary` is the best starting point: it returns net worth,
  invested vs current value, and the split between stocks and mutual funds.
- Stocks held in the demat account come from `get_equity_holdings`; intraday and
  F&O exposure comes from `get_positions`.
- Mutual funds bought through Coin come from `get_mutual_fund_holdings`, with
  `get_mutual_fund_sips` and `get_mutual_fund_orders` for recurring investments
  and transaction history.
- All amounts are in INR. Prices are delayed or snapshot values from Kite, not a
  live ticker.
- This server cannot place, modify or cancel orders.

Access tokens expire every morning. If a tool reports an expired session, tell
the user to run `zerodha-mcp login` in a terminal; the server cannot do it.
"""

READ_ONLY = ToolAnnotations(
    read_only_hint=True,
    destructive_hint=False,
    idempotent_hint=True,
    open_world_hint=True,
)

T = TypeVar("T")


class KiteSession:
    """Holds one Kite client, rebuilt whenever the stored token changes."""

    def __init__(self) -> None:
        self._client: KiteClient | None = None
        self._lock = asyncio.Lock()

    async def client(self) -> KiteClient:
        credentials = load_credentials()
        record = load_token()
        if record is None:
            raise TokenExpired(
                "No Kite access token stored. Run `zerodha-mcp login` in a terminal to sign in."
            )
        if record.api_key and record.api_key != credentials.api_key:
            raise TokenExpired(
                "The stored access token belongs to a different Kite API key. Run `zerodha-mcp login` again."
            )
        async with self._lock:
            if (
                self._client is None
                or self._client.access_token != record.access_token
                or self._client.api_key != credentials.api_key
            ):
                if self._client is not None:
                    await self._client.aclose()
                self._client = KiteClient(credentials.api_key, record.access_token)
            return self._client

    async def aclose(self) -> None:
        async with self._lock:
            if self._client is not None:
                await self._client.aclose()
                self._client = None


session = KiteSession()


def _handle_errors(func: Callable[..., Awaitable[T]]) -> Callable[..., Awaitable[T]]:
    """Surface Kite and config problems as readable tool errors."""

    @functools.wraps(func)
    async def wrapper(*args: Any, **kwargs: Any) -> T:
        try:
            return await func(*args, **kwargs)
        except TokenExpired as exc:
            raise ToolError(f"Zerodha session expired: {exc}") from exc
        except ConfigError as exc:
            raise ToolError(str(exc)) from exc
        except KiteError as exc:
            raise ToolError(f"Kite API error: {exc}") from exc

    return wrapper


def _token_status(record: TokenRecord | None) -> dict:
    if record is None:
        return {
            "authenticated": False,
            "reason": "no access token stored",
            "next_step": "Run `zerodha-mcp login` in a terminal.",
        }
    expires_at = record.expires_at()
    return {
        "authenticated": not record.looks_expired(),
        "user_id": record.user_id,
        "user_name": record.user_name,
        "login_time": record.login_time.isoformat() if record.login_time else None,
        "expires_at_approx": expires_at.isoformat() if expires_at else None,
        "note": "Kite access tokens are invalidated every morning; expiry above is approximate.",
        "next_step": (
            "Run `zerodha-mcp login` in a terminal."
            if record.looks_expired()
            else "No action needed."
        ),
    }


def build_server() -> MCPServer:
    server = MCPServer(
        name="zerodha",
        title="Zerodha (Kite + Coin)",
        instructions=INSTRUCTIONS,
        version="0.1.0",
    )

    @server.tool(
        name="get_auth_status",
        description=(
            "Check whether a valid Zerodha session exists, who it belongs to, and when it expires. "
            "Use this first if other tools report an expired session."
        ),
        annotations=READ_ONLY,
    )
    async def get_auth_status() -> dict[str, Any]:
        try:
            credentials = load_credentials()
        except ConfigError as exc:
            return {"authenticated": False, "reason": str(exc)}
        status = _token_status(load_token())
        status["api_key_configured"] = bool(credentials.api_key)
        status["checked_at"] = datetime.now(timezone.utc).isoformat()
        return status

    @server.tool(
        name="get_portfolio_summary",
        description=(
            "Net worth across the whole Zerodha account: total invested value, current value, overall "
            "profit/loss, today's P&L, the split between stocks and mutual funds, and the largest holdings "
            "of each. Best first call for any question about how the portfolio is doing."
        ),
        annotations=READ_ONLY,
    )
    @_handle_errors
    async def get_portfolio_summary(include_cash: bool = True) -> dict[str, Any]:
        client = await session.client()
        tasks = [client.holdings(), client.mf_holdings()]
        if include_cash:
            tasks.append(client.margins())
        results = await asyncio.gather(*tasks)
        equity = portfolio.build_equity_view(results[0])
        mutual_funds = portfolio.build_mf_view(results[1])
        funds = portfolio.build_funds_view(results[2]) if include_cash else None
        return portfolio.build_overview(equity, mutual_funds, funds)

    @server.tool(
        name="get_equity_holdings",
        description=(
            "Stocks and ETFs held in the demat account, with quantity, average buy price, last traded price, "
            "invested and current value, profit/loss, today's change and portfolio weight. Includes shares "
            "still in T1 settlement and shares pledged as collateral."
        ),
        annotations=READ_ONLY,
    )
    @_handle_errors
    async def get_equity_holdings(include_zero_quantity: bool = False) -> dict[str, Any]:
        client = await session.client()
        return portfolio.build_equity_view(
            await client.holdings(), include_zero_quantity=include_zero_quantity
        )

    @server.tool(
        name="get_mutual_fund_holdings",
        description=(
            "Mutual fund investments held through Zerodha Coin, with units, average and latest NAV, folio "
            "number, invested and current value, profit/loss and portfolio weight."
        ),
        annotations=READ_ONLY,
    )
    @_handle_errors
    async def get_mutual_fund_holdings() -> dict[str, Any]:
        client = await session.client()
        return portfolio.build_mf_view(await client.mf_holdings())

    @server.tool(
        name="get_mutual_fund_sips",
        description=(
            "Systematic investment plans set up on Coin: fund, instalment amount, frequency, next instalment "
            "date and progress, plus the total monthly commitment."
        ),
        annotations=READ_ONLY,
    )
    @_handle_errors
    async def get_mutual_fund_sips(active_only: bool = True) -> dict[str, Any]:
        client = await session.client()
        return portfolio.build_sips_view(await client.mf_sips(), active_only=active_only)

    @server.tool(
        name="get_mutual_fund_orders",
        description=(
            "Mutual fund purchase and redemption orders placed through Coin, newest first. Optionally filter "
            "by status (COMPLETE, REJECTED, CANCELLED, ...)."
        ),
        annotations=READ_ONLY,
    )
    @_handle_errors
    async def get_mutual_fund_orders(limit: int = 50, status: str | None = None) -> dict[str, Any]:
        client = await session.client()
        limit = max(1, min(int(limit), 500))
        return portfolio.build_mf_orders_view(await client.mf_orders(), limit=limit, status=status)

    @server.tool(
        name="get_positions",
        description=(
            "Open intraday, futures and options positions with quantity, average price, last price and "
            "realised/unrealised P&L. These are trading positions, not demat holdings."
        ),
        annotations=READ_ONLY,
    )
    @_handle_errors
    async def get_positions() -> dict[str, Any]:
        client = await session.client()
        return portfolio.build_positions_view(await client.positions())

    @server.tool(
        name="get_funds",
        description="Available cash and margin balances for the equity and commodity segments.",
        annotations=READ_ONLY,
    )
    @_handle_errors
    async def get_funds() -> dict[str, Any]:
        client = await session.client()
        return portfolio.build_funds_view(await client.margins())

    @server.tool(
        name="get_quotes",
        description=(
            "Latest market snapshot for one or more instruments. Accepts 'NSE:INFY' style symbols; a bare "
            "symbol is assumed to be NSE. Returns last price, day change and OHLC."
        ),
        annotations=READ_ONLY,
    )
    @_handle_errors
    async def get_quotes(symbols: list[str]) -> dict[str, Any]:
        instruments = normalise_instruments(symbols)
        if not instruments:
            raise ToolError("Pass at least one symbol, for example ['NSE:INFY', 'BSE:TCS'].")
        if len(instruments) > 100:
            raise ToolError("Kite accepts at most 100 instruments per quote request.")
        client = await session.client()
        raw = await client.quote(instruments)
        quotes = {}
        for instrument, data in raw.items():
            ohlc = data.get("ohlc") or {}
            quotes[instrument] = {
                "last_price": data.get("last_price"),
                "net_change": data.get("net_change"),
                "open": ohlc.get("open"),
                "high": ohlc.get("high"),
                "low": ohlc.get("low"),
                "previous_close": ohlc.get("close"),
                "volume": data.get("volume"),
                "last_trade_time": str(data.get("last_trade_time") or ""),
            }
        missing = [instrument for instrument in instruments if instrument not in quotes]
        return {"currency": "INR", "quotes": quotes, "not_found": missing}

    @server.tool(
        name="get_profile",
        description="The Zerodha account profile: user id, name, email, broker and enabled exchanges/products.",
        annotations=READ_ONLY,
    )
    @_handle_errors
    async def get_profile() -> dict[str, Any]:
        client = await session.client()
        data = await client.profile()
        return {
            "user_id": data.get("user_id"),
            "user_name": data.get("user_name"),
            "email": data.get("email"),
            "user_type": data.get("user_type"),
            "broker": data.get("broker"),
            "exchanges": data.get("exchanges"),
            "products": data.get("products"),
        }

    return server


__all__ = ["build_server", "session", "KiteSession"]
