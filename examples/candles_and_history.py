"""Read an account: balance, open positions, the last 100 H1 bars and last week's deals.

ZETA_API_KEY=zk_... ACCOUNT_ID=... python examples/candles_and_history.py
"""

import os
from datetime import datetime, timedelta, timezone

from zeta import Zeta, ZetaError

zeta = Zeta(api_key=os.environ["ZETA_API_KEY"])
acc = zeta.account(os.environ["ACCOUNT_ID"])

try:
    info = acc.info()
    print(f"balance {info['data']['balance']} {info['data']['currency']}, equity {info['data']['equity']}"
          + (" (stale)" if info["stale"] else ""))

    for p in acc.positions()["data"]:
        print(p["ticket"], p["side"], p["volume"], p["symbol"], "profit", p["profit"])

    bars = acc.candles("EURUSD", "H1", limit=100)
    last = bars["data"][-1] if bars["data"] else None
    print(f"{len(bars['data'])} bars of {bars['brokerSymbol']}; last close {last and last['close']} at {last and last['time']}")

    week = acc.history.deals(from_=datetime.now(timezone.utc) - timedelta(days=7))
    print(f"{len(week['data'])} deals, profit {sum(d['profit'] for d in week['data']):.2f}")
except ZetaError as err:
    if err.code == "account_not_connected":
        print("Not connected yet:", (err.details or {}).get("status", "wait and retry"))  # "waking" = waking from sleep
    else:
        raise
