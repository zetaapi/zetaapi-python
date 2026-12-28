<p><a href="https://zetaapi.cloud/"><img src="https://zetaapi.cloud/brand/zeta-logo-light-512.png" width="48" height="48" alt="Zeta API logo"></a></p>

# zetaapi

Official Python client for the [Zeta API](https://zetaapi.cloud): real MetaTrader 5 (and MT4) terminals
in the cloud, read and traded over plain HTTP, Server-Sent Events and WebSocket.

- Python 3.9+, sync (`Zeta`) and asyncio (`AsyncZeta`) clients on `httpx`; typed (`py.typed`, TypedDicts).
- Safe by default: every trade carries an `Idempotency-Key` (generated for you), and only safe requests
  are retried, so a retry never trades twice.
- Live data with automatic reconnect over SSE (`account.stream()`), or one WebSocket for many accounts
  (`pip install "zetaapi[ws]"`).

```bash
pip install zetaapi            # REST + SSE streaming
pip install "zetaapi[ws]"      # + the WebSocket client
```

## Quickstart: first trade in 5 minutes

You need two things:

1. **An API key**: sign up at [zetaapi.cloud](https://zetaapi.cloud/signup), verify your email, add credits (from $10), create
   a key under **API keys** (it starts with `zk_` and is shown once), then `export ZETA_API_KEY=zk_...`
   (PowerShell: `$env:ZETA_API_KEY = "zk_..."`).
   Choose **Read only** there for code that only looks (dashboards, journals): such a key can read
   everything and gets `403 read_only_key` on anything that trades or changes accounts.
2. **A demo MetaTrader account** (login, password, server). No broker needed: the MetaTrader 5 web terminal
   at [web.metatrader.app/terminal](https://web.metatrader.app/terminal) → **Open Demo account** gives you a
   login on server `MetaQuotes-Demo`. Any broker's free MT5 or MT4 demo works too (for MT4 pass `platform="mt4"`).

```python
import os
from zeta import Zeta

zeta = Zeta(api_key=os.environ["ZETA_API_KEY"])
account = zeta.accounts.create(12345678, "your-demo-password", "MetaQuotes-Demo")
zeta.accounts.wait_until_connected(account["id"])  # usually 20-55 s

acc = zeta.account(account["id"])
print(acc.info()["data"]["balance"], acc.quotes(["EURUSD"]))

order = acc.place_order("EURUSD", "buy", 0.01)
print(order["status"], order["position"], order["fillPrice"])
acc.close_position(order["position"])

for ev in acc.stream(["EURUSD"]):  # tick, account, positions, orders, status; Ctrl+C to stop
    print(ev.type, ev.data)
```

Ran it before? `accounts.create` raises `ZetaError` `account_exists` with the existing id in
`err.details["accountId"]`. Forex is closed at weekends: use `BTCUSD` then. Delete the account when done
(`zeta.accounts.delete(id)`). The runnable version is `examples/quickstart.py` (in the source distribution, `pip download --no-binary :all: zetaapi`).
Guides, errors and limits: https://zetaapi.cloud/docs.

A client, an account handle, plain dicts back (keys as in the API: `fillPrice`, `brokerSymbol`, ...).

Async is the same with `await`:

```python
from zeta import AsyncZeta

async with AsyncZeta(api_key="zk_...") as zeta:
    acc = zeta.account(account_id)
    order = await acc.place_order("EURUSD", "buy", 0.01)
    async for ev in acc.stream(["EURUSD"]):
        print(ev.type, ev.data)
```

## Client

```python
Zeta(
    api_key="zk_...",
    base_url="https://zetaapi.cloud",  # default
    max_retries=3,                     # retries for safe requests (see "Retries")
    timeout=60.0,                      # seconds per attempt
    retry_base=0.5, retry_max=8.0,     # backoff (seconds)
    http_client=None, transport=None,  # your own httpx.Client / transport
)
```

`Zeta` and `AsyncZeta` are context managers (`with` / `async with`) that close their HTTP client.

## Accounts

| Method | Returns |
|---|---|
| `zeta.accounts.create(login, password, server, *, platform=None, external_ref=None, read_only=None, sleep_after_minutes=None)` | `Account` (status `provisioning`). `read_only=True` with the account's investor password: reads work, trading raises `ZetaError` `read_only_account` |
| `zeta.accounts.list(*, limit, cursor, external_ref)` | `{"data": [Account], "nextCursor"}` |
| `zeta.accounts.list_all(*, limit, external_ref)` | iterator (async iterator) over every account |
| `zeta.accounts.get(account_id)` | `Account` |
| `zeta.accounts.update_credentials(account_id, password, *, server=None, read_only=None)` | `Account` |
| `zeta.accounts.sleep(account_id)` | `Account` with status `sleeping`: the terminal closes and connected time stops counting. Positions stay at the broker; the next data or trading request wakes it. Works with a read-only key |
| `zeta.accounts.update(account_id, *, sleep_after_minutes)` | `Account`. The account's own idle timeout in minutes (5-120); `None` = the workspace's setting |
| `zeta.accounts.delete(account_id)` | `None` (terminal stops; positions stay open at the broker) |
| `zeta.accounts.wait_until_connected(account_id, *, timeout=600, interval=3, on_status=None)` | `Account` once `connected` |

### Copy trading: `zeta.copy`

A link copies every trade of a master account to a follower account. Both accounts stay connected
while the link is active.

| Method | Returns |
|---|---|
| `zeta.copy.create(source_account_id, target_account_id, *, sizing, symbols, symbol_map, max_volume, reverse, copy_stops, status)` | `CopyLink`. `sizing` is `{"mode": "multiplier", "value": 0.5}`, `{"mode": "fixedLot", "value": 0.1}` or `{"mode": "balanceRatio"}` |
| `zeta.copy.list()` / `zeta.copy.get(link_id)` | The links / one link with its open copies |
| `zeta.copy.update(link_id, *, sizing, symbols, symbol_map, max_volume, reverse, copy_stops, status)` | `CopyLink`. `status="paused"` pauses, `status="active"` starts again |
| `zeta.copy.delete(link_id)` | `None`. Copies already open stay open on the follower |
| `zeta.copy.events(link_id, *, limit)` | What was copied and what was skipped, newest first |

`zeta.settings()` returns the workspace's idle timeout (`sleepAfterMinutes`, with its allowed range);
`zeta.update_settings(sleep_after_minutes=10)` changes it (`None` = the standard 2 hours).

Reading accounts in short bursts (a journal, a nightly sync)? Request, read, sleep:

```python
acc = zeta.account(account_id)
try:
    acc.info()                      # wakes a sleeping account (409 account_not_connected)
except ZetaError as e:
    if e.code != "account_not_connected":
        raise
acc.wait_until_connected()
info, deals = acc.info(), acc.history.deals(from_=since)
acc.sleep()                         # connected time stops counting here
```

`wait_until_connected` raises `ZetaError` with code `auth_failed` (Zeta does not retry a wrong
login/password/server), `account_stopped` (see `err.details["account"]["statusReason"]`) or `timeout`.

## Account data and trading: `zeta.account(id)`

| Method | Returns |
|---|---|
| `get()`, `wait_until_connected(...)`, `sleep()` | `Account` |
| `info()` | `{"asOf", "stale", "data": AccountInfo}` |
| `positions()` | `{"asOf", "stale", "data": [Position]}` |
| `orders()` | `{"asOf", "stale", "data": [PendingOrder]}` |
| `quotes(["EURUSD", "XAUUSD"])` | `[Quote]` (1-20 symbols) |
| `candles(symbol, timeframe, *, limit, from_, to)` | `{"symbol", "brokerSymbol", "timeframe", "truncated", "data": [Candle]}`, oldest first |
| `symbols(search=None)` | `[SymbolSpec]` |
| `history.deals(*, from_, to, limit)` | `{"data": [Deal], "truncated"}` |
| `stats(*, from_, to)` | `Stats`: profit, win rate, profit factor, drawdown, growth, per symbol and per day |
| `risk()` | `Risk`: the account's risk rules and, per limit, what is used, what remains and the equity level that breaches it |
| `set_risk(*, daily_loss, max_drawdown, profit_target, starting_balance, day_starts_at, time_zone, action)` | `Risk`. Limits are `{"percent": 5}` (of the starting balance) or `{"amount": 5000}`; `action` is `notify` or `close_all` |
| `reset_risk()`, `delete_risk()` | `Risk` after ending a breach and measuring afresh; `None` after removing the rules |
| `place_order(symbol, side, volume, *, type="market", price, sl, tp, deviation, expiration, comment, client_ref, adjust_stops, idempotency_key)` | `Order` |
| `close_position(ticket, *, volume, comment, idempotency_key)` | `Order` |
| `modify_position(ticket, *, sl, tp, adjust_stops, idempotency_key)` | `Order` (not given = keep, `None` = remove). `adjust_stops=True`: a level closer than the broker allows is placed at the closest allowed one |
| `modify_order(ticket, *, price, sl, tp, expiration, adjust_stops, idempotency_key)` | `Order` |
| `cancel_order(ticket, *, idempotency_key)` | `Order` |
| `get_order(order_id)` | `Order` |
| `wait_for_order(order_id, *, timeout=120, interval=2)` | `Order` once its outcome is known |
| `stream(symbols=None, *, on_tick, on_account, on_positions, on_orders, on_status, on_subscribed, on_risk, on_event, on_error)` | `Stream` |

Times (`from_`, `to`, `expiration`) take a `datetime` (naive = UTC), a `date` or an ISO string.
`timeframe`: `M1 M5 M15 M30 H1 H4 D1 W1 MN1`. `magic` is a decimal string (64-bit).

Also: `zeta.usage(from_=None, to=None)`, `zeta.me()`, `zeta.brokers()`.

### Risk rules

```python
acc.set_risk(daily_loss={"percent": 5}, max_drawdown={"percent": 10, "mode": "trailing"},
             profit_target={"percent": 8}, action="close_all")
state = acc.risk()["state"]
print(state["dailyLoss"]["remaining"], state["maxDrawdown"]["level"], state["breached"])
```

Zeta API checks the rules on every account update, so you do not keep a stream open or do the
arithmetic. Deposits and withdrawals are not counted as profit or loss. On a breach the stream sends a
`risk` event (`on_risk`). With `close_all` every position is closed, pending orders are cancelled and
new orders raise `ZetaError` `risk_limit_breached` until the trading day ends or you call
`reset_risk()`. A read-only account can use `notify` only. An account with rules stays connected,
and connected time is billed.

### Trade results

| `order["status"]` | Meaning |
|---|---|
| `filled`, `partially_filled`, `placed` | done; `order["position"]` is the ticket to close later |
| `done` | modify / cancel applied |
| `sent`, `unknown` | **outcome not known yet**: do not place it again with a new key; `acc.wait_for_order(order["id"])` |

A rejected trade raises `ZetaError`; `err.order` has Zeta's record (with `retcode`).

## Retries and idempotency

- Reads are retried on no answer, `429` and `5xx` with exponential backoff and jitter (`Retry-After` honoured).
- Trades always send an `Idempotency-Key` (a UUID unless you pass `idempotency_key=`) and are retried
  **with the same key** on no answer, `429` and `5xx`. A recorded rejection (`err.order` set) is not
  retried: the same key would only replay it. A new trade gets a new key; a trade is never retried with a new key.
- `accounts.create`, `update_credentials` and `delete` are never retried.
- If a trade still fails without an answer, `err.idempotency_key` holds the key: call again with
  `idempotency_key=err.idempotency_key` to learn its outcome safely.

## Errors

```python
from zeta import ZetaError

try:
    acc.place_order("EURUSD", "buy", 0.01, sl=1.09)
except ZetaError as err:
    print(err.status, err.code, err.message, err.details, err.request_id, err.order, err.retryable)
```

`status` is the HTTP status, `0` when no answer arrived (`network_error`, `timeout`, `connection_lost`,
`closed`). The API's codes (`validation_failed`, `unauthorized`, `not_found`, `account_not_connected`,
`idempotency_key_reused`, `market_closed`, `busy`, `snapshot_pending`, `risk_limit_breached`, ...) are listed at
<https://zetaapi.cloud/docs/errors>, with what to do about each in <https://zetaapi.cloud/llms.txt>. SDK-side codes:
`invalid_idempotency_key`, `validation_failed` (bad ticket), `auth_failed`, `account_stopped`,
`handler_error`, `websocket_unavailable`.

## Streaming (SSE)

```python
stream = acc.stream(
    ["EURUSD", "XAUUSD"],                       # up to 50 (10 on MT4); optional
    on_tick=lambda t: print(t["symbol"], t["bid"], t["ask"]),
    on_account=lambda e: print("equity", e["data"]["equity"]),
    on_positions=lambda e: print(len(e["data"]), "positions"),
    on_status=lambda e: print(e["status"], e["statusReason"]),
    on_error=lambda err, will_retry: print(err.code, will_retry),
)
stream.run()      # or: for ev in stream: ...   (ev.type, ev.data)
stream.close()    # from another thread, a callback or a loop body
```

Reconnects by itself with backoff (and when nothing, not even the 15 s keepalive, arrives for 45 s).
After each (re)connect the first events bring you up to date. Stops for good on `400/401/403/404`
(`on_error(err, False)`). The async version: `async for ev in acc.stream(...)` or `await stream.run()`.

## WebSocket (`pip install "zetaapi[ws]"`, asyncio)

```python
async with AsyncZeta(api_key="zk_...") as zeta, zeta.ws() as ws:
    ws.on("positions", lambda e, account_id: print(account_id, len(e["data"])))
    await ws.subscribe(account_id, ["EURUSD"], on_tick=lambda t: print(t["bid"]))
    order = await ws.place_order(account_id, "EURUSD", "buy", 0.01)
    async for ev in ws:                      # Event(type, data, account_id)
        ...
```

- Methods: `subscribe(account_id, symbols=None, **handlers)`, `unsubscribe`, `place_order`, `close_position`,
  `modify_position`, `modify_order`, `cancel_order` (same arguments as the REST handle with `account_id`
  first), `ping`, `close`, `on(event, fn)`.
- Auth with the `Authorization` header (default) or `auth="message"`. Answers are matched by `id`.
  On a drop it reconnects with backoff, subscribes again and resends unanswered requests (trades keep
  their `idempotencyKey`). A wrong key stops it for good (`ZetaError` 401).
- Options: `url`, `reconnect=True`, `max_reconnect_delay=30`, `request_timeout=60`, `ping_interval=20`.
- `zeta.ws()` also exists on the sync `Zeta`, but the socket is asyncio: use it inside an event loop.

## CCXT interface (`pip install "zetaapi[ccxt]"`)

Code written for [CCXT](https://github.com/ccxt/ccxt) runs on MetaTrader 4 and 5 accounts: the
package carries a CCXT exchange class named `zeta`, with the unified calls CCXT users know.

```python
from zeta.ccxt import zeta            # asyncio: from zeta.ccxt.async_support import zeta

exchange = zeta({"apiKey": "zk_...", "uid": "<Zeta account id>"})   # one account on the key: uid is optional
exchange.load_markets()
exchange.fetch_ticker("EUR/USD:USD")                    # bid and ask
exchange.fetch_ohlcv("XAU/USD:USD", "1h", limit=100)
exchange.fetch_balance()
order = exchange.create_order("EUR/USD:USD", "market", "buy", 0.01,
                              params={"stopLoss": {"triggerPrice": 1.05}, "takeProfit": {"triggerPrice": 1.12}})
exchange.fetch_positions()
exchange.close_position("EUR/USD:USD")
```

- **Symbols.** Every MetaTrader instrument is a margin contract without expiry, so markets are CCXT
  `swap` markets: `EUR/USD:USD`, `XAU/USD:USD`, `US30/USD:USD`. The plain MetaTrader name (`EURUSD`)
  is the market id and works wherever a symbol does.
- **Amounts are lots.** `contractSize` is the size of one lot (100000 for EURUSD).
- **Covered:** `fetch_markets`, `fetch_ticker(s)`, `fetch_bids_asks`, `fetch_ohlcv`, `fetch_balance`,
  `fetch_leverage`, `create_order` (market, limit, and stop with `triggerPrice`), `edit_order`,
  `cancel_order`, `cancel_all_orders`, `fetch_open_orders`, `fetch_order`, `fetch_my_trades`,
  `fetch_positions`, `fetch_position`, `close_position`, `close_all_positions`, `fetch_accounts`.
  MetaTrader has no order book, no public trade list and no last-trade price, so those are not there
  (`exchange.has` says so) and a ticker carries `bid` and `ask`.
- **Errors** are CCXT errors (`InsufficientFunds`, `InvalidOrder`, `MarketClosed`, `BadSymbol`, ...).
- **Orders are safe to retry:** each one carries an idempotency key; pass your own as
  `params["idempotencyKey"]` and send an interrupted order again with the same key.
- **Not in CCXT, added here:** `add_account(login, password, server, platform="mt5")`,
  `wait_until_connected()`, `set_position_stops(ticket, stop_loss, take_profit)`. Every endpoint is
  also there the CCXT way (`exchange.privateGetV1AccountsIdStats({"id": account_id})`).
- **Bots that find an exchange by name:** call `zeta.ccxt.register()` once and `ccxt.zeta`,
  `ccxt.async_support.zeta` and `"zeta" in ccxt.exchanges` all work.

The exchange code is the same file offered to CCXT itself, converted by CCXT's own tools
(`sdk/scripts/sync-ccxt.py`); it needs Python 3.10 or newer, as CCXT does.

## Examples

- [`examples/quickstart.py`](examples/quickstart.py): add an account, buy, stream, close, delete.
- [`examples/websocket.py`](examples/websocket.py): many accounts on one WebSocket.
- [`examples/candles_and_history.py`](examples/candles_and_history.py): balance, positions, candles, deals.

## Guides

- [MT5 Python API](https://zetaapi.cloud/mt5-python-api/): what the library does, next to the MetaTrader5 package
- [Copy trading API](https://zetaapi.cloud/copy-trading-api/) and [many MT4 and MT5 accounts on one API](https://zetaapi.cloud/multiple-mt5-accounts-api/)
- [Place, change and close orders](https://zetaapi.cloud/blog/mt5-place-order-python-javascript/)
- [Trade history with stop loss, take profit and close reason](https://zetaapi.cloud/blog/mt5-trade-history-api/)
- [Stream prices over WebSocket](https://zetaapi.cloud/blog/mt5-websocket-api/)
- [Build a trading bot](https://zetaapi.cloud/blog/mt5-python-trading-bot/), [a trade copier](https://zetaapi.cloud/blog/mt5-trade-copier-api/) or [a trading journal](https://zetaapi.cloud/blog/mt5-trading-journal-api/)
- [Read-only access with the investor password](https://zetaapi.cloud/blog/mt5-investor-password-api/)
- [MT4 and MT5: what differs](https://zetaapi.cloud/blog/mt4-vs-mt5-api/)
- [All guides](https://zetaapi.cloud/blog/), [FAQ](https://zetaapi.cloud/faq/), [pricing](https://zetaapi.cloud/pricing)

## Development

```bash
python -m venv .venv && . .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
pytest          # httpx.MockTransport and a local websockets server
mypy            # strict
```
