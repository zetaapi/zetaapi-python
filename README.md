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
   Keep this key on your server. For your customers' browsers and apps, see
   [Keys for your own customers](#keys-for-your-own-customers).
2. **A demo MetaTrader account** (login, password, server). No broker needed: the MetaTrader 5 web terminal
   at [web.metatrader.app/terminal](https://web.metatrader.app/terminal) → **Open Demo account** gives you a
   login on server `MetaQuotes-Demo`. Any broker's free MT5 or MT4 demo works too (for MT4 pass `platform="mt4"`).

```python
import os
from zeta import Zeta

zeta = Zeta(api_key=os.environ["ZETA_API_KEY"])
account = zeta.accounts.create(12345678, "your-demo-password", "MetaQuotes-Demo")
zeta.accounts.wait_until_connected(account["id"])  # usually 30 s - 3 min

acc = zeta.account(account["id"])
print(acc.info()["data"]["balance"], acc.quotes(["EURUSD"]))

order = acc.place_order("EURUSD", "buy", 0.01)
print(order["status"], order["position"], order["fillPrice"])
acc.close_position(order["position"])

for ev in acc.stream(["EURUSD"]):  # tick, account, positions, orders, status, ...; Ctrl+C to stop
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

## Keys for your own customers

You run a platform and each of your customers has an account. Your own key must never reach a
browser or an app: it can do everything in your workspace. Make a key limited to the customer's
account on your server and hand that one over.

```python
# On your server, with your own key
zeta = Zeta(api_key=os.environ["ZETA_API_KEY"])
made = zeta.keys.create(
    name=f"customer {customer_id}",
    account_ids=[account_id],   # 1 to 50 accounts
    expires_in_minutes=60,      # or expires_at=a datetime; default one day, at most 30 days
)
# Send made["key"] to that customer's browser. It is shown only now.
```

```js
// In the customer's browser, with the key your server sent (npm install zetaapi-sdk)
import { Zeta } from 'zetaapi-sdk';

const ws = new Zeta({ apiKey: key }).ws();
await ws.subscribe(accountId, ['EURUSD'], { onTick: (t) => console.log(t.bid, t.ask) });
await ws.placeOrder(accountId, { symbol: 'EURUSD', side: 'buy', volume: 0.01 });
```

A customer's own Python program uses the key the same way: `Zeta(api_key=key).account(account_id)`.

A key limited to accounts can read those accounts, follow their live data, trade on them and wake
them. With `scope="read_only"` it can only read and follow. It cannot:

- add, change or delete accounts
- put an account to sleep
- change passwords or risk rules
- see any other account (`404 not_found`)
- read the balance, usage or settings of your workspace

Those answer `403 account_key`. The key expires after one day unless you say otherwise, and after
30 days at most; an expired key answers `401 unauthorized`. Create these keys with a full key for the
whole workspace: a read-only key and a limited key cannot create keys. Revoking the key that made it
revokes it too.

| Method | Returns |
|---|---|
| `zeta.keys.create(name, account_ids, *, scope=None, expires_in_minutes=None, expires_at=None)` | `CreatedApiKey`: the key's record plus `key`, the full key, in this answer only. Pass `expires_in_minutes` or `expires_at`, not both |
| `zeta.keys.list(*, account_id=None)` | `List[ApiKey]`: the keys limited to accounts that still work, newest first, at most 500 |
| `zeta.keys.revoke(key_id)` | `None`. Takes the `id`, not the key. Requests with the key raise `ZetaError` 401 from now on and its live streams end. Safe to repeat |

`zeta.me()` tells a key what it is: `apiKey["accountIds"]` (empty = every account) and `apiKey["expiresAt"]`.

## Connect links

For a platform whose customers bring their own MetaTrader accounts. You make a link and send it to
your customer. They type the account number, the server and the password on a page on zetaapi.cloud.
The password goes from their browser to Zeta and never passes through your servers.

```python
link = zeta.connect_links.create(external_ref="customer-8812")
# Send link["url"] to your customer. It is shown only now.
done = zeta.connect_links.wait_until_done(link["id"])
if done["status"] == "connected":
    account_id = done["accountId"]  # an ordinary account from here on
```

`wait_until_done` returns once the link is `connected`, `refused` (see `lastError`), `used_up`,
`expired` or `revoked`, and raises `ZetaError` `timeout` after 10 minutes (`timeout=`, `interval=`, in seconds).
Also: `zeta.connect_links.list(limit=None, cursor=None)`, `.get(link_id)` and `.revoke(link_id)`.
`AsyncZeta` has the same methods with `await`.

## Accounts

| Method | Returns |
|---|---|
| `zeta.accounts.create(login, password, server, *, platform=None, external_ref=None, read_only=None, sleep_after_minutes=None, tags=None)` | `Account` (status `provisioning`). `read_only=True` with the account's investor password: reads work, trading raises `ZetaError` `read_only_account` |
| `zeta.accounts.list(*, limit, cursor, external_ref, tag, status)` | `{"data": [Account], "nextCursor"}`. `tag`: one tag or a list (accounts that carry all of them; an empty one raises `ZetaError` `validation_failed`); `status`: e.g. `"sleeping"` |
| `zeta.accounts.list_all(*, limit, external_ref, tag, status)` | iterator (async iterator) over every account |
| `zeta.accounts.get(account_id)` | `Account` |
| `zeta.accounts.update_credentials(account_id, password, *, server=None, read_only=None)` | `Account` |
| `zeta.accounts.sleep(account_id)` | `Account` with status `sleeping`: the terminal closes and connected time stops counting. Positions stay at the broker; the next data or trading request wakes it. Works with a read-only key |
| `zeta.accounts.wake(account_id)` | `Account`. Wakes a sleeping account now (status `provisioning` until it is connected); an account that is not asleep is returned unchanged. Works with a read-only key |
| `zeta.accounts.update(account_id, *, sleep_after_minutes, tags)` | `Account`. `sleep_after_minutes`: the account's own idle timeout in minutes (from 5 minutes up to the longest the workspace may choose), `None` = the workspace's setting. `tags`: the new list, which replaces the old one. Pass at least one of the two |
| `zeta.accounts.set_tags(account_id, tags)` | `Account`. The same as `update(account_id, tags=tags)`; `[]` removes every tag |
| `zeta.accounts.bulk_add(accounts)` | `BulkAnswer`. Adds 1 to 100 accounts, each a dict of the arguments of `create` (`tags`: a list, or one tag as a str). Not sent again after a timeout |
| `zeta.accounts.bulk_wake(*, account_ids=None, tag=None, cursor=None)` | `BulkAnswer`. Wakes up to 500 sleeping accounts per call: pass `account_ids` or `tag` |
| `zeta.accounts.bulk_sleep(*, account_ids=None, tag=None, cursor=None)` | `BulkAnswer`. Puts up to 500 accounts to sleep per call: pass `account_ids` or `tag` |
| `zeta.accounts.delete(account_id)` | `None` (terminal stops; positions stay open at the broker) |
| `zeta.accounts.wait_until_connected(account_id, *, timeout=600, interval=3, on_status=None)` | `Account` once `connected` |

### Tags and many accounts at once

A tag is your own label on an account (at most 20 per account; letters, digits and `. _ : = / @ + -`,
no spaces or commas). List by tag, or wake and sleep every account that carries one.

```python
# Add 3 accounts with a tag in one call
added = zeta.accounts.bulk_add([
    {"login": 1001, "password": "pw-1", "server": "Broker-Server", "tags": ["cohort:2027-01"]},
    {"login": 1002, "password": "pw-2", "server": "Broker-Server", "tags": ["cohort:2027-01"]},
    {"login": 1003, "password": "pw-3", "server": "Broker-Server", "tags": ["cohort:2027-01"]},
])
for r in added["data"]:
    if not r["ok"]:
        print(f'account {r["index"]} was not added: {r["error"]["code"]}')

# List by tag
for a in zeta.accounts.list_all(tag="cohort:2027-01"):
    print(a["id"], a["status"])

# Sleep every account with the tag
cursor = None
while True:
    page = zeta.accounts.bulk_sleep(tag="cohort:2027-01", cursor=cursor)
    print(page["succeeded"], "asleep,", page["failed"], "not")
    cursor = page.get("nextCursor")
    if not cursor:
        break
```

A bulk call answers `{"data", "succeeded", "failed", "nextCursor"}` with one entry per account:
`{"index", "id", "ok", "account", "error"}` (`index` only from `bulk_add`, `account` when `ok`,
`error` when not). One account that fails does not stop the others and does not raise: read `ok`
and `error["code"]` (the same codes the single calls use). Only a malformed request raises, and
then nothing is done. A key limited to accounts cannot make bulk calls. With `AsyncZeta` the same
methods are awaited.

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
| `get()`, `wait_until_connected(...)`, `sleep()`, `wake()` | `Account` |
| `info()` | `{"asOf", "stale", "data": AccountInfo}` |
| `positions()` | `{"asOf", "stale", "data": [Position]}`. With `"incomplete": True` when a position or order could not be read and is missing (`info()` and `orders()` carry it too) |
| `orders()` | `{"asOf", "stale", "data": [PendingOrder]}` |
| `quotes(["EURUSD", "XAUUSD"])` | `[Quote]` (1-20 symbols). A symbol without a price right now is left out |
| `quotes_answer(["EURUSD", "XAUUSD"])` | `QuotesAnswer`: the whole answer, `{"data": [Quote], "missing": [...]}`. `missing` names the symbols without a price right now (a closed market, an expired future); absent when every symbol has one |
| `margin(symbol, side, volume, *, price=None)` | `MarginEstimate`: the margin an order would need, before it is sent: `margin` (account currency), `price` (the price it was worked out at), `freeMargin`, `freeMarginAfter`, `enough`. Nothing is sent to the broker. `price` is for a pending order (default: the current ask or bid); MT4 always uses the current price. A broker that raises its margin at times (weekends, news) may take more when the order is placed |
| `server_time()` | `ServerTime`: `time` (now, real UTC), `brokerTime` (the same moment on the broker's trade server clock), `offsetSeconds`. Every time in the API is already real UTC; this is for matching a broker statement or the MetaTrader window |
| `ticks(symbol, *, from_, to, limit)` | `{"symbol", "brokerSymbol", "truncated", "nextFrom", "data": [HistoryTick]}`, oldest first. MT5 only, up to 30 days back; pass `nextFrom` as `from_` for the next page |
| `candles(symbol, timeframe, *, limit, from_, to)` | `{"symbol", "brokerSymbol", "timeframe", "truncated", "data": [Candle]}`, oldest first |
| `symbols(search=None)` | `[SymbolSpec]` |
| `history.deals(*, from_, to, limit, position, order)` | `{"data": [Deal], "truncated"}`, oldest first. Default: the last 7 days, 500 deals; at most 90 days and 1000 deals. With `position` or `order` (a ticket, not both): only the deals of that position or order, from any time |
| `history.orders(*, from_, to, limit, position, order)` | `{"data": [HistoryOrder], "truncated"}`: orders that are filled, cancelled, expired or rejected, oldest first by the time they were finished. Same period rules; with `position` or `order`: the orders of that position, or that one order. Orders still waiting are in `orders()` |
| `stats(*, from_, to)` | `Stats`: profit, win rate, profit factor, drawdown, growth, per symbol and per day |
| `risk()` | `Risk`: the account's risk rules and, per limit, what is used, what remains and the equity level that breaches it |
| `set_risk(*, daily_loss, max_drawdown, profit_target, starting_balance, day_starts_at, time_zone, action)` | `Risk`. Limits are `{"percent": 5}` (of the starting balance) or `{"amount": 5000}`; `action` is `notify` or `close_all` |
| `reset_risk()`, `delete_risk()` | `Risk` after ending a breach and measuring afresh; `None` after removing the rules |
| `set_trailing_stop(ticket, distance, *, units, activate_after, step)` | `TrailingStop`. The stop loss follows the best price of the position, `distance` behind it. `units` is `points` (default), `pips` or `price` |
| `trailing_stop(ticket)`, `trailing_stops()` | `TrailingStop` of one position (`not_found` when it has none); `[TrailingStop]` of the account |
| `remove_trailing_stop(ticket)` | `None`. The stop loss stays at the broker where it is |
| `place_order(symbol, side, volume, *, type="market", price, stop_limit_price, sl, tp, sl_units, tp_units, deviation, expiration, comment, client_ref, adjust_stops, idempotency_key)` | `Order`. `type`: `market`, `limit`, `stop` or `stop_limit` (MT5 only: `price` wakes the order up, `stop_limit_price` is where its limit order then waits) |
| `close_position(ticket, *, volume, comment, idempotency_key)` | `Order` |
| `close_position_by(ticket, by, *, idempotency_key)` | `Order`: closes a position against an opposite position of the same symbol (`by` is its ticket). For MT4 accounts and MT5 hedging accounts |
| `close_all_positions(*, symbol, side, comment, idempotency_key)` | `CloseAllResult`: `{"data": [Order, ...], "errors": [...], "closed": n, "failed": n}`. Every open position, or those of one symbol and/or side. Waits at least 100 seconds for the answer (the client's `timeout` when that is longer) |
| `modify_position(ticket, *, sl, tp, sl_units, tp_units, adjust_stops, idempotency_key)` | `Order` (not given = keep, `None` = remove). `adjust_stops=True`: a level closer than the broker allows is placed at the closest allowed one |
| `modify_order(ticket, *, price, stop_limit_price, sl, tp, sl_units, tp_units, expiration, adjust_stops, idempotency_key)` | `Order` (not given = keep; `None` removes `sl`, `tp` or `expiration`; `price` and `stop_limit_price` cannot be `None`) |
| `cancel_order(ticket, *, idempotency_key)` | `Order` |
| `get_order(order_id)` | `Order` |
| `wait_for_order(order_id, *, timeout=120, interval=2)` | `Order` once its outcome is known |
| `stream(symbols=None, *, candles=None, deals=False, on_tick, on_account, on_positions, on_orders, on_status, on_subscribed, on_risk, on_candle, on_deal, on_copy, on_event, on_error)` | `Stream` |

Times (`from_`, `to`, `expiration`) take a `datetime` (naive = UTC), a `date` or an ISO string.
`timeframe`: `M1 M2 M3 M4 M5 M6 M10 M12 M15 M20 M30 H1 H2 H3 H4 H6 H8 H12 D1 W1 MN1`, on MT4 accounts too.
`magic` is a decimal string (64-bit).

Also: `zeta.usage(from_=None, to=None)`, `zeta.me()`, `zeta.brokers()`.

| Method | Returns |
|---|---|
| `zeta.balance()` | `Balance`: `{"balanceUsd", "low", "perAccountHourUsd", "awakeAccounts", "hoursLeft", "autoTopup"}`, the workspace's prepaid credit and the hours it lasts while the accounts now awake stay awake. Reading it never wakes an account. Works with a read-only key, not with a key limited to accounts |

### Stops as a distance, stop-limit, close-by, close all

```python
# Stop loss 50 pips from the entry price, take profit at 1% of the balance.
order = acc.place_order("EURUSD", "buy", 0.01, sl=50, sl_units="pips", tp=1, tp_units="balance_percent")
print(order["sl"], order["tp"])          # always prices

# Stop-limit (MT5): at 1.1000 a buy limit is placed at 1.0990.
acc.place_order("EURUSD", "buy", 0.01, type="stop_limit", price=1.1000, stop_limit_price=1.0990)

acc.close_position_by(buy_ticket, sell_ticket)       # the smaller volume leaves both positions
result = acc.close_all_positions(symbol="EURUSD")    # or side="buy", or nothing for every position
print(result["closed"], result["failed"], [o["status"] for o in result["data"]])
```

- `sl_units` / `tp_units`: `price` (default), `distance` (in price, for example 0.0050), `points`,
  `pips`, `money` (account currency) or `balance_percent`. The distance is measured from the entry
  price: the price a market order is sent at, a pending order's own price, a position's open price.
- MetaTrader 4 has no stop-limit orders: an MT4 account raises `ZetaError` `not_available_on_mt4`.
- `close_all_positions` does not raise when one position cannot be closed: the others are still
  closed, and each record in `data` has its own `status` and `error`.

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

### Trailing stop

```python
acc.set_trailing_stop(ticket, 200)                                  # 200 points behind the best price
acc.set_trailing_stop(ticket, 20, units="pips", activate_after=10)  # start once 10 pips in profit
ts = acc.trailing_stop(ticket)
print(ts["active"], ts["bestPrice"], ts["stopLoss"], ts["moves"], ts["lastError"])
acc.remove_trailing_stop(ticket)
```

Zeta API moves the stop loss of the position to `distance` behind the best price it reaches (the
highest for a buy, the lowest for a sell) and never back, and it never loosens a tighter stop you
set yourself. The price is checked on every account update, about every 2 seconds, so you do not
keep a stream open. A move is sent only when the stop can move by at least `step` (default: a tenth
of the distance). Each move is an ordinary change of the stop loss, listed with the account's
orders as `modify_position` with `clientRef` `trailing_stop`. The stop loss itself is held by the
broker, so the position keeps its last stop when the account is not connected; the stop does not
move while the account is asleep. MT4 and MT5 alike.

The account must be connected to set one (`account_not_connected` otherwise) and stays connected
while it has one, and connected time is billed. A trailing stop ends when the position is closed or
with `remove_trailing_stop`; setting it again replaces it and starts from the current price. A
`distance` closer than the broker allows for the symbol raises `validation_failed`. A move the
broker refuses shows in `lastError` and is tried again after 15 seconds, then after longer waits
(up to 10 minutes). An account can have up to
200 (`too_many_trailing_stops`).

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
- Never sent again: `accounts.create`, `accounts.update_credentials`, `accounts.update` (and `set_tags`),
  `accounts.bulk_add`, `accounts.delete`, `update_settings`, `copy.create`, `copy.update`, `copy.delete`,
  `keys.create`, `connect_links.create`, `reset_risk` and `remove_trailing_stop`.
- Sent again like a read, because repeating them changes nothing: `accounts.sleep`, `accounts.wake`,
  `accounts.bulk_wake`, `accounts.bulk_sleep`, `set_risk`, `delete_risk`, `set_trailing_stop`,
  `keys.revoke` and `connect_links.revoke`.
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
`idempotency_key_reused`, `market_closed`, `busy`, `snapshot_pending`, `risk_limit_breached`, `read_only_key`,
`account_key` (a [key limited to accounts](#keys-for-your-own-customers) on anything but its own accounts' data and
trading), ...) are listed at
<https://zetaapi.cloud/docs/errors>, with what to do about each in <https://zetaapi.cloud/llms.txt>. SDK-side codes:
`invalid_idempotency_key`, `validation_failed` (a bad ticket, an empty `tag` filter, `None` as an order's price), `auth_failed`, `account_stopped`,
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
After each (re)connect the first events bring you up to date. Stops for good on `400/401/403/404`:
`on_error(err, False)` is called, or, when you gave no `on_error`, the `ZetaError` is raised from the
loop or `run()`. The async version: `async for ev in acc.stream(...)` or `await stream.run()`; its
handlers may be coroutine functions, which are run as tasks.

Events and their handlers: `tick` (`on_tick`), `account` (`on_account`), `positions` (`on_positions`),
`orders` (`on_orders`), `status` (`on_status`), `subscribed` (`on_subscribed`), `risk` (`on_risk`),
`candle` (`on_candle`), `deal` (`on_deal`) and `copy` (`on_copy`: a `CopyEvent`, what a copy link of
the account copied or skipped). `on_event` gets every event.

Live candles and deals are off unless you ask for them:

```python
stream = acc.stream(
    ["EURUSD", "XAUUSD"],
    candles=["M1", "H1"],                       # up to 3 timeframes; symbols times timeframes at most 20
    deals=True,
    on_candle=lambda c: print(c["symbol"], c["timeframe"], c["time"], c["close"], c["complete"]),
    on_deal=lambda d: print(d["ticket"], d["symbol"], d["entry"], d["profit"]),
)
```

- `candle` (`LiveCandle`): `symbol, brokerSymbol, timeframe, time, open, high, low, close, tickVolume, spread,
  volume, complete`. The bar that is forming is sent when the stream opens and again when it changed, at most
  once a second per symbol and timeframe (`complete` false). When the next bar has started, the finished
  bar is sent once more with `complete` true, then the new one. A quiet market sends nothing. The bars are the
  broker's own, from the account's terminal; `time` is the bar's open time in UTC, as in `candles()`.
  Candles need symbols: without them the API answers `400 validation_failed`.
- `deal` (`Deal`): the same dict as one item of `history.deals()`, for every deal made while the stream is open
  (opening, closing, balance operations), about a second or two after the trade. Deals made before the
  stream opened are not sent: read `history.deals()` for those.

## WebSocket (`pip install "zetaapi[ws]"`, asyncio)

```python
async with AsyncZeta(api_key="zk_...") as zeta, zeta.ws() as ws:
    ws.on("positions", lambda e, account_id: print(account_id, len(e["data"])))
    await ws.subscribe(account_id, ["EURUSD"], on_tick=lambda t: print(t["bid"]))
    order = await ws.place_order(account_id, "EURUSD", "buy", 0.01)
    async for ev in ws:                      # Event(type, data, account_id)
        ...
```

- Methods: `subscribe(account_id, symbols=None, *, candles=None, deals=False, **handlers)`, `unsubscribe`, `place_order`, `close_position`,
  `close_position_by`, `modify_position`, `modify_order`, `cancel_order` (same arguments as the REST handle
  with `account_id` first), `ping`, `close`, `on(event, fn)`. `close_all_positions` is REST only.
  Handlers: the same `on_...` names as the SSE stream, `on_copy` included; a coroutine function is run
  as a task. `symbols` and `candles` take a list, or one value as a str. A replacement `subscribe`
  the server refuses leaves the subscription as it was.
- Live candles and deals as on the SSE stream: `await ws.subscribe(account_id, ["EURUSD"], candles=["M1"],
  deals=True, on_candle=..., on_deal=...)`, or `ws.on("candle", fn)` and `ws.on("deal", fn)`.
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
  `wait_until_connected()`, `set_position_stops(ticket, stop_loss, take_profit)`.
- **On the native client only:** stop-limit orders, trailing stops, close-by, the margin estimate and
  history orders are on `zeta.account(id)`, not on the CCXT class yet.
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
