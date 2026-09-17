"""Turn raw Kite payloads into rows and totals that read well in a chat."""

from __future__ import annotations

from typing import Any, Iterable


def _round(value: float | None, digits: int = 2) -> float | None:
    if value is None:
        return None
    return round(float(value), digits)


def _pct(part: float, whole: float) -> float | None:
    """Percentage of ``whole``; ``None`` when the base is zero."""
    if not whole:
        return None
    return round(part / whole * 100, 2)


def _num(value: Any) -> float:
    try:
        return float(value or 0)
    except (TypeError, ValueError):
        return 0.0


def equity_quantity(holding: dict) -> float:
    """Total shares the user owns for a holding.

    ``quantity`` excludes shares bought yesterday that are still in T1 settlement
    and shares pledged as collateral, so all three are added up -- this matches
    what Kite's own holdings screen shows.
    """
    return _num(holding.get("quantity")) + _num(holding.get("t1_quantity")) + _num(holding.get("collateral_quantity"))


def equity_row(holding: dict) -> dict:
    quantity = equity_quantity(holding)
    average_price = _num(holding.get("average_price"))
    last_price = _num(holding.get("last_price"))
    invested = quantity * average_price
    current = quantity * last_price
    day_change = _num(holding.get("day_change"))
    return {
        "symbol": holding.get("tradingsymbol"),
        "exchange": holding.get("exchange"),
        "isin": holding.get("isin"),
        "product": holding.get("product"),
        "quantity": _round(quantity, 4),
        "t1_quantity": _round(_num(holding.get("t1_quantity")), 4),
        "collateral_quantity": _round(_num(holding.get("collateral_quantity")), 4),
        "average_price": _round(average_price),
        "last_price": _round(last_price),
        "invested_value": _round(invested),
        "current_value": _round(current),
        "pnl": _round(current - invested),
        "pnl_pct": _pct(current - invested, invested),
        "day_change": _round(day_change),
        "day_change_pct": _round(_num(holding.get("day_change_percentage"))),
        "day_pnl": _round(day_change * quantity),
    }


def mf_row(holding: dict) -> dict:
    units = _num(holding.get("quantity"))
    average_price = _num(holding.get("average_price"))
    last_price = _num(holding.get("last_price"))
    invested = units * average_price
    current = units * last_price
    return {
        "fund": holding.get("fund"),
        "symbol": holding.get("tradingsymbol"),
        "folio": holding.get("folio"),
        "units": _round(units, 4),
        "average_nav": _round(average_price, 4),
        "last_nav": _round(last_price, 4),
        "last_nav_date": holding.get("last_price_date"),
        "invested_value": _round(invested),
        "current_value": _round(current),
        "pnl": _round(current - invested),
        "pnl_pct": _pct(current - invested, invested),
    }


def _totals(rows: Iterable[dict]) -> dict:
    rows = list(rows)
    invested = sum(_num(row.get("invested_value")) for row in rows)
    current = sum(_num(row.get("current_value")) for row in rows)
    day_pnl = sum(_num(row.get("day_pnl")) for row in rows)
    totals = {
        "count": len(rows),
        "invested_value": _round(invested),
        "current_value": _round(current),
        "pnl": _round(current - invested),
        "pnl_pct": _pct(current - invested, invested),
    }
    if any("day_pnl" in row for row in rows):
        totals["day_pnl"] = _round(day_pnl)
    return totals


def _with_allocation(rows: list[dict], total_current: float) -> list[dict]:
    for row in rows:
        row["allocation_pct"] = _pct(_num(row.get("current_value")), total_current)
    return rows


def build_equity_view(holdings: list[dict], *, include_zero_quantity: bool = False) -> dict:
    rows = [equity_row(holding) for holding in holdings]
    if not include_zero_quantity:
        rows = [row for row in rows if _num(row.get("quantity")) > 0]
    rows.sort(key=lambda row: _num(row.get("current_value")), reverse=True)
    totals = _totals(rows)
    _with_allocation(rows, _num(totals.get("current_value")))
    return {"currency": "INR", "totals": totals, "holdings": rows}


def build_mf_view(holdings: list[dict]) -> dict:
    rows = [mf_row(holding) for holding in holdings]
    rows = [row for row in rows if _num(row.get("units")) > 0]
    rows.sort(key=lambda row: _num(row.get("current_value")), reverse=True)
    totals = _totals(rows)
    _with_allocation(rows, _num(totals.get("current_value")))
    return {"currency": "INR", "totals": totals, "holdings": rows}


def build_positions_view(positions: dict) -> dict:
    def row(position: dict) -> dict:
        return {
            "symbol": position.get("tradingsymbol"),
            "exchange": position.get("exchange"),
            "product": position.get("product"),
            "quantity": _round(_num(position.get("quantity")), 4),
            "average_price": _round(_num(position.get("average_price"))),
            "last_price": _round(_num(position.get("last_price"))),
            "pnl": _round(_num(position.get("pnl"))),
            "unrealised": _round(_num(position.get("unrealised"))),
            "realised": _round(_num(position.get("realised"))),
        }

    net = [row(position) for position in positions.get("net", [])]
    day = [row(position) for position in positions.get("day", [])]
    open_net = [position for position in net if _num(position.get("quantity")) != 0]
    return {
        "currency": "INR",
        "totals": {
            "open_positions": len(open_net),
            "net_pnl": _round(sum(_num(position.get("pnl")) for position in net)),
        },
        "net": net,
        "day": day,
    }


def build_funds_view(margins: dict) -> dict:
    def segment(data: dict | None) -> dict | None:
        if not data:
            return None
        available = data.get("available") or {}
        utilised = data.get("utilised") or {}
        return {
            "enabled": data.get("enabled"),
            "net": _round(_num(data.get("net"))),
            "available_cash": _round(_num(available.get("cash"))),
            "opening_balance": _round(_num(available.get("opening_balance"))),
            "payin": _round(_num(available.get("intraday_payin"))),
            "utilised_debits": _round(_num(utilised.get("debits"))),
        }

    return {
        "currency": "INR",
        "equity": segment(margins.get("equity")),
        "commodity": segment(margins.get("commodity")),
    }


def build_sips_view(sips: list[dict], *, active_only: bool = True) -> dict:
    rows = []
    for sip in sips:
        status = (sip.get("status") or "").upper()
        if active_only and status != "ACTIVE":
            continue
        rows.append(
            {
                "sip_id": sip.get("sip_id"),
                "fund": sip.get("fund"),
                "symbol": sip.get("tradingsymbol"),
                "status": sip.get("status"),
                "frequency": sip.get("frequency"),
                "instalment_amount": _round(_num(sip.get("instalment_amount"))),
                "instalment_day": sip.get("instalment_day"),
                "instalments": sip.get("instalments"),
                "completed_instalments": sip.get("completed_instalments"),
                "pending_instalments": sip.get("pending_instalments"),
                "next_instalment": sip.get("next_instalment"),
                "last_instalment": sip.get("last_instalment"),
                "created": sip.get("created"),
                "step_up": sip.get("step_up"),
                "tag": sip.get("tag"),
            }
        )
    rows.sort(key=lambda row: _num(row.get("instalment_amount")), reverse=True)
    monthly = sum(
        _num(row.get("instalment_amount"))
        for row in rows
        if (row.get("frequency") or "").lower() == "monthly"
    )
    return {
        "currency": "INR",
        "totals": {"count": len(rows), "monthly_commitment": _round(monthly)},
        "sips": rows,
    }


def build_mf_orders_view(orders: list[dict], *, limit: int = 50, status: str | None = None) -> dict:
    rows = []
    for order in orders:
        if status and (order.get("status") or "").upper() != status.upper():
            continue
        rows.append(
            {
                "order_id": order.get("order_id"),
                "fund": order.get("fund"),
                "symbol": order.get("tradingsymbol"),
                "transaction_type": order.get("transaction_type"),
                "status": order.get("status"),
                "status_message": order.get("status_message"),
                "amount": _round(_num(order.get("amount"))),
                "units": _round(_num(order.get("quantity")), 4),
                "average_price": _round(_num(order.get("average_price")), 4),
                "folio": order.get("folio"),
                "order_timestamp": str(order.get("order_timestamp") or ""),
                "exchange_timestamp": str(order.get("exchange_timestamp") or ""),
                "tag": order.get("tag"),
            }
        )
    rows.sort(key=lambda row: row.get("order_timestamp") or "", reverse=True)
    truncated = len(rows) > limit
    return {
        "currency": "INR",
        "count": min(len(rows), limit),
        "truncated": truncated,
        "orders": rows[:limit],
    }


def build_overview(equity: dict, mutual_funds: dict, funds: dict | None = None) -> dict:
    """Combine equity and mutual fund totals into one net-worth view."""
    equity_totals = equity.get("totals", {})
    mf_totals = mutual_funds.get("totals", {})
    invested = _num(equity_totals.get("invested_value")) + _num(mf_totals.get("invested_value"))
    current = _num(equity_totals.get("current_value")) + _num(mf_totals.get("current_value"))
    overview = {
        "currency": "INR",
        "invested_value": _round(invested),
        "current_value": _round(current),
        "pnl": _round(current - invested),
        "pnl_pct": _pct(current - invested, invested),
        "day_pnl": _round(_num(equity_totals.get("day_pnl"))),
        "split": {
            "equity": {
                "current_value": equity_totals.get("current_value"),
                "invested_value": equity_totals.get("invested_value"),
                "pnl": equity_totals.get("pnl"),
                "pnl_pct": equity_totals.get("pnl_pct"),
                "share_pct": _pct(_num(equity_totals.get("current_value")), current),
                "count": equity_totals.get("count"),
            },
            "mutual_funds": {
                "current_value": mf_totals.get("current_value"),
                "invested_value": mf_totals.get("invested_value"),
                "pnl": mf_totals.get("pnl"),
                "pnl_pct": mf_totals.get("pnl_pct"),
                "share_pct": _pct(_num(mf_totals.get("current_value")), current),
                "count": mf_totals.get("count"),
            },
        },
        "top_equity_holdings": equity.get("holdings", [])[:5],
        "top_mutual_funds": mutual_funds.get("holdings", [])[:5],
    }
    if funds:
        overview["available_cash"] = (funds.get("equity") or {}).get("available_cash")
    return overview
