# zerodha-mcp

A read-only MCP server that lets Claude (or any MCP client) see your Zerodha
portfolio: stocks held in the demat account via **Kite**, and mutual funds
bought through **Coin**.

Both come from the same place — Coin's mutual fund data is served by the Kite
Connect API under its `/mf/*` routes — so one server and one login covers both.

**It can only read.** There is no tool here that places, modifies or cancels an
order, and the HTTP client only ever issues GET requests.

## Tools

| Tool | What it returns |
| --- | --- |
| `get_portfolio_summary` | Net worth, invested vs current value, overall and day P&L, equity/MF split, largest holdings. Best first call. |
| `get_equity_holdings` | Stocks and ETFs: quantity, average price, LTP, invested/current value, P&L, day change, portfolio weight. |
| `get_mutual_fund_holdings` | Coin holdings: units, average and latest NAV, folio, invested/current value, P&L, weight. |
| `get_mutual_fund_sips` | Active (or all) SIPs with instalment amount, frequency, next date, progress, total monthly commitment. |
| `get_mutual_fund_orders` | MF purchase/redemption history, newest first, filterable by status. |
| `get_positions` | Open intraday/F&O positions with realised and unrealised P&L. |
| `get_funds` | Available cash and margin for the equity and commodity segments. |
| `get_quotes` | Snapshot price for any instrument (`NSE:INFY`, or a bare symbol for NSE). |
| `get_profile` | Account profile: user id, name, email, enabled exchanges and products. |
| `get_auth_status` | Whether a session exists and roughly when it expires. |

Equity quantities include shares still in T1 settlement and shares pledged as
collateral, matching what Kite's own holdings screen shows. All amounts are INR.

## Setup

### 1. Get Kite Connect API credentials

Create an app at [developers.kite.trade](https://developers.kite.trade) and note
the **API key** and **API secret**. Kite Connect is a paid subscription billed
per app per month — check the developer console for current pricing. There is no
free read-only tier, and there is no official Coin-specific API: the `/mf`
endpoints of Kite Connect are it.

Set the app's **redirect URL** to `http://127.0.0.1:8765/` if you want the login
command to catch the redirect automatically. Any other redirect URL works too —
use `zerodha-mcp login --manual` and paste the URL you land on.

### 2. Install

```bash
# from a clone of this repo
uv tool install ./zerodha-mcp
# or
pipx install ./zerodha-mcp
```

### 3. Provide credentials

Either through the environment:

```bash
export KITE_API_KEY=your_api_key
export KITE_API_SECRET=your_api_secret
```

or in `~/.config/zerodha-mcp/config.json`:

```json
{ "api_key": "your_api_key", "api_secret": "your_api_secret" }
```

### 4. Log in

```bash
zerodha-mcp login
```

This opens the Kite login page, catches the redirect on `127.0.0.1:8765`,
exchanges the `request_token` for an access token, and stores it in
`~/.config/zerodha-mcp/token.json` with `0600` permissions.

**Kite invalidates access tokens every morning** (around 07:30 IST). That is a
broker rule, not a limitation of this server — you have to run `zerodha-mcp
login` again each day you want to use it. `zerodha-mcp status` shows the current
state.

## Connect it to a client

### Claude Code

```bash
claude mcp add zerodha \
  --env KITE_API_KEY=your_api_key \
  --env KITE_API_SECRET=your_api_secret \
  -- zerodha-mcp
```

### Claude Desktop / any stdio client

In `claude_desktop_config.json`:

```json
{
  "mcpServers": {
    "zerodha": {
      "command": "zerodha-mcp",
      "env": {
        "KITE_API_KEY": "your_api_key",
        "KITE_API_SECRET": "your_api_secret"
      }
    }
  }
}
```

Then ask things like *"how is my portfolio doing?"*, *"which mutual funds am I
down on?"*, or *"what am I committing to SIPs every month?"*.

### As a remote connector (HTTP)

Claude.ai custom connectors talk to a remote MCP server over HTTP, so the server
has to run somewhere reachable and hold your Zerodha session. Only do this on a
machine you control:

```bash
export ZERODHA_MCP_BEARER_TOKEN=$(openssl rand -hex 32)
zerodha-mcp serve --transport http --host 127.0.0.1 --port 8000
# endpoint: http://127.0.0.1:8000/mcp
```

The server refuses to bind a non-loopback address unless
`ZERODHA_MCP_BEARER_TOKEN` is set; with it set, every request must carry
`Authorization: Bearer <token>`. Put it behind TLS (a reverse proxy or a tunnel)
before exposing it beyond your own machine — the traffic is your portfolio.

## Commands

```
zerodha-mcp                 # run the MCP server on stdio (what clients invoke)
zerodha-mcp login           # sign in and store today's access token
zerodha-mcp login --manual  # paste the redirect URL instead of catching it
zerodha-mcp status          # credential and session state
zerodha-mcp logout          # delete the stored token
```

## Environment variables

| Variable | Purpose |
| --- | --- |
| `KITE_API_KEY` | Kite Connect API key (required). |
| `KITE_API_SECRET` | Kite Connect API secret (required for `login`). |
| `ZERODHA_MCP_HOME` | Override the config/token directory. |
| `ZERODHA_MCP_BEARER_TOKEN` | Required to serve HTTP on a non-loopback address. |
| `KITE_API_ROOT` | Override the API endpoint (tests, proxies). |

## Development

```bash
uv venv && uv pip install -e '.[dev]'
pytest
```

The tests cover the portfolio maths, the API client (against a mocked
transport), the login handshake, token storage permissions, the CLI and the tool
surface — no network and no real credentials needed.

## Notes and limits

- Prices are Kite snapshot values, not a live ticker stream.
- Mutual fund NAVs update once a day, so MF P&L moves once a day too.
- `get_mutual_fund_holdings` shows funds held under the Zerodha/Coin account. Funds
  you hold elsewhere are not visible to this API.
- If a `/mf` call returns a permission error, check that mutual funds are enabled
  for your Kite Connect app in the developer console.
- Your API secret is used only to sign the login checksum, and is never sent to
  the MCP client or written to the token file.
