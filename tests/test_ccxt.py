from __future__ import annotations

import json
from typing import Any, Dict, List

import pytest

ccxt = pytest.importorskip("ccxt")

from zeta.ccxt import register, zeta  # noqa: E402

from .conftest import ACC  # noqa: E402

SYMBOLS = {"data": [
    {"symbol": "EURUSD", "brokerSymbol": "EURUSDm", "description": "Euro vs US Dollar", "digits": 5, "point": 0.00001,
     "contractSize": 100000, "volumeMin": 0.01, "volumeMax": 200, "volumeStep": 0.01, "stopsLevel": 0, "tradable": True,
     "currencyBase": "EUR", "currencyProfit": "USD"},
    {"symbol": "US30", "brokerSymbol": "US30m", "description": "US Wall Street 30 Index", "digits": 1, "point": 0.1,
     "contractSize": 1, "volumeMin": 0.05, "volumeMax": 500, "volumeStep": 0.01, "stopsLevel": 0, "tradable": True,
     "currencyBase": "USD", "currencyProfit": "USD"},
]}
FILLED = {"id": "0b6f5f0e-6d0f-4d0c-a4c5-3f3a5f0f7a11", "action": "place", "status": "filled", "symbol": "EURUSD", "side": "buy",
          "type": "market", "volume": 0.01, "position": 123, "order": 123, "fillPrice": 1.10566, "filledVolume": 0.01,
          "sl": 1.095, "tp": None, "clientRef": "sig-1", "createdAt": "2026-12-27T00:32:20.120Z", "updatedAt": "2026-12-27T00:32:20.611Z"}


class Fake:
    """Answers the exchange's HTTP calls from a list and records them."""

    def __init__(self, replies: List[Any]) -> None:
        self.replies = list(replies)
        self.calls: List[Dict[str, Any]] = []

    def __call__(self, url: str, method: str = "GET", headers: Any = None, body: Any = None) -> Any:
        self.calls.append({"url": url, "method": method, "headers": headers or {}, "body": json.loads(body) if body else None})
        reply = self.replies.pop(0)
        if isinstance(reply, tuple):  # (http status, error body): what CCXT does with an error answer
            status, payload = reply
            ex.handle_errors(status, "", url, method, {}, json.dumps(payload), payload, headers, body)
        return reply


ex: Any = None


def make(replies: List[Any], **config: Any) -> Fake:
    global ex
    ex = zeta({"apiKey": "zk_test", "uid": ACC, "enableRateLimit": False, **config})
    fake = Fake(replies)
    ex.fetch = fake
    return fake


def test_markets_are_swap_contracts_in_lots() -> None:
    make([SYMBOLS])
    markets = ex.load_markets()
    eur = markets["EUR/USD:USD"]
    assert eur["id"] == "EURUSD" and eur["swap"] and eur["contractSize"] == 100000
    assert eur["precision"] == {"amount": 0.01, "price": 0.00001, "cost": None, "base": None, "quote": None} or eur["precision"]["amount"] == 0.01
    assert "US30/USD:USD" in markets  # an index is named by the instrument, not by its currency
    assert ex.market("EURUSD")["symbol"] == "EUR/USD:USD"  # the MetaTrader name works too


def test_create_order_sends_lots_stops_and_an_idempotency_key() -> None:
    fake = make([SYMBOLS, FILLED])
    order = ex.create_order("EUR/USD:USD", "market", "buy", 0.01, None, {"stopLoss": {"triggerPrice": 1.095}, "clientOrderId": "sig-1"})
    call = fake.calls[1]
    assert call["method"] == "POST" and call["url"] == f"https://zetaapi.cloud/v1/accounts/{ACC}/orders"
    assert call["body"] == {"symbol": "EURUSD", "side": "buy", "type": "market", "volume": 0.01, "sl": 1.095, "clientRef": "sig-1"}
    assert call["headers"]["Authorization"] == "Bearer zk_test" and len(call["headers"]["Idempotency-Key"]) >= 8
    assert order["id"] == "123" and order["status"] == "closed" and order["filled"] == 0.01 and order["average"] == 1.10566
    assert order["clientOrderId"] == "sig-1" and order["stopLossPrice"] == 1.095


def test_a_market_order_with_a_trigger_price_is_a_stop_order() -> None:
    fake = make([SYMBOLS, {**FILLED, "status": "placed", "type": "stop", "price": 1.2, "fillPrice": None, "filledVolume": 0}])
    order = ex.create_order("EURUSD", "market", "buy", 0.01, None, {"triggerPrice": 1.2, "idempotencyKey": "my-key-0001"})
    assert fake.calls[1]["body"]["type"] == "stop" and fake.calls[1]["body"]["price"] == 1.2
    assert fake.calls[1]["headers"]["Idempotency-Key"] == "my-key-0001"
    assert order["status"] == "open" and order["type"] == "market" and order["triggerPrice"] == 1.2


def test_a_limit_order_with_a_trigger_price_is_refused_not_placed_as_a_plain_limit() -> None:
    import ccxt

    fake = make([SYMBOLS])
    with pytest.raises(ccxt.NotSupported):
        ex.create_order("EUR/USD:USD", "limit", "buy", 0.01, 1.1, {"triggerPrice": 1.2})
    assert len(fake.calls) == 1  # only the symbol list, no order was sent


def test_pending_orders_and_cancel() -> None:
    pending = {"ticket": 77, "symbol": "EURUSD", "type": "sell_limit", "volume": 0.02, "price": 1.2, "sl": None, "tp": 1.1,
               "createdAt": "2026-12-27T00:36:11.000Z", "expiration": None}
    fake = make([SYMBOLS, {"data": [pending]}, {"id": "x-1", "action": "cancel", "status": "done", "symbol": "EURUSD"}])
    (order,) = ex.fetch_open_orders("EUR/USD:USD")
    assert (order["id"], order["side"], order["type"], order["price"], order["status"]) == ("77", "sell", "limit", 1.2, "open")
    cancelled = ex.cancel_order("77", "EUR/USD:USD")
    assert fake.calls[2]["method"] == "DELETE" and fake.calls[2]["url"].endswith("/orders/77")
    assert cancelled["id"] == "77" and cancelled["status"] == "canceled"


def test_ticker_balance_and_candles() -> None:
    make([
        SYMBOLS,
        {"data": [{"symbol": "EURUSD", "brokerSymbol": "EURUSDm", "bid": 1.0702, "ask": 1.0707, "spread": 50, "time": "2026-12-24T21:58:58.126Z"}]},
        {"asOf": "2026-12-27T00:14:02.766Z", "stale": False, "data": {"balance": 500, "equity": 492.64, "margin": 10, "freeMargin": 482.64, "leverage": 2000, "currency": "USD"}},
        {"data": [{"time": "2026-12-27T00:00:00.000Z", "open": 1, "high": 2, "low": 0.5, "close": 1.5, "tickVolume": 395, "spread": 6, "volume": 0}]},
    ])
    ticker = ex.fetch_ticker("EUR/USD:USD")
    assert (ticker["bid"], ticker["ask"], ticker["symbol"]) == (1.0702, 1.0707, "EUR/USD:USD")
    balance = ex.fetch_balance()
    assert balance["USD"] == {"free": 482.64, "used": 10.0, "total": 492.64}
    assert ex.fetch_ohlcv("EUR/USD:USD", "5m", limit=1) == [[1798329600000, 1.0, 2.0, 0.5, 1.5, 395.0]]


def test_close_position_picks_the_only_one_and_reports_the_side() -> None:
    position = {"ticket": 55, "symbol": "EURUSD", "side": "buy", "volume": 0.01, "openPrice": 1.1, "currentPrice": 1.2, "sl": None, "tp": None,
                "profit": 1.0, "swap": 0, "openTime": "2026-12-27T00:32:20.000Z"}
    fake = make([SYMBOLS, {"data": [position]}, {"id": "c-1", "action": "close", "status": "filled", "symbol": "EURUSD", "volume": 0.01,
                                              "position": 55, "order": 56, "fillPrice": 1.2, "filledVolume": 0.01}])
    order = ex.close_position("EUR/USD:USD")
    assert fake.calls[2]["url"].endswith("/positions/55/close") and "Idempotency-Key" in fake.calls[2]["headers"]
    assert order["side"] == "sell" and order["status"] == "closed"


@pytest.mark.parametrize("status,code,error", [
    (401, "unauthorized", "AuthenticationError"), (403, "read_only_key", "PermissionDenied"), (404, "symbol_not_found", "BadSymbol"),
    (422, "insufficient_margin", "InsufficientFunds"), (422, "market_closed", "MarketClosed"), (422, "something_new", "InvalidOrder"),
    (429, "rate_limited", "RateLimitExceeded"), (409, "account_not_connected", "ExchangeNotAvailable"), (504, "broker_timeout", "RequestTimeout"),
])
def test_errors_are_ccxt_errors(status: int, code: str, error: str) -> None:
    make([SYMBOLS, (status, {"error": {"code": code, "message": "m", "requestId": "r"}})])
    with pytest.raises(getattr(ccxt, error)):
        ex.fetch_ticker("EUR/USD:USD")


def test_one_account_is_picked_by_itself_and_several_need_a_choice() -> None:
    fake = make([{"data": [{"id": ACC, "platform": "mt5"}]}, SYMBOLS], uid=None)
    ex.load_markets()
    assert fake.calls[1]["url"].endswith(f"/v1/accounts/{ACC}/symbols")
    make([{"data": [{"id": "a"}, {"id": "b"}]}], uid=None)
    with pytest.raises(ccxt.ArgumentsRequired):
        ex.load_markets()


def _row(symbol: str, broker: str, base: str, profit: str, tradable: bool = True, size: float = 100000) -> Dict[str, Any]:
    return {"symbol": symbol, "brokerSymbol": broker, "digits": 5, "point": 0.00001, "contractSize": size, "volumeMin": 0.01,
            "volumeMax": 100, "volumeStep": 0.01, "tradable": tradable, "currencyBase": base, "currencyProfit": profit}


def test_one_market_per_instrument_when_a_broker_lists_it_several_times() -> None:
    make([{"data": [_row("EURUSD", "EURUSD", "EUR", "USD", tradable=False, size=1000), _row("EURUSD", "EURUSDm", "EUR", "USD"),
                    _row("GBPUSD", "GBPUSDm", "GBP", "USD"), _row("DOGEUSD", "DOGEUSDm", "USD", "USD")]}])
    markets = ex.load_markets()
    assert markets["EUR/USD:USD"]["info"]["brokerSymbol"] == "EURUSDm" and markets["EUR/USD:USD"]["contractSize"] == 100000
    assert all(len(found) == 1 for found in ex.markets_by_id.values())
    assert "DOGE/USD:USD" in markets  # a pair the broker describes without its base currency


def _deal(i: int, **over: Any) -> Dict[str, Any]:
    return {"ticket": 1000 + i, "order": 5000 + i, "symbol": "EURUSD", "type": "buy", "entry": "in", "volume": 0.01, "price": 1.1,
            "commission": -0.07, "fee": 0, "time": f"2026-12-26T00:{i // 60:02d}:{i % 60:02d}.000Z", **over}


def test_trades_from_since_are_the_first_ones_and_page_back() -> None:
    newest = [_deal(i) for i in range(1000, 2000)]
    older = [_deal(i) for i in range(0, 1000)]
    fake = make([SYMBOLS, {"data": newest, "truncated": True}, {"data": older, "truncated": False}])
    trades = ex.fetch_my_trades("EUR/USD:USD", 1798243200000, 100)
    assert [trades[0]["id"], trades[-1]["id"], len(trades)] == ["1000", "1099", 100] and len(fake.calls) == 3
    assert trades[0]["fee"]["cost"] == 0.07


def test_fetch_order_on_mt4_counts_the_opening_row_only() -> None:
    rows = [_deal(1, order=777), _deal(2, order=777, type="sell", entry="out", price=1.2)]
    make([SYMBOLS, {"data": []}, {"data": rows, "truncated": False}])
    order = ex.fetch_order("777", "EUR/USD:USD")
    assert order["filled"] == 0.01 and order["average"] == 1.1 and order["side"] == "buy"


def test_statuses_say_what_happened() -> None:
    make([SYMBOLS])
    ex.load_markets()
    base = {"id": "u-1", "symbol": "EURUSD", "volume": 0.01}
    assert ex.parse_order({**base, "action": "modify_order", "status": "done"})["status"] == "open"
    assert ex.parse_order({**base, "action": "cancel", "status": "done"})["status"] == "canceled"
    assert ex.parse_order({**base, "action": "place", "status": "unknown"})["status"] == "open"
    assert ex.parse_order({**base, "action": "place", "status": "partially_filled"})["status"] == "closed"


def test_close_all_gives_every_close_its_own_key() -> None:
    position = {"symbol": "EURUSD", "volume": 0.01, "openPrice": 1.1, "currentPrice": 1.1, "profit": 0}
    closed = {"action": "close", "status": "filled", "symbol": "EURUSD", "volume": 0.01, "fillPrice": 1.1, "filledVolume": 0.01}
    fake = make([SYMBOLS, {"data": [{**position, "ticket": 1, "side": "buy"}, {**position, "ticket": 2, "side": "sell"}]},
                 {**closed, "id": "c-1", "position": 1}, {**closed, "id": "c-2", "position": 2}])
    ex.close_all_positions({"idempotencyKey": "abc12345"})
    keys = [call["headers"]["Idempotency-Key"] for call in fake.calls[2:]]
    assert len(set(keys)) == 2 and "abc12345" not in keys


def test_register_puts_zeta_into_ccxt() -> None:
    register()
    assert "zeta" in ccxt.exchanges and getattr(ccxt, "zeta") is zeta
    import ccxt.async_support as async_ccxt

    assert async_ccxt.zeta({"apiKey": "k"}).id == "zeta"
