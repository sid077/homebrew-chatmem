"""Sample payloads shaped like real Kite Connect responses."""

HOLDINGS = [
    {
        "tradingsymbol": "INFY",
        "exchange": "NSE",
        "isin": "INE009A01021",
        "product": "CNC",
        "quantity": 10,
        "t1_quantity": 2,
        "collateral_quantity": 0,
        "average_price": 1000.0,
        "last_price": 1100.0,
        "close_price": 1080.0,
        "pnl": 1200.0,
        "day_change": 20.0,
        "day_change_percentage": 1.85,
    },
    {
        "tradingsymbol": "TCS",
        "exchange": "NSE",
        "isin": "INE467B01029",
        "product": "CNC",
        "quantity": 5,
        "t1_quantity": 0,
        "collateral_quantity": 0,
        "average_price": 4000.0,
        "last_price": 3800.0,
        "close_price": 3820.0,
        "pnl": -1000.0,
        "day_change": -20.0,
        "day_change_percentage": -0.52,
    },
    {
        "tradingsymbol": "SOLDOUT",
        "exchange": "NSE",
        "isin": "INE000A01000",
        "product": "CNC",
        "quantity": 0,
        "t1_quantity": 0,
        "collateral_quantity": 0,
        "average_price": 0.0,
        "last_price": 50.0,
        "day_change": 0.0,
        "day_change_percentage": 0.0,
    },
]

MF_HOLDINGS = [
    {
        "folio": "12345/67",
        "fund": "Parag Parikh Flexi Cap Fund - Direct Growth",
        "tradingsymbol": "INF879O01027",
        "average_price": 50.0,
        "last_price": 62.5,
        "last_price_date": "2026-09-16",
        "pnl": 2500.0,
        "quantity": 200.0,
    },
    {
        "folio": "98765/43",
        "fund": "UTI Nifty Index Fund - Direct Growth",
        "tradingsymbol": "INF789F01XA0",
        "average_price": 100.0,
        "last_price": 95.0,
        "last_price_date": "2026-09-16",
        "pnl": -500.0,
        "quantity": 100.0,
    },
]

MF_SIPS = [
    {
        "sip_id": "1234",
        "tradingsymbol": "INF879O01027",
        "fund": "Parag Parikh Flexi Cap Fund - Direct Growth",
        "status": "ACTIVE",
        "frequency": "monthly",
        "instalment_amount": 10000,
        "instalment_day": 5,
        "instalments": -1,
        "completed_instalments": 12,
        "pending_instalments": -1,
        "next_instalment": "2026-10-05",
        "created": "2025-09-05 10:00:00",
    },
    {
        "sip_id": "5678",
        "tradingsymbol": "INF789F01XA0",
        "fund": "UTI Nifty Index Fund - Direct Growth",
        "status": "CANCELLED",
        "frequency": "monthly",
        "instalment_amount": 5000,
        "instalment_day": 10,
        "completed_instalments": 4,
        "next_instalment": None,
    },
]

MF_ORDERS = [
    {
        "order_id": "a1",
        "fund": "UTI Nifty Index Fund - Direct Growth",
        "tradingsymbol": "INF789F01XA0",
        "transaction_type": "BUY",
        "status": "COMPLETE",
        "amount": 5000,
        "quantity": 52.63,
        "average_price": 95.0,
        "order_timestamp": "2026-09-10 09:30:00",
    },
    {
        "order_id": "b2",
        "fund": "Parag Parikh Flexi Cap Fund - Direct Growth",
        "tradingsymbol": "INF879O01027",
        "transaction_type": "BUY",
        "status": "REJECTED",
        "status_message": "insufficient funds",
        "amount": 10000,
        "quantity": 0,
        "order_timestamp": "2026-09-12 09:30:00",
    },
]

MARGINS = {
    "equity": {
        "enabled": True,
        "net": 25000.0,
        "available": {"cash": 25000.0, "opening_balance": 30000.0, "intraday_payin": 0},
        "utilised": {"debits": 5000.0},
    },
    "commodity": {
        "enabled": False,
        "net": 0.0,
        "available": {"cash": 0.0, "opening_balance": 0.0, "intraday_payin": 0},
        "utilised": {"debits": 0.0},
    },
}

POSITIONS = {
    "net": [
        {
            "tradingsymbol": "NIFTY26SEP25000CE",
            "exchange": "NFO",
            "product": "NRML",
            "quantity": 75,
            "average_price": 100.0,
            "last_price": 120.0,
            "pnl": 1500.0,
            "unrealised": 1500.0,
            "realised": 0.0,
        },
        {
            "tradingsymbol": "CLOSEDOUT",
            "exchange": "NFO",
            "product": "MIS",
            "quantity": 0,
            "average_price": 10.0,
            "last_price": 12.0,
            "pnl": 200.0,
            "unrealised": 0.0,
            "realised": 200.0,
        },
    ],
    "day": [],
}
