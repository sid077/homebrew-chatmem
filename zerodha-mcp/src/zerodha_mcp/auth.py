"""The Kite Connect login handshake.

Kite's login is a browser redirect flow: the user signs in on kite.zerodha.com,
Kite bounces back to the app's redirect URL with a ``request_token``, and that
token is exchanged (signed with the API secret) for a one-day access token.
"""

from __future__ import annotations

import hashlib
import http.server
import socket
import threading
import urllib.parse
from datetime import datetime, timezone

import httpx

from .config import Credentials, TokenRecord, save_token
from .kite import KITE_VERSION, KiteError, api_root, login_url

DEFAULT_CALLBACK_PORT = 8765


def checksum(api_key: str, request_token: str, api_secret: str) -> str:
    """SHA-256 of api_key + request_token + api_secret, as Kite requires."""
    digest = hashlib.sha256(f"{api_key}{request_token}{api_secret}".encode("utf-8"))
    return digest.hexdigest()


def parse_request_token(value: str) -> str:
    """Accept a bare request token or the full redirect URL pasted back."""
    value = value.strip()
    if not value:
        raise ValueError("No request token provided")
    if "request_token=" in value:
        query = urllib.parse.urlparse(value).query or value.split("?", 1)[-1]
        params = urllib.parse.parse_qs(query)
        tokens = params.get("request_token")
        if not tokens or not tokens[0]:
            raise ValueError("The URL does not contain a request_token parameter")
        return tokens[0]
    if "?" in value or "://" in value:
        raise ValueError("The URL does not contain a request_token parameter")
    return value


def exchange_request_token(
    credentials: Credentials,
    request_token: str,
    *,
    root: str | None = None,
    timeout: float = 15.0,
    transport: httpx.BaseTransport | None = None,
) -> TokenRecord:
    """Swap a request token for an access token."""
    api_secret = credentials.require_secret()
    payload = {
        "api_key": credentials.api_key,
        "request_token": request_token,
        "checksum": checksum(credentials.api_key, request_token, api_secret),
    }
    root = (root or api_root()).rstrip("/")
    with httpx.Client(timeout=timeout, transport=transport) as client:
        try:
            response = client.post(
                f"{root}/session/token",
                data=payload,
                headers={"X-Kite-Version": KITE_VERSION},
            )
        except httpx.HTTPError as exc:
            raise KiteError(f"Could not reach the Kite API: {exc}") from exc

    try:
        body = response.json()
    except ValueError as exc:
        raise KiteError(f"Unexpected response from /session/token: HTTP {response.status_code}") from exc

    if body.get("status") == "error" or body.get("error_type"):
        raise KiteError(
            body.get("message") or "Token exchange failed",
            error_type=body.get("error_type"),
            status_code=response.status_code,
        )

    data = body.get("data") or {}
    if not data.get("access_token"):
        raise KiteError("Token exchange succeeded but no access_token was returned")

    login_time = data.get("login_time")
    parsed_login: datetime | None = None
    if login_time:
        try:
            # Kite returns IST wall-clock time without an offset.
            parsed_login = datetime.fromisoformat(login_time)
        except ValueError:
            parsed_login = None

    return TokenRecord(
        access_token=str(data["access_token"]),
        api_key=credentials.api_key,
        login_time=parsed_login or datetime.now(timezone.utc),
        user_id=data.get("user_id"),
        user_name=data.get("user_name"),
    )


class _CallbackHandler(http.server.BaseHTTPRequestHandler):
    """One-shot handler that captures ``request_token`` from the redirect."""

    request_token: str | None = None
    error: str | None = None

    def do_GET(self) -> None:  # noqa: N802 - name fixed by BaseHTTPRequestHandler
        params = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
        token = (params.get("request_token") or [None])[0]
        if token:
            type(self).request_token = token
            body = b"<html><body><h2>Zerodha login complete.</h2><p>You can close this tab and return to the terminal.</p></body></html>"
            status = 200
        else:
            type(self).error = (params.get("status") or ["no request_token in redirect"])[0]
            body = b"<html><body><h2>Login failed.</h2><p>No request_token was returned. Check the terminal.</p></body></html>"
            status = 400
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args: object) -> None:  # keep the console quiet
        return


def wait_for_request_token(port: int = DEFAULT_CALLBACK_PORT, timeout: float = 300.0) -> str:
    """Serve 127.0.0.1:<port> until Kite redirects back with a request token."""
    _CallbackHandler.request_token = None
    _CallbackHandler.error = None
    try:
        server = http.server.HTTPServer(("127.0.0.1", port), _CallbackHandler)
    except OSError as exc:
        raise KiteError(
            f"Could not listen on 127.0.0.1:{port} ({exc}). Use --port to pick another port, "
            "or --manual to paste the redirect URL instead."
        ) from exc

    server.timeout = 1.0
    deadline = threading.Event()

    def serve() -> None:
        while not deadline.is_set():
            server.handle_request()
            if _CallbackHandler.request_token or _CallbackHandler.error:
                break

    thread = threading.Thread(target=serve, daemon=True)
    thread.start()
    thread.join(timeout)
    deadline.set()
    server.server_close()

    if _CallbackHandler.request_token:
        return _CallbackHandler.request_token
    if _CallbackHandler.error:
        raise KiteError(f"Kite redirected without a request token: {_CallbackHandler.error}")
    raise KiteError(f"Timed out after {int(timeout)}s waiting for the Kite redirect")


def callback_url(port: int = DEFAULT_CALLBACK_PORT) -> str:
    return f"http://127.0.0.1:{port}/"


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def perform_login(
    credentials: Credentials,
    request_token: str,
    *,
    root: str | None = None,
) -> tuple[TokenRecord, str]:
    """Exchange a request token and persist the result."""
    record = exchange_request_token(credentials, request_token, root=root)
    path = save_token(record)
    return record, str(path)


__all__ = [
    "callback_url",
    "checksum",
    "exchange_request_token",
    "free_port",
    "login_url",
    "parse_request_token",
    "perform_login",
    "wait_for_request_token",
]
