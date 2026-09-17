"""Optional HTTP transport, for using this server as a remote connector.

Stdio is the normal way to run this server. HTTP is here for the case where the
server runs on a machine of the user's own (a home server, a small VM) and is
reached over the network -- so it refuses to serve a non-loopback address
without a bearer token.
"""

from __future__ import annotations

import hmac
import os


class HttpConfigError(RuntimeError):
    pass


def bearer_token() -> str | None:
    token = os.environ.get("ZERODHA_MCP_BEARER_TOKEN", "").strip()
    return token or None


def _is_loopback(host: str) -> bool:
    return host in {"127.0.0.1", "::1", "localhost"}


def build_app(server, *, host: str, path: str = "/mcp"):
    """Wrap the MCP streamable-HTTP app with bearer auth when one is configured."""
    from starlette.responses import JSONResponse

    token = bearer_token()
    if token is None and not _is_loopback(host):
        raise HttpConfigError(
            f"Refusing to serve {host} without authentication. Set ZERODHA_MCP_BEARER_TOKEN "
            "to a long random string, or bind to 127.0.0.1 and use a tunnel that adds auth."
        )

    app = server.streamable_http_app(streamable_http_path=path, host=host)
    if token is None:
        return app

    from starlette.middleware.base import BaseHTTPMiddleware

    async def require_bearer(request, call_next):
        header = request.headers.get("authorization", "")
        scheme, _, presented = header.partition(" ")
        if scheme.lower() != "bearer" or not hmac.compare_digest(presented.strip(), token):
            return JSONResponse(
                {"error": "unauthorized"},
                status_code=401,
                headers={"WWW-Authenticate": "Bearer"},
            )
        return await call_next(request)

    app.add_middleware(BaseHTTPMiddleware, dispatch=require_bearer)
    return app


def serve_http(server, *, host: str, port: int, path: str = "/mcp") -> None:
    import uvicorn

    app = build_app(server, host=host, path=path)
    uvicorn.run(app, host=host, port=port, log_level="info")
