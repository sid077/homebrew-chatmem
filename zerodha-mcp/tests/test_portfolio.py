import fixtures
from zerodha_mcp import portfolio


def test_equity_row_includes_t1_and_collateral_quantity():
    row = portfolio.equity_row(fixtures.HOLDINGS[0])
    assert row["quantity"] == 12  # 10 demat + 2 in T1 settlement
    assert row["invested_value"] == 12000.0
    assert row["current_value"] == 13200.0
    assert row["pnl"] == 1200.0
    assert row["pnl_pct"] == 10.0
    assert row["day_pnl"] == 240.0


def test_equity_view_drops_zero_quantity_and_sorts_by_value():
    view = portfolio.build_equity_view(fixtures.HOLDINGS)
    symbols = [row["symbol"] for row in view["holdings"]]
    assert symbols == ["TCS", "INFY"]  # sorted by current value
    assert view["totals"]["count"] == 2
    assert view["totals"]["invested_value"] == 32000.0
    assert view["totals"]["current_value"] == 32200.0
    assert view["totals"]["pnl"] == 200.0
    assert view["totals"]["day_pnl"] == 140.0
    assert sum(row["allocation_pct"] for row in view["holdings"]) == 100.0


def test_equity_view_can_keep_zero_quantity_rows():
    view = portfolio.build_equity_view(fixtures.HOLDINGS, include_zero_quantity=True)
    assert view["totals"]["count"] == 3


def test_mf_view_uses_units_and_nav():
    view = portfolio.build_mf_view(fixtures.MF_HOLDINGS)
    top = view["holdings"][0]
    assert top["fund"].startswith("Parag Parikh")
    assert top["units"] == 200.0
    assert top["invested_value"] == 10000.0
    assert top["current_value"] == 12500.0
    assert top["pnl_pct"] == 25.0
    assert view["totals"]["invested_value"] == 20000.0
    assert view["totals"]["current_value"] == 22000.0
    assert "day_pnl" not in view["totals"]


def test_overview_combines_equity_and_mutual_funds():
    equity = portfolio.build_equity_view(fixtures.HOLDINGS)
    mutual_funds = portfolio.build_mf_view(fixtures.MF_HOLDINGS)
    funds = portfolio.build_funds_view(fixtures.MARGINS)
    overview = portfolio.build_overview(equity, mutual_funds, funds)

    assert overview["invested_value"] == 52000.0
    assert overview["current_value"] == 54200.0
    assert overview["pnl"] == 2200.0
    assert overview["day_pnl"] == 140.0
    assert overview["available_cash"] == 25000.0
    shares = [overview["split"][key]["share_pct"] for key in ("equity", "mutual_funds")]
    assert round(sum(shares), 2) == 100.0
    assert len(overview["top_equity_holdings"]) == 2


def test_overview_on_an_empty_account_does_not_divide_by_zero():
    overview = portfolio.build_overview(
        portfolio.build_equity_view([]), portfolio.build_mf_view([])
    )
    assert overview["current_value"] == 0.0
    assert overview["pnl_pct"] is None
    assert overview["split"]["equity"]["share_pct"] is None


def test_sips_filter_and_monthly_commitment():
    active = portfolio.build_sips_view(fixtures.MF_SIPS)
    assert active["totals"] == {"count": 1, "monthly_commitment": 10000.0}

    everything = portfolio.build_sips_view(fixtures.MF_SIPS, active_only=False)
    assert everything["totals"]["count"] == 2
    assert everything["totals"]["monthly_commitment"] == 15000.0


def test_mf_orders_sorted_newest_first_and_filterable():
    view = portfolio.build_mf_orders_view(fixtures.MF_ORDERS)
    assert [order["order_id"] for order in view["orders"]] == ["b2", "a1"]
    assert view["truncated"] is False

    completed = portfolio.build_mf_orders_view(fixtures.MF_ORDERS, status="complete")
    assert [order["order_id"] for order in completed["orders"]] == ["a1"]

    limited = portfolio.build_mf_orders_view(fixtures.MF_ORDERS, limit=1)
    assert limited["truncated"] is True
    assert limited["count"] == 1


def test_positions_view_counts_only_open_legs():
    view = portfolio.build_positions_view(fixtures.POSITIONS)
    assert view["totals"]["open_positions"] == 1
    assert view["totals"]["net_pnl"] == 1700.0


def test_funds_view_extracts_available_cash():
    view = portfolio.build_funds_view(fixtures.MARGINS)
    assert view["equity"]["available_cash"] == 25000.0
    assert view["commodity"]["enabled"] is False
