"""Zero to first trade: add a demo account, wait for it, read it, buy 0.01 lot, close it, stream, clean up.

    pip install zetaapi
    ZETA_API_KEY=zk_... MT_LOGIN=12345678 MT_PASSWORD=... MT_SERVER=MetaQuotes-Demo python quickstart.py

Optional: MT_PLATFORM=mt4 for an MT4 account, SYMBOL=BTCUSD at weekends (forex is closed), KEEP=1 to keep the account.
(Windows PowerShell: $env:ZETA_API_KEY = "zk_..." and so on, then python quickstart.py.)
"""

import os
import threading
import time

from zeta import Zeta, ZetaError


def env(name: str, default: "str | None" = None) -> str:
    value = os.environ.get(name, default)
    if value is None:
        raise SystemExit(f"Set {name} (see the top of this file)")
    return value


symbol = env("SYMBOL", "EURUSD")
zeta = Zeta(api_key=env("ZETA_API_KEY"))
t0 = time.monotonic()


def elapsed() -> str:
    return f"{time.monotonic() - t0:.1f}s"


login = int(env("MT_LOGIN", os.environ.get("MT5_LOGIN")))
password = env("MT_PASSWORD", os.environ.get("MT5_PASSWORD"))
server = env("MT_SERVER", os.environ.get("MT5_SERVER", "MetaQuotes-Demo"))

# 1. Add the account, or reuse it (with the password and server given now) if this login was added before.
try:
    account_id = zeta.accounts.create(login, password, server, platform=os.environ.get("MT_PLATFORM"))["id"]
except ZetaError as e:
    if e.code != "account_exists":
        raise
    account_id = (e.details or {})["accountId"]
    print("this login is already added, reusing", account_id)
    # A login that failed before gets the password and server given now (this restarts its terminal).
    if zeta.accounts.get(account_id)["status"] in ("auth_failed", "stopped"):
        zeta.accounts.update_credentials(account_id, password, server=server)

# 2. Wait until connected (raises ZetaError auth_failed, account_stopped or timeout).
try:
    zeta.accounts.wait_until_connected(account_id, on_status=lambda a: print(elapsed(), "status:", a["status"], a["statusReason"] or ""))
except ZetaError as e:
    reason = ((e.details or {}).get("account") or {}).get("statusReason") or ""
    print(f"\n{e} {reason}")
    if e.code == "auth_failed":
        print("Check MT_LOGIN, MT_PASSWORD and MT_SERVER (exactly as the broker wrote it), then run again.")
    if e.code == "account_stopped":
        print("See https://zetaapi.cloud/docs/accounts for what this status means.")
    raise SystemExit(1)
print(elapsed(), "connected")
acc = zeta.account(account_id)

# 3. Read the account and a price.
info = acc.info()["data"]
print("balance", info["balance"], info["currency"], "equity", info["equity"], "demo", info["isDemo"])
print("quote", acc.quotes([symbol]))

# 4. Buy 0.01 lot. The SDK sends an Idempotency-Key, so its retries never trade twice.
order = acc.place_order(symbol, "buy", 0.01)
print(elapsed(), "order", order["status"], "position", order["position"], "at", order["fillPrice"])
if order["status"] in ("sent", "unknown"):
    order = acc.wait_for_order(order["id"])

# 5. Close it.
if order["position"]:
    close = acc.close_position(order["position"])
    print(elapsed(), "closed", close["status"], "at", close["fillPrice"])

# Live events (ticks, balance, positions, status) for 10 seconds.
stream = acc.stream([symbol], on_tick=lambda t: print("tick", t["symbol"], t["bid"], t["ask"]))
threading.Timer(10, stream.close).start()
stream.run()

if not os.environ.get("KEEP"):
    zeta.accounts.delete(account_id)  # frees the cloud terminal; positions would stay open at the broker
    print("account removed")
