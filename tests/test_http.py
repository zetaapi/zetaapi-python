from __future__ import annotations

import re
from datetime import date, datetime, timezone
from typing import Any, List, Tuple

import httpx
import pytest

from zeta import UNSET, AsyncZeta, Timeframe, Zeta, ZetaError

from .conftest import ACC, Reply, Script, api_error, ok, order

UUID = re.compile(r"^[0-9a-f-]{36}$")


def make(replies: List[Reply], **kw: Any) -> Tuple[Zeta, Script]:
    s = Script(replies)
    z = Zeta("zk_test", base_url="https://api.test/", transport=httpx.MockTransport(s), retry_base=0.001, retry_max=0.005, **kw)
    return z, s


# ---------- requests ----------

def test_sends_key_and_url() -> None:
    z, s = make([ok({"asOf": "t", "stale": False, "data": {"balance": 1}})])
    assert z.account(ACC).info()["data"]["balance"] == 1
    assert str(s.calls[0].url) == f"https://api.test/v1/accounts/{ACC}/info"
    assert s.header(0, "authorization") == "Bearer zk_test"
    assert s.header(0, "user-agent", ).startswith("zeta-sdk-python/")  # type: ignore[union-attr]


def test_query_strings() -> None:
    z, s = make([
        ok({"data": [{"symbol": "EURUSD"}]}),
        ok({"symbol": "EURUSD", "data": []}),
        ok({"data": [], "truncated": False}),
        ok({"from": "a", "to": "b", "data": [], "totals": {}}),
        ok({"data": []}),
        ok({"trades": 3}),
        ok({"symbol": "EURUSD", "truncated": True, "nextFrom": "2026-12-30T09:00:04.512Z", "data": []}),
    ])
    acc = z.account(ACC)
    assert acc.quotes(["EURUSD", "XAUUSD"])[0]["symbol"] == "EURUSD"
    acc.candles("EURUSD", "M5", limit=10, from_=datetime(2026, 1, 1, tzinfo=timezone.utc))
    acc.history.deals(limit=5)
    z.usage(from_=date(2026, 11, 1), to="2026-11-16")
    acc.symbols()
    assert acc.stats(from_=datetime(2026, 12, 1, tzinfo=timezone.utc))["trades"] == 3
    assert acc.ticks("EURUSD", from_="2026-12-30T09:00:00Z", limit=10)["nextFrom"] == "2026-12-30T09:00:04.512Z"
    q = [c.url.params for c in s.calls]
    assert s.calls[6].url.path.endswith("/ticks") and dict(q[6]) == {"symbol": "EURUSD", "limit": "10", "from": "2026-12-30T09:00:00Z"}
    assert s.calls[5].url.path.endswith("/stats") and dict(q[5]) == {"from": "2026-12-01T00:00:00Z"}
    assert q[0]["symbols"] == "EURUSD,XAUUSD"
    assert dict(q[1]) == {"symbol": "EURUSD", "timeframe": "M5", "limit": "10", "from": "2026-01-01T00:00:00Z"}
    assert dict(q[2]) == {"limit": "5"}
    assert dict(q[3]) == {"from": "2026-11-01", "to": "2026-11-16"}
    assert dict(q[4]) == {}


HISTORY_ORDER = {
    "ticket": 900, "positionId": 800, "positionById": None, "symbol": "EURUSD", "brokerSymbol": "EURUSDm", "type": "buy_limit",
    "state": "filled", "volume": 0.02, "filledVolume": 0.02, "price": 1.1, "stopLimitPrice": None, "sl": None, "tp": 1.12,
    "createdAt": "2026-12-30T09:00:00Z", "doneAt": "2026-12-30T09:05:00Z", "expiration": None, "reason": "expert", "comment": "", "magic": "7",
}


def test_history_orders_and_deals_of_one_position_or_order() -> None:
    z, s = make([
        ok({"data": [HISTORY_ORDER], "truncated": False}),
        ok({"data": [], "truncated": False}),
        ok({"data": [], "truncated": False}),
        ok({"data": [], "truncated": False}),
        ok({"data": [], "truncated": True}),
        api_error(400, "not_supported"),
    ])
    acc = z.account(ACC)
    got = acc.history.orders(from_=datetime(2026, 12, 30, tzinfo=timezone.utc), to="2026-12-31T00:00:00Z", limit=50)
    assert (got["data"][0]["state"], got["data"][0]["positionId"], got["truncated"]) == ("filled", 800, False)
    acc.history.orders(position=800)
    acc.history.orders(order=900)
    acc.history.deals(position=800)
    assert acc.history.deals(order=900, from_=date(2026, 1, 1), limit=1000)["truncated"] is True
    with pytest.raises(ZetaError) as ei:
        acc.history.orders(order=900)
    assert (ei.value.status, ei.value.code) == (400, "not_supported")
    asked = [(c.method, c.url.path.rsplit("/history/", 1)[1], dict(c.url.params)) for c in s.calls]
    assert asked == [
        ("GET", "orders", {"from": "2026-12-30T00:00:00Z", "to": "2026-12-31T00:00:00Z", "limit": "50"}),
        ("GET", "orders", {"position": "800"}),
        ("GET", "orders", {"order": "900"}),
        ("GET", "deals", {"position": "800"}),
        ("GET", "deals", {"order": "900", "from": "2026-01-01T00:00:00Z", "limit": "1000"}),
        ("GET", "orders", {"order": "900"}),
    ]
    assert all(c.url.path.startswith(f"/v1/accounts/{ACC}/history/") for c in s.calls)


def test_every_timeframe_is_sent_as_given() -> None:
    frames = ["M1", "M2", "M3", "M4", "M5", "M6", "M10", "M12", "M15", "M20", "M30", "H1", "H2", "H3", "H4", "H6", "H8", "H12", "D1", "W1", "MN1"]
    assert list(Timeframe.__args__) == frames  # type: ignore[attr-defined]
    z, s = make([ok({"symbol": "EURUSD", "data": []}) for _ in frames])
    acc = z.account(ACC)
    acc.candles("EURUSD", "M2")
    acc.candles("EURUSD", "H12", limit=3)
    assert [dict(c.url.params) for c in s.calls] == [{"symbol": "EURUSD", "timeframe": "M2"}, {"symbol": "EURUSD", "timeframe": "H12", "limit": "3"}]


async def test_async_history_orders_and_deal_filters() -> None:
    s = Script([ok({"data": [HISTORY_ORDER], "truncated": False}), ok({"data": [], "truncated": False}), ok({"symbol": "EURUSD", "data": []})])
    async with AsyncZeta("zk", base_url="https://api.test", transport=httpx.MockTransport(s)) as z:
        acc = z.account(ACC)
        assert (await acc.history.orders(position=800, limit=10))["data"][0]["ticket"] == 900
        await acc.history.deals(order=900)
        await acc.candles("EURUSD", "H6")
    assert (s.calls[0].url.path, dict(s.calls[0].url.params)) == (f"/v1/accounts/{ACC}/history/orders", {"limit": "10", "position": "800"})
    assert (s.calls[1].url.path, dict(s.calls[1].url.params)) == (f"/v1/accounts/{ACC}/history/deals", {"order": "900"})
    assert dict(s.calls[2].url.params) == {"symbol": "EURUSD", "timeframe": "H6"}


MARGIN = {
    "symbol": "EURUSD", "brokerSymbol": "EURUSDm", "side": "buy", "volume": 0.1, "price": 1.1002, "margin": 22.0, "currency": "USD",
    "freeMargin": 100.0, "freeMarginAfter": 78.0, "enough": True,
}
CLOCK = {"time": "2026-11-03T17:00:00.250Z", "brokerTime": "2026-11-03 19:00:00.250", "offsetSeconds": 7200}


def test_margin_and_server_time() -> None:
    z, s = make([
        ok(MARGIN),
        ok({**MARGIN, "side": "sell", "volume": 5, "price": 1.25, "margin": 625.0, "freeMarginAfter": -525.0, "enough": False}),
        ok(CLOCK),
        api_error(422, "invalid_volume"),
        api_error(409, "no_price"),
        api_error(400, "not_supported"),
    ])
    acc = z.account(ACC)
    got = acc.margin("EURUSD", "buy", 0.1)
    assert (got["margin"], got["price"], got["freeMarginAfter"], got["enough"], got["brokerSymbol"]) == (22.0, 1.1002, 78.0, True, "EURUSDm")
    short = acc.margin("EURUSD", "sell", 5, price=1.25)
    assert (short["price"], short["enough"]) == (1.25, False)
    clock = acc.server_time()
    assert (clock["time"], clock["brokerTime"], clock["offsetSeconds"]) == ("2026-11-03T17:00:00.250Z", "2026-11-03 19:00:00.250", 7200)
    for call, status, code in [
        (lambda: acc.margin("EURUSD", "buy", 0.015), 422, "invalid_volume"),
        (lambda: acc.margin("XAUUSD", "buy", 1), 409, "no_price"),
        (acc.server_time, 400, "not_supported"),
    ]:
        with pytest.raises(ZetaError) as ei:
            call()
        assert (ei.value.status, ei.value.code) == (status, code)
    assert [(c.method, c.url.path, dict(c.url.params)) for c in s.calls] == [
        ("GET", f"/v1/accounts/{ACC}/margin", {"symbol": "EURUSD", "side": "buy", "volume": "0.1"}),
        ("GET", f"/v1/accounts/{ACC}/margin", {"symbol": "EURUSD", "side": "sell", "volume": "5", "price": "1.25"}),
        ("GET", f"/v1/accounts/{ACC}/server-time", {}),
        ("GET", f"/v1/accounts/{ACC}/margin", {"symbol": "EURUSD", "side": "buy", "volume": "0.015"}),
        ("GET", f"/v1/accounts/{ACC}/margin", {"symbol": "XAUUSD", "side": "buy", "volume": "1"}),
        ("GET", f"/v1/accounts/{ACC}/server-time", {}),
    ]


async def test_async_margin_and_server_time() -> None:
    s = Script([ok(MARGIN), ok(CLOCK), api_error(400, "not_supported")])
    async with AsyncZeta("zk", base_url="https://api.test", transport=httpx.MockTransport(s)) as z:
        acc = z.account(ACC)
        assert (await acc.margin("EURUSD", "buy", 0.1, price=1.1002))["freeMarginAfter"] == 78.0
        assert (await acc.server_time())["offsetSeconds"] == 7200
        with pytest.raises(ZetaError) as ei:
            await acc.margin("EURUSD", "sell", 0.1)
        assert (ei.value.status, ei.value.code) == (400, "not_supported")
    assert [(c.url.path, dict(c.url.params)) for c in s.calls] == [
        (f"/v1/accounts/{ACC}/margin", {"symbol": "EURUSD", "side": "buy", "volume": "0.1", "price": "1.1002"}),
        (f"/v1/accounts/{ACC}/server-time", {}),
        (f"/v1/accounts/{ACC}/margin", {"symbol": "EURUSD", "side": "sell", "volume": "0.1"}),
    ]


def test_delete_204() -> None:
    z, s = make([{"status": 204}])
    assert z.accounts.delete(ACC) is None
    assert s.calls[0].method == "DELETE"


# ---------- errors ----------

def test_error_mapping() -> None:
    z, _ = make([api_error(409, "account_not_connected", details={"status": "waking"})])
    with pytest.raises(ZetaError) as ei:
        z.account(ACC).positions()
    e = ei.value
    assert (e.status, e.code, e.message, e.request_id, e.details) == (409, "account_not_connected", "msg account_not_connected", "req-1", {"status": "waking"})
    assert not e.retryable


def test_non_json_error() -> None:
    z = Zeta("k", transport=httpx.MockTransport(lambda r: httpx.Response(404, content=b"<html>")))
    with pytest.raises(ZetaError) as ei:
        z.accounts.get(ACC)
    assert (ei.value.status, ei.value.code) == (404, "not_found")


def test_rejected_order_record() -> None:
    rec = order(status="rejected", error={"code": "invalid_stops", "message": "Invalid stops"})
    z, s = make([api_error(422, "invalid_stops", details={"order": rec})])
    with pytest.raises(ZetaError) as ei:
        z.account(ACC).place_order("EURUSD", "buy", 0.01, sl=2.0)
    assert ei.value.order is not None and ei.value.order["status"] == "rejected"
    assert ei.value.idempotency_key == s.header(0, "idempotency-key")
    assert len(s.calls) == 1


# ---------- retries ----------

def test_get_retries_transient() -> None:
    z, s = make([
        api_error(503, "snapshot_pending"),
        httpx.ConnectError("refused"),
        {**api_error(429, "busy"), "headers": {"Retry-After": "0"}},
        httpx.ReadTimeout("slow"),
        ok({"id": ACC, "status": "connected"}),
    ], max_retries=4)
    assert z.accounts.get(ACC)["status"] == "connected"
    assert len(s.calls) == 5


def test_gives_up_after_max_retries() -> None:
    z, s = make([api_error(503, "unavailable")] * 3, max_retries=2)
    with pytest.raises(ZetaError) as ei:
        z.accounts.get(ACC)
    assert ei.value.code == "unavailable"
    assert len(s.calls) == 3


def test_no_retry_on_4xx() -> None:
    z, s = make([api_error(404, "not_found")])
    with pytest.raises(ZetaError):
        z.accounts.get(ACC)
    assert len(s.calls) == 1


def test_create_never_retried() -> None:
    z, s = make([api_error(503, "unavailable")])
    with pytest.raises(ZetaError):
        z.accounts.create(1, "p", "S")
    z2, s2 = make([httpx.ConnectError("x")])
    with pytest.raises(ZetaError) as ei:
        z2.accounts.create(1, "p", "S")
    assert (ei.value.status, ei.value.code) == (0, "network_error")
    assert len(s.calls) == len(s2.calls) == 1


# ---------- trading ----------

def test_trade_key_generated_and_reused() -> None:
    z, s = make([httpx.ConnectError("down"), api_error(502, "broker_error"), api_error(429, "rate_limited"), ok(order(), 201)])
    o = z.account(ACC).place_order("EURUSD", "buy", 0.01)
    assert o["position"] == 123
    keys = {s.header(i, "idempotency-key") for i in range(4)}
    assert len(keys) == 1 and UUID.match(keys.pop() or "")
    assert s.body(0) == {"symbol": "EURUSD", "side": "buy", "type": "market", "volume": 0.01}
    assert s.header(0, "content-type") == "application/json"


def test_new_key_per_trade() -> None:
    z, s = make([ok(order(), 201), ok(order(), 201)])
    acc = z.account(ACC)
    acc.place_order("EURUSD", "buy", 0.01)
    acc.place_order("EURUSD", "buy", 0.01)
    assert s.header(0, "idempotency-key") != s.header(1, "idempotency-key")


def test_given_key_and_local_checks() -> None:
    z, s = make([ok(order(), 201)])
    acc = z.account(ACC)
    acc.close_position(123, idempotency_key="my-key-0001")
    assert s.header(0, "idempotency-key") == "my-key-0001"
    assert s.calls[0].url.path.endswith("/positions/123/close")
    assert s.body(0) == {}
    with pytest.raises(ZetaError) as e1:
        acc.close_position(123, idempotency_key="bad key")
    assert e1.value.code == "invalid_idempotency_key"
    with pytest.raises(ZetaError) as e2:
        acc.close_position(-1)
    assert e2.value.code == "validation_failed"
    assert len(s.calls) == 1


def test_recorded_rejection_not_retried() -> None:
    z, s = make([api_error(429, "busy", details={"order": order(status="rejected")})])
    with pytest.raises(ZetaError) as ei:
        z.account(ACC).place_order("EURUSD", "buy", 0.01)
    assert ei.value.code == "busy"
    assert len(s.calls) == 1


def test_key_reused_not_retried() -> None:
    z, s = make([api_error(409, "idempotency_key_reused")])
    with pytest.raises(ZetaError) as ei:
        z.account(ACC).place_order("EURUSD", "buy", 0.01, idempotency_key="k-12345678")
    assert ei.value.idempotency_key == "k-12345678"
    assert len(s.calls) == 1


def test_202_unknown() -> None:
    z, s = make([ok(order(status="unknown"), 202)])
    o = z.account(ACC).place_order("EURUSD", "sell", 0.02, type="limit", price=1.2, expiration=datetime(2027, 1, 1))
    assert o["status"] == "unknown"
    assert s.body(0)["expiration"] == "2027-01-01T00:00:00Z"
    assert len(s.calls) == 1


def test_adjust_stops_is_sent_only_when_asked() -> None:
    z, s = make([ok(order(status="done", stopsAdjusted=True))] * 4)
    acc = z.account(ACC)
    assert acc.modify_position(5, sl=1.1, adjust_stops=True)["stopsAdjusted"] is True
    acc.modify_order(6, tp=1.3, adjust_stops=True)
    acc.place_order("EURUSD", "buy", 0.01, sl=1.1, adjust_stops=True)
    acc.place_order("EURUSD", "buy", 0.01, sl=1.1)
    assert s.body(0) == {"sl": 1.1, "adjustStops": True}
    assert s.body(1) == {"tp": 1.3, "adjustStops": True}
    assert s.body(2)["adjustStops"] is True and "adjustStops" not in s.body(3)


def test_stop_limit_and_stops_as_a_distance() -> None:
    z, s = make([ok(order(status="placed", stopLimitPrice=1.0990, sl=1.0940, tp=1.1090), 201), ok(order(status="done")), ok(order(status="done")),
                 ok(order(), 201)])
    acc = z.account(ACC)
    o = acc.place_order("EURUSD", "buy", 0.01, type="stop_limit", price=1.1000, stop_limit_price=1.0990,
                        sl=50, sl_units="pips", tp=100, tp_units="points")
    assert (o["stopLimitPrice"], o["sl"]) == (1.0990, 1.0940)
    acc.modify_order(6, stop_limit_price=1.0985, sl=25, sl_units="money")
    acc.modify_position(5, sl=1, sl_units="balance_percent", tp=None)
    acc.place_order("EURUSD", "buy", 0.01, sl=1.09)
    assert s.body(0) == {"symbol": "EURUSD", "side": "buy", "type": "stop_limit", "volume": 0.01, "price": 1.1, "stopLimitPrice": 1.099,
                         "sl": 50, "tp": 100, "slUnits": "pips", "tpUnits": "points"}
    assert s.body(1) == {"stopLimitPrice": 1.0985, "sl": 25, "slUnits": "money"}
    assert s.body(2) == {"sl": 1, "tp": None, "slUnits": "balance_percent"}
    # Nothing new is sent unless asked for.
    assert s.body(3) == {"symbol": "EURUSD", "side": "buy", "type": "market", "volume": 0.01, "sl": 1.09}


def test_close_position_by() -> None:
    z, s = make([httpx.ConnectError("down"), ok(order(action="close_by", filledVolume=0.01, remainingVolume=0.02), 201)])
    acc = z.account(ACC)
    o = acc.close_position_by(123, 456)
    assert (o["action"], o["remainingVolume"]) == ("close_by", 0.02)
    assert (s.calls[1].method, s.calls[1].url.path, s.body(1)) == ("POST", f"/v1/accounts/{ACC}/positions/123/close-by", {"by": 456})
    assert s.header(0, "idempotency-key") == s.header(1, "idempotency-key") and UUID.match(s.header(0, "idempotency-key") or "")
    for bad in (0, -5, True, "456"):
        with pytest.raises(ZetaError) as ei:
            acc.close_position_by(123, bad)  # type: ignore[arg-type]
        assert ei.value.code == "validation_failed"
    assert len(s.calls) == 2


def test_close_all_positions() -> None:
    answer = {"data": [order(action="close"), order(id="o2", action="close", status="rejected", error={"code": "market_closed", "message": "Market closed"})],
              "closed": 1, "failed": 1}
    z, s = make([api_error(503, "snapshot_pending"), ok(answer), ok({"data": [], "closed": 0, "failed": 0})])
    acc = z.account(ACC)
    r = acc.close_all_positions()
    assert (r["closed"], r["failed"], [o["status"] for o in r["data"]]) == (1, 1, ["filled", "rejected"])
    assert (s.calls[0].method, s.calls[0].url.path, s.body(0)) == ("POST", f"/v1/accounts/{ACC}/positions/close", {})
    # The retry after the 503 carries the same key.
    assert s.header(0, "idempotency-key") == s.header(1, "idempotency-key") and UUID.match(s.header(0, "idempotency-key") or "")
    assert acc.close_all_positions(symbol="EURUSD", side="buy", comment="flat", idempotency_key="flat-0001")["closed"] == 0
    assert s.body(2) == {"symbol": "EURUSD", "side": "buy", "comment": "flat"}
    assert s.header(2, "idempotency-key") == "flat-0001"


def test_modify_unset_vs_none_and_other_calls() -> None:
    z, s = make([ok(order(status="done"))] * 4)
    acc = z.account(ACC)
    acc.modify_position(5, sl=1.1, tp=None)
    acc.modify_order(6, price=1.3)
    acc.cancel_order(7)
    acc.get_order("o1")
    assert [f"{c.method} {c.url.path}" for c in s.calls] == [
        f"PATCH /v1/accounts/{ACC}/positions/5", f"PATCH /v1/accounts/{ACC}/orders/6",
        f"DELETE /v1/accounts/{ACC}/orders/7", f"GET /v1/accounts/{ACC}/orders/o1",
    ]
    assert s.body(0) == {"sl": 1.1, "tp": None}
    assert s.body(1) == {"price": 1.3}
    assert s.body(2) is None
    assert all(s.header(i, "idempotency-key") for i in range(3))
    assert s.header(3, "idempotency-key") is None
    assert repr(UNSET) == "UNSET"


def test_unanswered_trade_reports_key() -> None:
    z, _ = make([httpx.ConnectError("x"), httpx.ConnectError("x")], max_retries=1)
    with pytest.raises(ZetaError) as ei:
        z.account(ACC).place_order("EURUSD", "buy", 0.01)
    assert ei.value.code == "network_error"
    assert UUID.match(ei.value.idempotency_key or "")


# ---------- accounts ----------

def test_wait_until_connected() -> None:
    z, s = make([ok({"id": ACC, "status": "provisioning"}), ok({"id": ACC, "status": "connecting"}), ok({"id": ACC, "status": "connected"})])
    seen: List[str] = []
    a = z.accounts.wait_until_connected(ACC, interval=0.001, on_status=lambda x: seen.append(x["status"]))
    assert a["status"] == "connected"
    assert seen == ["provisioning", "connecting", "connected"]


def test_wait_until_connected_failures() -> None:
    z, _ = make([ok({"id": ACC, "status": "auth_failed"})])
    with pytest.raises(ZetaError, match="auth_failed"):
        z.accounts.wait_until_connected(ACC)
    z, _ = make([ok({"id": ACC, "status": "stopped", "statusReason": "broker_not_supported"})])
    with pytest.raises(ZetaError) as ei:
        z.account(ACC).wait_until_connected()
    assert ei.value.code == "account_stopped"
    z, _ = make([ok({"id": ACC, "status": "provisioning"})] * 100)
    with pytest.raises(ZetaError) as ei:
        z.accounts.wait_until_connected(ACC, timeout=0.02, interval=0.005)
    assert ei.value.code == "timeout"


def test_list_all_and_create_body() -> None:
    z, s = make([ok({"data": [{"id": "a"}], "nextCursor": "c1"}), ok({"data": [{"id": "b"}], "nextCursor": None}),
                 ok({"id": ACC}, 201), ok({"id": ACC})])
    assert [a["id"] for a in z.accounts.list_all(limit=1)] == ["a", "b"]
    assert s.calls[1].url.params["cursor"] == "c1"
    z.accounts.create(123, "pw", "Exness-MT5Trial9", platform="mt4", external_ref="me-1")
    assert s.body(2) == {"login": 123, "password": "pw", "server": "Exness-MT5Trial9", "platform": "mt4", "externalRef": "me-1"}
    z.accounts.update_credentials(ACC, "pw2")
    assert s.calls[3].method == "PATCH" and s.body(3) == {"password": "pw2"}


def test_risk_rules() -> None:
    risk = {"accountId": ACC, "rules": {"action": "close_all"}, "state": {"breached": False, "dailyLoss": {"remaining": 3750}}}
    z, s = make([ok(risk), ok(risk), ok(risk), {"status": 204, "body": None}])
    acc = z.account(ACC)
    assert acc.risk()["state"]["dailyLoss"]["remaining"] == 3750  # type: ignore[index]
    assert (s.calls[0].method, s.calls[0].url.path) == ("GET", f"/v1/accounts/{ACC}/risk")
    acc.set_risk(daily_loss={"percent": 5}, max_drawdown={"amount": 4000, "mode": "trailing"}, day_starts_at=0, action="close_all")
    assert (s.calls[1].method, s.calls[1].url.path) == ("PUT", f"/v1/accounts/{ACC}/risk")
    # Only what was given is sent (0 is a value); the server fills in the defaults.
    assert s.body(1) == {"dailyLoss": {"percent": 5}, "maxDrawdown": {"amount": 4000, "mode": "trailing"}, "dayStartsAt": 0, "action": "close_all"}
    assert acc.reset_risk()["accountId"] == ACC
    assert (s.calls[2].method, s.calls[2].url.path) == ("POST", f"/v1/accounts/{ACC}/risk/reset")
    assert acc.delete_risk() is None  # type: ignore[func-returns-value]
    assert (s.calls[3].method, s.calls[3].url.path) == ("DELETE", f"/v1/accounts/{ACC}/risk")


async def test_async_risk_rules() -> None:
    s = Script([ok({"accountId": ACC, "rules": None, "state": None}), ok({"accountId": ACC}), ok({"accountId": ACC}), {"status": 204, "body": None}])
    async with AsyncZeta("zk", base_url="https://api.test", transport=httpx.MockTransport(s)) as z:
        acc = z.account(ACC)
        assert (await acc.risk())["rules"] is None
        await acc.set_risk(profit_target={"percent": 8}, time_zone="Europe/Prague")
        await acc.reset_risk()
        await acc.delete_risk()
    assert [c.method for c in s.calls] == ["GET", "PUT", "POST", "DELETE"]
    assert s.body(1) == {"profitTarget": {"percent": 8}, "timeZone": "Europe/Prague"}


TRAIL = {"accountId": ACC, "ticket": 77, "symbol": "EURUSD", "brokerSymbol": "EURUSDm", "side": "buy", "distance": 200, "units": "points",
         "activateAfter": 0, "step": 20, "active": True, "bestPrice": 1.1, "stopLoss": None, "moves": 0, "lastMoveAt": None, "lastError": None}


def test_trailing_stop() -> None:
    z, s = make([ok(TRAIL), ok(TRAIL), ok(TRAIL), ok({"data": [TRAIL]}), {"status": 204, "body": None}])
    acc = z.account(ACC)
    path = f"/v1/accounts/{ACC}/positions/77/trailing-stop"
    assert acc.set_trailing_stop(77, 200)["step"] == 20
    assert (s.calls[0].method, s.calls[0].url.path) == ("PUT", path)
    # Only what was given is sent (0 is a value); the server fills in the defaults. No Idempotency-Key: it is not a trade.
    assert s.body(0) == {"distance": 200}
    assert s.header(0, "idempotency-key") is None
    acc.set_trailing_stop(77, 20, units="pips", activate_after=0, step=2.5)
    assert s.body(1) == {"distance": 20, "units": "pips", "activateAfter": 0, "step": 2.5}
    assert acc.trailing_stop(77)["bestPrice"] == 1.1
    assert (s.calls[2].method, s.calls[2].url.path) == ("GET", path)
    assert [t["ticket"] for t in acc.trailing_stops()] == [77]
    assert (s.calls[3].method, s.calls[3].url.path) == ("GET", f"/v1/accounts/{ACC}/trailing-stops")
    assert acc.remove_trailing_stop(77) is None  # type: ignore[func-returns-value]
    assert (s.calls[4].method, s.calls[4].url.path) == ("DELETE", path)


def test_trailing_stop_errors_and_retries() -> None:
    # Setting replaces, so a lost answer is sent again; removing is sent once.
    z, s = make([api_error(503, "host_unavailable"), ok(TRAIL), api_error(503, "host_unavailable"), api_error(404, "not_found"),
                 api_error(409, "too_many_trailing_stops")])
    acc = z.account(ACC)
    assert acc.set_trailing_stop(77, 200)["ticket"] == 77
    assert len(s.calls) == 2
    with pytest.raises(ZetaError) as ei:
        acc.remove_trailing_stop(77)
    assert ei.value.status == 503 and len(s.calls) == 3
    with pytest.raises(ZetaError) as ei:
        acc.trailing_stop(77)
    assert (ei.value.status, ei.value.code) == (404, "not_found")
    with pytest.raises(ZetaError) as ei:
        acc.set_trailing_stop(78, 200)
    assert ei.value.code == "too_many_trailing_stops"
    # A ticket that is not a positive whole number never reaches the network.
    with pytest.raises(ZetaError) as ei:
        acc.set_trailing_stop(0, 200)
    assert ei.value.code == "validation_failed" and len(s.calls) == 5


async def test_async_trailing_stop() -> None:
    s = Script([ok(TRAIL), ok(TRAIL), ok({"data": [TRAIL]}), {"status": 204, "body": None}])
    async with AsyncZeta("zk", base_url="https://api.test", transport=httpx.MockTransport(s)) as z:
        acc = z.account(ACC)
        assert (await acc.set_trailing_stop(77, 0.002, units="price", activate_after=0.001))["side"] == "buy"
        assert (await acc.trailing_stop(77))["active"] is True
        assert len(await acc.trailing_stops()) == 1
        await acc.remove_trailing_stop(77)
    assert [(c.method, c.url.path.rsplit("/", 1)[-1]) for c in s.calls] == [
        ("PUT", "trailing-stop"), ("GET", "trailing-stop"), ("GET", "trailing-stops"), ("DELETE", "trailing-stop")]
    assert s.body(0) == {"distance": 0.002, "units": "price", "activateAfter": 0.001}


def test_read_only_account_bodies() -> None:
    z, s = make([ok({"id": ACC}, 201), ok({"id": ACC})])
    z.accounts.create(123, "investor-pw", "Exness-MT5Trial9", read_only=True)
    assert s.body(0) == {"login": 123, "password": "investor-pw", "server": "Exness-MT5Trial9", "readOnly": True}
    z.accounts.update_credentials(ACC, "master-pw", read_only=False)
    assert s.body(1) == {"password": "master-pw", "readOnly": False}


def test_sleep_and_idle_timeout() -> None:
    z, s = make([ok({"id": ACC, "status": "sleeping", "statusReason": "manual"}), ok({"id": ACC, "sleepAfterMinutes": 5}),
                 ok({"id": ACC, "sleepAfterMinutes": None}), ok({"sleepAfterMinutes": 120}), ok({"sleepAfterMinutes": 10}),
                 ok({"id": ACC, "status": "sleeping"}), ok({"id": ACC}, 201)])
    assert z.accounts.sleep(ACC)["status"] == "sleeping"
    assert (s.calls[0].method, s.calls[0].url.path) == ("POST", f"/v1/accounts/{ACC}/sleep")
    z.accounts.update(ACC, sleep_after_minutes=5)
    assert (s.calls[1].method, s.calls[1].url.path, s.body(1)) == ("PATCH", f"/v1/accounts/{ACC}", {"sleepAfterMinutes": 5})
    z.accounts.update(ACC, sleep_after_minutes=None)
    assert s.body(2) == {"sleepAfterMinutes": None}
    assert z.settings()["sleepAfterMinutes"] == 120 and s.calls[3].url.path == "/v1/settings"
    z.update_settings(sleep_after_minutes=10)
    assert (s.calls[4].method, s.body(4)) == ("PATCH", {"sleepAfterMinutes": 10})
    assert z.account(ACC).sleep()["status"] == "sleeping"
    z.accounts.create(123, "pw", "Exness-MT5Trial9", sleep_after_minutes=15)
    assert s.body(6) == {"login": 123, "password": "pw", "server": "Exness-MT5Trial9", "sleepAfterMinutes": 15}


def test_copy_links() -> None:
    link = {"id": "L1", "sourceAccountId": "A", "targetAccountId": "B", "status": "active"}
    z, s = make([ok(link, 201), ok({"data": [link]}), ok({**link, "positions": []}), ok({**link, "status": "paused"}),
                 ok({"data": [{"id": "E1", "type": "opened"}]}), {"status": 204}])
    assert z.copy.create("A", "B", sizing={"mode": "multiplier", "value": 0.5}, symbol_map={"XAUUSD": "GOLD"}, reverse=True)["id"] == "L1"
    assert (s.calls[0].method, s.calls[0].url.path) == ("POST", "/v1/copy/links")
    assert s.body(0) == {"sourceAccountId": "A", "targetAccountId": "B", "sizing": {"mode": "multiplier", "value": 0.5},
                         "symbolMap": {"XAUUSD": "GOLD"}, "reverse": True}
    assert len(z.copy.list()) == 1
    assert z.copy.get("L1")["positions"] == []
    assert z.copy.update("L1", status="paused", symbols=None)["status"] == "paused"
    assert (s.calls[3].method, s.calls[3].url.path, s.body(3)) == ("PATCH", "/v1/copy/links/L1", {"symbols": None, "status": "paused"})
    assert z.copy.events("L1", limit=5)[0]["type"] == "opened"
    assert (s.calls[4].url.path, s.calls[4].url.query) == ("/v1/copy/links/L1/events", b"limit=5")
    z.copy.delete("L1")
    assert (s.calls[5].method, s.calls[5].url.path) == ("DELETE", "/v1/copy/links/L1")


KEY_VIEW = {"id": "K1", "name": "customer 42", "prefix": "zk_Ab12Cd34E", "scope": "full", "accountIds": [ACC],
            "expiresAt": "2027-01-02T11:00:00.000Z", "createdAt": "2027-01-02T10:00:00.000Z", "lastUsedAt": None, "revokedAt": None}


def test_keys_limited_to_accounts() -> None:
    z, s = make([ok({**KEY_VIEW, "key": "zk_full_key"}, 201), ok({**KEY_VIEW, "scope": "read_only", "key": "zk_other"}, 201),
                 ok({"data": [KEY_VIEW]}), ok({"data": []}), {"status": 204}])
    made = z.keys.create("customer 42", [ACC], expires_in_minutes=60)
    assert made == {**KEY_VIEW, "key": "zk_full_key"} and made["key"] == "zk_full_key"
    assert (s.calls[0].method, s.calls[0].url.path) == ("POST", "/v1/keys")
    assert s.body(0) == {"name": "customer 42", "accountIds": [ACC], "expiresInMinutes": 60}
    ro = z.keys.create(name="viewer", account_ids=[ACC], scope="read_only", expires_at=datetime(2027, 1, 3, tzinfo=timezone.utc))
    assert ro["scope"] == "read_only"
    assert s.body(1) == {"name": "viewer", "accountIds": [ACC], "scope": "read_only", "expiresAt": "2027-01-03T00:00:00Z"}
    listed = z.keys.list(account_id=ACC)
    assert listed == [KEY_VIEW] and listed[0]["accountIds"] == [ACC]
    assert (s.calls[2].method, s.calls[2].url.path, dict(s.calls[2].url.params)) == ("GET", "/v1/keys", {"accountId": ACC})
    assert z.keys.list() == []
    assert s.calls[3].url.query == b""
    assert z.keys.revoke("K1") is None  # type: ignore[func-returns-value]
    assert (s.calls[4].method, s.calls[4].url.path, s.calls[4].content) == ("DELETE", "/v1/keys/K1", b"")


def test_keys_create_not_retried_string_expiry_and_me() -> None:
    z, s = make([api_error(503, "unavailable"), ok({**KEY_VIEW, "key": "zk_x"}, 201)])
    with pytest.raises(ZetaError) as ei:
        z.keys.create("n", [ACC])
    assert ei.value.status == 503 and len(s.calls) == 1
    assert s.body(0) == {"name": "n", "accountIds": [ACC]}
    z.keys.create("n", ACC, expires_at="2027-01-03T00:00:00Z")
    assert s.body(1) == {"name": "n", "accountIds": [ACC], "expiresAt": "2027-01-03T00:00:00Z"}
    api_key = {"id": "K1", "prefix": "zk_Ab12Cd34E", "scope": "full", "accountIds": [ACC], "expiresAt": "2027-01-02T11:00:00.000Z"}
    z, s = make([ok({"tenant": {"id": "T1", "name": "Acme"}, "apiKey": api_key})])
    me = z.me()
    assert me["apiKey"] is not None
    assert me["apiKey"]["accountIds"] == [ACC] and me["apiKey"]["expiresAt"] == "2027-01-02T11:00:00.000Z"


def test_account_key_error() -> None:
    z, s = make([api_error(403, "account_key"), api_error(403, "account_key")])
    with pytest.raises(ZetaError) as ei:
        z.keys.create("n", [ACC])
    assert (ei.value.status, ei.value.code, ei.value.retryable) == (403, "account_key", False)
    with pytest.raises(ZetaError) as ei:
        z.usage()
    assert ei.value.code == "account_key" and len(s.calls) == 2  # a refusal is never retried


async def test_async_keys() -> None:
    s = Script([ok({**KEY_VIEW, "key": "zk_full_key"}, 201), ok({"data": [KEY_VIEW]}), {"status": 204}, api_error(403, "account_key")])
    async with AsyncZeta("zk_test", base_url="https://api.test", transport=httpx.MockTransport(s), retry_base=0.001, retry_max=0.005) as z:
        made = await z.keys.create("customer 42", [ACC], expires_in_minutes=60)
        assert made["key"] == "zk_full_key" and made["accountIds"] == [ACC]
        assert (s.calls[0].method, s.calls[0].url.path, s.body(0)) == ("POST", "/v1/keys", {"name": "customer 42", "accountIds": [ACC], "expiresInMinutes": 60})
        assert await z.keys.list(account_id=ACC) == [KEY_VIEW]
        assert (s.calls[1].url.path, dict(s.calls[1].url.params)) == ("/v1/keys", {"accountId": ACC})
        assert await z.keys.revoke("K1") is None  # type: ignore[func-returns-value]
        assert (s.calls[2].method, s.calls[2].url.path) == ("DELETE", "/v1/keys/K1")
        with pytest.raises(ZetaError) as ei:
            await z.keys.list()
        assert (ei.value.status, ei.value.code) == (403, "account_key")


LINK_VIEW = {"id": "L1", "status": "open", "purpose": "add", "accountId": None, "platform": "mt5", "server": None, "login": None,
             "readOnly": False, "externalRef": "customer-8812", "tags": [], "returnUrl": "https://app.example.com/connected",
             "attempts": 0, "lastError": None, "createdAt": "2027-01-02T10:00:00.000Z", "expiresAt": "2027-01-09T10:00:00.000Z",
             "connectedAt": None}
LINK_URL = "https://zetaapi.cloud/connect#t=zl_x"


def test_connect_links() -> None:
    z, s = make([ok({**LINK_VIEW, "url": LINK_URL}, 201), ok({**LINK_VIEW, "url": LINK_URL}, 201), ok({**LINK_VIEW, "url": LINK_URL}, 201),
                 ok({"data": [LINK_VIEW], "nextCursor": "L0"}), ok({"data": [], "nextCursor": None}),
                 ok({**LINK_VIEW, "status": "connected", "accountId": ACC}), {"status": 204}])
    made = z.connect_links.create(external_ref="customer-8812", return_url="https://app.example.com/connected")
    assert made == {**LINK_VIEW, "url": LINK_URL} and made["url"] == LINK_URL
    assert (s.calls[0].method, s.calls[0].url.path) == ("POST", "/v1/connect-links")
    assert s.body(0) == {"externalRef": "customer-8812", "returnUrl": "https://app.example.com/connected"}
    z.connect_links.create()
    assert s.body(1) == {}
    z.connect_links.create(platform="mt4", server="Exness-Real", login=12345, read_only=True, tags=iter(["vip"]), expires_in_minutes=60)
    assert s.body(2) == {"platform": "mt4", "server": "Exness-Real", "login": 12345, "readOnly": True, "tags": ["vip"], "expiresInMinutes": 60}
    page = z.connect_links.list(limit=1, cursor="L2")
    assert page["data"] == [LINK_VIEW] and page["nextCursor"] == "L0"
    assert (s.calls[3].method, s.calls[3].url.path, dict(s.calls[3].url.params)) == ("GET", "/v1/connect-links", {"limit": "1", "cursor": "L2"})
    assert z.connect_links.list() == {"data": [], "nextCursor": None}
    assert s.calls[4].url.query == b""
    got = z.connect_links.get("L1")
    assert (got["status"], got["accountId"]) == ("connected", ACC)
    assert (s.calls[5].method, s.calls[5].url.path) == ("GET", "/v1/connect-links/L1")
    assert z.connect_links.revoke("L1") is None  # type: ignore[func-returns-value]
    assert (s.calls[6].method, s.calls[6].url.path, s.calls[6].content) == ("DELETE", "/v1/connect-links/L1", b"")


def test_connect_links_create_not_retried_new_password_and_wait() -> None:
    z, s = make([api_error(503, "unavailable"), ok({**LINK_VIEW, "url": LINK_URL}, 201)])
    with pytest.raises(ZetaError) as ei:
        z.connect_links.create(account_id=ACC, tags="vip")
    assert ei.value.status == 503 and len(s.calls) == 1
    assert s.body(0) == {"accountId": ACC, "tags": ["vip"]}
    z, s = make([ok({**LINK_VIEW}), ok({**LINK_VIEW, "status": "connecting", "accountId": ACC}),
                 ok({**LINK_VIEW, "status": "connected", "accountId": ACC})])
    done = z.connect_links.wait_until_done("L1", interval=0.001)
    assert (done["status"], done["accountId"]) == ("connected", ACC) and len(s.calls) == 3
    for status in ("refused", "used_up", "expired", "revoked"):
        z, s = make([ok({**LINK_VIEW, "status": status, "lastError": "account_exists"})])
        assert z.connect_links.wait_until_done("L1")["status"] == status
    z, _ = make([ok(LINK_VIEW)] * 100)
    with pytest.raises(ZetaError) as ei:
        z.connect_links.wait_until_done("L1", timeout=0.02, interval=0.005)
    assert ei.value.code == "timeout" and (ei.value.details or {})["link"]["status"] == "open"


async def test_async_connect_links() -> None:
    s = Script([ok({**LINK_VIEW, "url": LINK_URL}, 201), ok({"data": [LINK_VIEW], "nextCursor": None}), ok(LINK_VIEW),
                ok({**LINK_VIEW, "status": "connected", "accountId": ACC}), {"status": 204}, ok(LINK_VIEW), api_error(403, "account_key")])
    async with AsyncZeta("zk_test", base_url="https://api.test", transport=httpx.MockTransport(s), retry_base=0.001, retry_max=0.005) as z:
        made = await z.connect_links.create(external_ref="customer-8812", read_only=False)
        assert made["url"] == LINK_URL
        assert (s.calls[0].method, s.calls[0].url.path, s.body(0)) == ("POST", "/v1/connect-links", {"externalRef": "customer-8812", "readOnly": False})
        assert (await z.connect_links.list(limit=5))["data"] == [LINK_VIEW]
        assert (s.calls[1].url.path, dict(s.calls[1].url.params)) == ("/v1/connect-links", {"limit": "5"})
        done = await z.connect_links.wait_until_done("L1", interval=0.001)
        assert (done["status"], done["accountId"]) == ("connected", ACC)
        assert [c.url.path for c in s.calls[2:4]] == ["/v1/connect-links/L1"] * 2
        assert await z.connect_links.revoke("L1") is None  # type: ignore[func-returns-value]
        assert (s.calls[4].method, s.calls[4].url.path) == ("DELETE", "/v1/connect-links/L1")
        with pytest.raises(ZetaError) as ei:
            await z.connect_links.wait_until_done("L1", timeout=0, interval=0.001)
        assert ei.value.code == "timeout"
        with pytest.raises(ZetaError) as ei:
            await z.connect_links.get("L1")
        assert (ei.value.status, ei.value.code) == (403, "account_key")


def test_requires_key() -> None:
    with pytest.raises(ZetaError):
        Zeta("")


# ---------- async client ----------

async def test_async_retry_and_trade() -> None:
    s = Script([httpx.ConnectError("x"), api_error(503, "unavailable"), ok(order(), 201), ok({"id": ACC, "status": "connected"})])
    async with AsyncZeta("zk", base_url="https://api.test", transport=httpx.MockTransport(s), retry_base=0.001) as z:
        o = await z.account(ACC).place_order("EURUSD", "buy", 0.01)
        assert o["status"] == "filled"
        assert len({s.header(i, "idempotency-key") for i in range(3)}) == 1
        assert (await z.accounts.wait_until_connected(ACC))["status"] == "connected"


async def test_async_new_trading_calls() -> None:
    s = Script([ok(order(status="placed"), 201), ok(order(status="done")), ok(order(status="done")), ok(order(action="close_by"), 201),
                ok({"data": [order(action="close")], "closed": 1, "failed": 0})])
    async with AsyncZeta("zk", base_url="https://api.test", transport=httpx.MockTransport(s)) as z:
        acc = z.account(ACC)
        await acc.place_order("EURUSD", "sell", 0.01, type="stop_limit", price=1.09, stop_limit_price=1.091, tp=30, tp_units="pips")
        await acc.modify_order(6, stop_limit_price=1.092, tp=0.005, tp_units="distance")
        await acc.modify_position(5, sl=200, sl_units="points")
        assert (await acc.close_position_by(5, 9))["action"] == "close_by"
        assert (await acc.close_all_positions(symbol="EURUSD"))["closed"] == 1
    assert s.body(0) == {"symbol": "EURUSD", "side": "sell", "type": "stop_limit", "volume": 0.01, "price": 1.09, "stopLimitPrice": 1.091,
                         "tp": 30, "tpUnits": "pips"}
    assert s.body(1) == {"stopLimitPrice": 1.092, "tp": 0.005, "tpUnits": "distance"}
    assert s.body(2) == {"sl": 200, "slUnits": "points"}
    assert (s.calls[3].url.path, s.body(3)) == (f"/v1/accounts/{ACC}/positions/5/close-by", {"by": 9})
    assert (s.calls[4].url.path, s.body(4)) == (f"/v1/accounts/{ACC}/positions/close", {"symbol": "EURUSD"})
    assert all(s.header(i, "idempotency-key") for i in range(5))


async def test_async_errors_and_never_retry() -> None:
    s = Script([api_error(503, "unavailable"), api_error(422, "market_closed", details={"order": order(status="rejected")})])
    async with AsyncZeta("zk", transport=httpx.MockTransport(s), retry_base=0.001) as z:
        with pytest.raises(ZetaError) as e1:
            await z.accounts.create(1, "p", "S")
        assert e1.value.status == 503
        with pytest.raises(ZetaError) as e2:
            await z.account(ACC).place_order("EURUSD", "buy", 0.01)
        assert e2.value.code == "market_closed" and e2.value.order is not None
    assert len(s.calls) == 2


async def test_async_list_all() -> None:
    s = Script([ok({"data": [{"id": "a"}], "nextCursor": "c"}), ok({"data": [{"id": "b"}], "nextCursor": None})])
    async with AsyncZeta("zk", transport=httpx.MockTransport(s)) as z:
        assert [a["id"] async for a in z.accounts.list_all()] == ["a", "b"]


# ---------- tags, wake and many accounts at once ----------

BULK_ADDED = {"data": [{"index": 0, "id": ACC, "ok": True, "account": {"id": ACC, "status": "provisioning", "tags": ["cohort:2027-01"]}},
                       {"index": 1, "id": None, "ok": False, "error": {"code": "account_exists", "message": "msg", "details": {"accountId": "x"}}}],
              "succeeded": 1, "failed": 1}


def test_tags_create_update_list() -> None:
    z, s = make([ok({"id": ACC, "tags": ["vip", "cohort:2027-01"]}, 201), ok({"id": ACC, "tags": ["vip"]}), ok({"id": ACC, "tags": []}),
                 ok({"id": ACC, "tags": ["a"], "sleepAfterMinutes": 5}), ok({"data": [{"id": ACC, "tags": ["vip"]}], "nextCursor": None}),
                 ok({"data": [], "nextCursor": None}), ok({"data": [{"id": "a"}], "nextCursor": "c1"}), ok({"data": [], "nextCursor": None})])
    made = z.accounts.create(123, "pw", "Exness-MT5Trial9", tags=["vip", "cohort:2027-01"])
    assert made["tags"] == ["vip", "cohort:2027-01"]
    assert s.body(0) == {"login": 123, "password": "pw", "server": "Exness-MT5Trial9", "tags": ["vip", "cohort:2027-01"]}
    assert z.accounts.update(ACC, tags=["vip"])["tags"] == ["vip"]
    assert (s.calls[1].method, s.calls[1].url.path, s.body(1)) == ("PATCH", f"/v1/accounts/{ACC}", {"tags": ["vip"]})
    assert z.accounts.set_tags(ACC, [])["tags"] == []
    assert (s.calls[2].method, s.calls[2].url.path, s.body(2)) == ("PATCH", f"/v1/accounts/{ACC}", {"tags": []})
    z.accounts.update(ACC, sleep_after_minutes=5, tags=("a",))
    assert s.body(3) == {"sleepAfterMinutes": 5, "tags": ["a"]}
    assert z.accounts.list(tag="vip", status="sleeping", limit=10)["data"][0]["tags"] == ["vip"]
    assert dict(s.calls[4].url.params) == {"limit": "10", "tag": "vip", "status": "sleeping"}
    z.accounts.list(tag=["vip", "cohort:2027-01"])
    assert dict(s.calls[5].url.params) == {"tag": "vip,cohort:2027-01"}
    assert [a["id"] for a in z.accounts.list_all(tag=iter(["a", "b"]), status="connected")] == ["a"]
    assert dict(s.calls[6].url.params) == {"tag": "a,b", "status": "connected"}
    assert dict(s.calls[7].url.params) == {"tag": "a,b", "status": "connected", "cursor": "c1"}


def test_wake() -> None:
    waking = {"id": ACC, "status": "provisioning", "statusReason": "waking"}
    z, s = make([api_error(503, "unavailable"), ok(waking), ok({"id": ACC, "status": "connected"})])
    assert z.accounts.wake(ACC) == waking and len(s.calls) == 2  # retried like sleep
    assert (s.calls[1].method, s.calls[1].url.path, s.body(1)) == ("POST", f"/v1/accounts/{ACC}/wake", {})
    assert z.account(ACC).wake()["status"] == "connected"
    assert s.calls[2].url.path == f"/v1/accounts/{ACC}/wake"


def test_bulk_add_failures_are_data_and_never_sent_twice() -> None:
    z, s = make([ok(BULK_ADDED)])
    res = z.accounts.bulk_add([
        {"login": 1, "password": "a", "server": "S-1", "tags": ["cohort:2027-01"]},
        {"login": 2, "password": "b", "server": "S-1", "platform": "mt4", "external_ref": "u2", "read_only": True,
         "sleep_after_minutes": 15, "tags": ["cohort:2027-01"]},
        {"login": 3, "password": "c", "server": "S-1", "externalRef": "u3", "platform": None},
    ])
    assert res == BULK_ADDED and (res["succeeded"], res["failed"]) == (1, 1)
    assert res["data"][0]["account"]["tags"] == ["cohort:2027-01"] and res["data"][1]["error"]["code"] == "account_exists"
    assert (s.calls[0].method, s.calls[0].url.path) == ("POST", "/v1/bulk/accounts")
    assert s.body(0) == {"accounts": [
        {"login": 1, "password": "a", "server": "S-1", "tags": ["cohort:2027-01"]},
        {"login": 2, "password": "b", "server": "S-1", "platform": "mt4", "externalRef": "u2", "readOnly": True,
         "sleepAfterMinutes": 15, "tags": ["cohort:2027-01"]},
        {"login": 3, "password": "c", "server": "S-1", "externalRef": "u3"},
    ]}
    for first in (api_error(503, "unavailable"), httpx.ConnectError("x")):
        z, s = make([first, ok(BULK_ADDED)])
        with pytest.raises(ZetaError):
            z.accounts.bulk_add([{"login": 1, "password": "a", "server": "S-1"}])
        assert len(s.calls) == 1


def test_bulk_wake_and_sleep() -> None:
    def one(status: str) -> Any:
        return {"id": ACC, "ok": True, "account": {"id": ACC, "status": status}}

    z, s = make([ok({"data": [one("provisioning")], "succeeded": 1, "failed": 0}),
                 ok({"data": [one("sleeping")], "succeeded": 1, "failed": 0, "nextCursor": "c1"}),
                 ok({"data": [{"id": ACC, "ok": False, "error": {"code": "order_in_progress", "message": "m"}}], "succeeded": 0, "failed": 1, "nextCursor": None}),
                 api_error(503, "unavailable"), ok({"data": [], "succeeded": 0, "failed": 0, "nextCursor": None}),
                 ok({"data": [], "succeeded": 0, "failed": 0})])
    assert z.accounts.bulk_wake(account_ids=[ACC])["succeeded"] == 1
    assert (s.calls[0].method, s.calls[0].url.path, s.body(0)) == ("POST", "/v1/bulk/accounts/wake", {"accountIds": [ACC]})
    seen: List[bool] = []
    cursor = None
    while True:
        page = z.accounts.bulk_sleep(tag="vip", cursor=cursor)
        seen += [r["ok"] for r in page["data"]]
        cursor = page.get("nextCursor")
        if not cursor:
            break
    assert seen == [True, False]
    assert (s.calls[1].url.path, s.body(1)) == ("/v1/bulk/accounts/sleep", {"tag": "vip"})
    assert s.body(2) == {"tag": "vip", "cursor": "c1"}
    assert z.accounts.bulk_wake(tag="vip")["data"] == [] and len(s.calls) == 5  # a 503 on wake or sleep is sent again
    z.accounts.bulk_sleep(account_ids=ACC)
    assert s.body(5) == {"accountIds": [ACC]}


async def test_async_tags_wake_and_bulk() -> None:
    s = Script([ok({"id": ACC, "tags": ["vip"]}, 201), ok({"id": ACC, "tags": ["a"]}), ok({"id": ACC, "tags": []}),
                ok({"data": [], "nextCursor": None}), ok({"data": [{"id": "a"}], "nextCursor": None}),
                ok({"id": ACC, "status": "provisioning", "statusReason": "waking"}), ok({"id": ACC, "status": "connected"}),
                ok(BULK_ADDED), ok({"data": [], "succeeded": 0, "failed": 0}), ok({"data": [], "succeeded": 0, "failed": 0, "nextCursor": "c1"}),
                api_error(503, "unavailable")])
    async with AsyncZeta("zk_test", base_url="https://api.test", transport=httpx.MockTransport(s), retry_base=0.001, retry_max=0.005) as z:
        assert (await z.accounts.create(123, "pw", "S-1", tags=["vip"]))["tags"] == ["vip"]
        assert s.body(0) == {"login": 123, "password": "pw", "server": "S-1", "tags": ["vip"]}
        await z.accounts.update(ACC, sleep_after_minutes=None, tags=["a"])
        assert (s.calls[1].method, s.calls[1].url.path, s.body(1)) == ("PATCH", f"/v1/accounts/{ACC}", {"sleepAfterMinutes": None, "tags": ["a"]})
        assert (await z.accounts.set_tags(ACC, []))["tags"] == []
        assert s.body(2) == {"tags": []}
        await z.accounts.list(tag=["a", "b"], status="sleeping")
        assert dict(s.calls[3].url.params) == {"tag": "a,b", "status": "sleeping"}
        assert [a["id"] async for a in z.accounts.list_all(tag="vip")] == ["a"]
        assert dict(s.calls[4].url.params) == {"tag": "vip"}
        assert (await z.accounts.wake(ACC))["statusReason"] == "waking"
        assert (s.calls[5].method, s.calls[5].url.path, s.body(5)) == ("POST", f"/v1/accounts/{ACC}/wake", {})
        assert (await z.account(ACC).wake())["status"] == "connected"
        res = await z.accounts.bulk_add([{"login": 1, "password": "a", "server": "S-1", "external_ref": "u1"}])
        assert res["failed"] == 1 and res["data"][1]["id"] is None
        assert (s.calls[7].url.path, s.body(7)) == ("/v1/bulk/accounts", {"accounts": [{"login": 1, "password": "a", "server": "S-1", "externalRef": "u1"}]})
        await z.accounts.bulk_wake(account_ids=[ACC])
        assert (s.calls[8].url.path, s.body(8)) == ("/v1/bulk/accounts/wake", {"accountIds": [ACC]})
        assert (await z.accounts.bulk_sleep(tag="vip", cursor="c0"))["nextCursor"] == "c1"
        assert (s.calls[9].url.path, s.body(9)) == ("/v1/bulk/accounts/sleep", {"tag": "vip", "cursor": "c0"})
        with pytest.raises(ZetaError):
            await z.accounts.bulk_add([{"login": 1, "password": "a", "server": "S-1"}])
    assert len(s.calls) == 11
