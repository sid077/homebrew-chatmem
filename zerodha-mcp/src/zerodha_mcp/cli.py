"""Command line entry point: `zerodha-mcp [serve|login|status|logout]`."""

from __future__ import annotations

import argparse
import sys
import webbrowser

from . import __version__, auth
from .config import ConfigError, clear_token, config_file, load_credentials, load_token, token_file
from .kite import KiteError, login_url


def _eprint(*args: object) -> None:
    print(*args, file=sys.stderr)


def cmd_login(args: argparse.Namespace) -> int:
    credentials = load_credentials()
    credentials.require_secret()
    url = login_url(credentials.api_key)

    if args.request_token:
        request_token = auth.parse_request_token(args.request_token)
    elif args.manual:
        _eprint("1. Open this URL and log in to Zerodha:\n")
        _eprint(f"   {url}\n")
        _eprint("2. After login your browser lands on the app's redirect URL.")
        _eprint("   Copy that whole URL (or just the request_token from it) and paste it below.\n")
        pasted = input("Redirect URL or request_token: ")
        request_token = auth.parse_request_token(pasted)
    else:
        port = args.port
        _eprint(
            f"Waiting for the Kite redirect on {auth.callback_url(port)}\n"
            f"(your Kite app's redirect URL must be set to exactly {auth.callback_url(port)} -- "
            "otherwise re-run with --manual)\n"
        )
        _eprint("Log in here if a browser does not open:\n")
        _eprint(f"   {url}\n")
        if not args.no_browser:
            try:
                webbrowser.open(url)
            except Exception:  # pragma: no cover - headless environments
                pass
        request_token = auth.wait_for_request_token(port=port, timeout=args.timeout)

    record, path = auth.perform_login(credentials, request_token)
    expires = record.expires_at()
    print(f"Logged in as {record.user_name or record.user_id or 'unknown user'} ({record.user_id or '-'})")
    print(f"Access token saved to {path}")
    if expires:
        print(f"It stops working around {expires.strftime('%Y-%m-%d %H:%M')} IST; re-run `zerodha-mcp login` after that.")
    return 0


def cmd_status(args: argparse.Namespace) -> int:
    try:
        credentials = load_credentials()
        print(f"API key:      {credentials.api_key[:4]}…{credentials.api_key[-2:]} (configured)")
        print(f"API secret:   {'configured' if credentials.api_secret else 'MISSING'}")
    except ConfigError as exc:
        print(f"Credentials:  {exc}")
        return 1

    print(f"Config file:  {config_file()}")
    print(f"Token file:   {token_file()}")

    record = load_token()
    if record is None:
        print("Session:      not logged in -- run `zerodha-mcp login`")
        return 1

    expires = record.expires_at()
    state = "expired" if record.looks_expired() else "active"
    print(f"Session:      {state} (user {record.user_id or '-'}, {record.user_name or '-'})")
    if record.login_time:
        print(f"Logged in at: {record.login_time.isoformat()}")
    if expires:
        print(f"Expires ~:    {expires.strftime('%Y-%m-%d %H:%M')} IST (approximate)")
    return 0 if state == "active" else 1


def cmd_logout(args: argparse.Namespace) -> int:
    if clear_token():
        print(f"Removed {token_file()}")
    else:
        print("No stored token to remove.")
    return 0


def cmd_serve(args: argparse.Namespace) -> int:
    import logging

    from .server import build_server

    # httpx logs every request line; on stdio that just clutters the client log.
    logging.getLogger("httpx").setLevel(logging.WARNING)

    server = build_server()
    if args.transport == "stdio":
        server.run(transport="stdio")
        return 0

    from .http_app import HttpConfigError, serve_http

    try:
        serve_http(server, host=args.host, port=args.port, path=args.path)
    except HttpConfigError as exc:
        _eprint(f"error: {exc}")
        return 2
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="zerodha-mcp",
        description="Read-only MCP server for Zerodha Kite (stocks) and Coin (mutual funds).",
    )
    parser.add_argument("--version", action="version", version=f"zerodha-mcp {__version__}")
    subparsers = parser.add_subparsers(dest="command")

    serve = subparsers.add_parser("serve", help="Run the MCP server (default).")
    serve.add_argument(
        "--transport",
        choices=["stdio", "http"],
        default="stdio",
        help="stdio for local clients (default); http to expose it as a remote connector.",
    )
    serve.add_argument("--host", default="127.0.0.1", help="Bind address for --transport http.")
    serve.add_argument("--port", type=int, default=8000, help="Port for --transport http.")
    serve.add_argument("--path", default="/mcp", help="HTTP path for --transport http.")
    serve.set_defaults(func=cmd_serve)

    login = subparsers.add_parser("login", help="Sign in to Zerodha and store a fresh access token.")
    login.add_argument("--manual", action="store_true", help="Paste the redirect URL instead of catching it locally.")
    login.add_argument("--request-token", help="Use a request_token (or redirect URL) you already have.")
    login.add_argument("--port", type=int, default=auth.DEFAULT_CALLBACK_PORT, help="Local port for the redirect.")
    login.add_argument("--timeout", type=float, default=300.0, help="Seconds to wait for the redirect.")
    login.add_argument("--no-browser", action="store_true", help="Do not try to open a browser.")
    login.set_defaults(func=cmd_login)

    status = subparsers.add_parser("status", help="Show credential and session state.")
    status.set_defaults(func=cmd_status)

    logout = subparsers.add_parser("logout", help="Delete the stored access token.")
    logout.set_defaults(func=cmd_logout)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or argv[0].startswith("-") and argv[0] not in {"-h", "--help", "--version"}:
        # Bare `zerodha-mcp` (how MCP clients launch it) means "serve".
        argv = ["serve", *argv]
    args = parser.parse_args(argv)
    if not getattr(args, "func", None):
        args = parser.parse_args(["serve"])

    try:
        return int(args.func(args) or 0)
    except (ConfigError, KiteError) as exc:
        _eprint(f"error: {exc}")
        return 1
    except KeyboardInterrupt:  # pragma: no cover
        return 130


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
