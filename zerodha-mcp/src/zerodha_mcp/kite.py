"""A deliberately read-only client for the Kite Connect v3 HTTP API.

Only GET requests are exposed. Mutual fund data for Coin is served by the same
API under the ``/mf/*`` routes, so one client covers both products.
"""

from __future__ import annotations

import os
from typing import Any, Iterable, Sequence

import httpx

API_ROOT = "https://api.kite.trade"
LOGIN_ROOT = "https://kite.zerodha.com/connect/login"
KITE_VERSION = "3"
DEFAULT_TIMEOUT = 15.0


class KiteError(RuntimeError):
    """An error reported by the Kite API."""

    def __init__(self, message: str, *, error_type: str | None = None, status_code: int | None = None):
        super().__init__(message)
        self.message = message
        self.error_type = error_type
        self.status_code = status_code


class TokenExpired(KiteError):
    """The access token is missing, revoked or past its daily expiry."""


def api_root() -> str:
    """The API endpoint, overridable with KITE_API_ROOT (tests, proxies)."""
    return os.environ.get("KITE_API_ROOT", API_ROOT).rstrip("/")


def login_url(api_key: str) -> str:
    return f"{LOGIN_ROOT}?v={KITE_VERSION}&api_key={api_key}"


def auth_header(api_key: str, access_token: str) -> str:
    return f"token {api_key}:{access_token}"


def _raise_for_payload(payload: dict, status_code: int) -> None:
    error_type = payload.get("error_type")
    message = payload.get("message") or "Kite API returned an error"
    if error_type == "TokenException" or status_code == 403:
        raise TokenExpired(
            f"{message} (run `zerodha-mcp login` to mint a fresh access token)",
            error_type=error_type,
            status_code=status_code,
        )
    raise KiteError(message, error_type=error_type, status_code=status_code)


class KiteClient:
    """Minimal async Kite Connect client. Read-only by construction."""

    def __init__(
        self,
        api_key: str,
        access_token: str,
        *,
        root: str | None = None,
        timeout: float = DEFAULT_TIMEOUT,
        transport: httpx.AsyncBaseTransport | None = None,
    ):
        self.api_key = api_key
        self.access_token = access_token
        self.root = (root or api_root()).rstrip("/")
        self._client = httpx.AsyncClient(
            base_url=self.root,
            timeout=timeout,
            transport=transport,
            headers={
                "X-Kite-Version": KITE_VERSION,
                "Authorization": auth_header(api_key, access_token),
                "User-Agent": "zerodha-mcp/0.1",
            },
        )

    async def aclose(self) -> None:
        await self._client.aclose()

    async def __aenter__(self) -> "KiteClient":
        return self

    async def __aexit__(self, *exc_info: object) -> None:
        await self.aclose()

    async def _get(self, path: str, params: dict[str, Any] | None = None) -> Any:
        try:
            response = await self._client.get(path, params=params)
        except httpx.HTTPError as exc:
            raise KiteError(f"Could not reach the Kite API: {exc}") from exc

        content_type = response.headers.get("content-type", "")
        if "json" not in content_type:
            raise KiteError(
                f"Unexpected response from {path}: HTTP {response.status_code} ({content_type or 'no content type'})",
                status_code=response.status_code,
            )
        try:
            payload = response.json()
        except ValueError as exc:
            raise KiteError(f"Could not parse the response from {path}: {exc}") from exc

        if not isinstance(payload, dict):
            raise KiteError(f"Unexpected response shape from {path}")
        if payload.get("status") == "error" or payload.get("error_type"):
            _raise_for_payload(payload, response.status_code)
        if response.status_code >= 400:
            raise KiteError(
                f"Kite API returned HTTP {response.status_code} for {path}",
                status_code=response.status_code,
            )
        return payload.get("data")

    # --- user -----------------------------------------------------------
    async def profile(self) -> dict:
        return await self._get("/user/profile")

    async def margins(self) -> dict:
        return await self._get("/user/margins")

    # --- equity ---------------------------------------------------------
    async def holdings(self) -> list[dict]:
        return await self._get("/portfolio/holdings") or []

    async def positions(self) -> dict:
        return await self._get("/portfolio/positions") or {}

    # --- mutual funds (Coin) -------------------------------------------
    async def mf_holdings(self) -> list[dict]:
        return await self._get("/mf/holdings") or []

    async def mf_sips(self) -> list[dict]:
        return await self._get("/mf/sips") or []

    async def mf_orders(self) -> list[dict]:
        return await self._get("/mf/orders") or []

    # --- market data ----------------------------------------------------
    async def ltp(self, instruments: Sequence[str]) -> dict:
        return await self._get("/quote/ltp", params={"i": list(instruments)}) or {}

    async def quote(self, instruments: Sequence[str]) -> dict:
        return await self._get("/quote", params={"i": list(instruments)}) or {}


def normalise_instruments(symbols: Iterable[str]) -> list[str]:
    """Accept ``INFY`` or ``NSE:INFY``; Kite needs the exchange prefix."""
    cleaned: list[str] = []
    for symbol in symbols:
        symbol = symbol.strip().upper()
        if not symbol:
            continue
        cleaned.append(symbol if ":" in symbol else f"NSE:{symbol}")
    return cleaned
