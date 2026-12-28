from __future__ import annotations

import re
from datetime import date, datetime, timezone
from typing import Any, List, Tuple

import httpx
import pytest

from zeta import UNSET, AsyncZeta, Zeta, ZetaError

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
    ])
    acc = z.account(ACC)
    assert acc.quotes(["EURUSD", "XAUUSD"])[0]["symbol"] == "EURUSD"
    acc.candles("EURUSD", "M5", limit=10, from_=datetime(2026, 1, 1, tzinfo=timezone.utc))
    acc.history.deals(limit=5)
    z.usage(from_=date(2026, 11, 1), to="2026-11-16")
    acc.symbols()
    assert acc.stats(from_=datetime(2026, 12, 1, tzinfo=timezone.utc))["trades"] == 3
    q = [c.url.params for c in s.calls]
    assert s.calls[5].url.path.endswith("/stats") and dict(q[5]) == {"from": "2026-12-01T00:00:00Z"}
    assert q[0]["symbols"] == "EURUSD,XAUUSD"
    assert dict(q[1]) == {"symbol": "EURUSD", "timeframe": "M5", "limit": "10", "from": "2026-01-01T00:00:00Z"}
    assert dict(q[2]) == {"limit": "5"}
    assert dict(q[3]) == {"from": "2026-11-01", "to": "2026-11-16"}
    assert dict(q[4]) == {}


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
