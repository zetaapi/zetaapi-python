"""Release 0.2.0: what the audit before the release found."""

from __future__ import annotations

import asyncio
import json
import re
from pathlib import Path
from typing import Any, AsyncIterator, Dict, List, Tuple

import httpx
import pytest

import zeta
from zeta import AsyncZeta, Balance, QuotesAnswer, Zeta, ZetaError, ZetaSocket
from zeta import _base as b

from .conftest import ACC, Reply, Script, api_error, ok, order

ROOT = Path(__file__).resolve().parents[1]


def make(replies: List[Reply], **kw: Any) -> Tuple[Zeta, Script]:
    s = Script(replies)
    z = Zeta("zk_test", base_url="https://api.test", transport=httpx.MockTransport(s), retry_base=0.001, retry_max=0.005, **kw)
    return z, s


def amake(replies: List[Reply], **kw: Any) -> Tuple[AsyncZeta, Script]:
    s = Script(replies)
    z = AsyncZeta("zk_test", base_url="https://api.test", transport=httpx.MockTransport(s), retry_base=0.001, retry_max=0.005, **kw)
    return z, s


def read_timeout(req: httpx.Request) -> Any:
    return req.extensions["timeout"]["read"]


CLOSED = {"data": [], "errors": [], "closed": 0, "failed": 0}
INFO = {"asOf": "t", "stale": False, "data": {"balance": 1}}


# ---------- 1. close all waits at least 100 s ----------

def test_close_all_has_its_own_timeout() -> None:
    z, s = make([ok(CLOSED), ok(INFO)])
    z.account(ACC).close_all_positions()
    z.account(ACC).info()
    assert [read_timeout(c) for c in s.calls] == [100.0, 60.0]
    z, s = make([ok(CLOSED)], timeout=150.0)
    z.account(ACC).close_all_positions(side="buy")
    assert read_timeout(s.calls[0]) == 150.0 and s.body(0) == {"side": "buy"}


async def test_close_all_has_its_own_timeout_async() -> None:
    z, s = amake([ok(CLOSED), ok(INFO)], timeout=20.0)
    async with z:
        await z.account(ACC).close_all_positions()
        await z.account(ACC).info()
    assert [read_timeout(c) for c in s.calls] == [100.0, 20.0]


# ---------- 3. one version ----------

def test_version_is_the_same_everywhere() -> None:
    m = re.search(r'^version = "([^"]+)"', (ROOT / "pyproject.toml").read_text(encoding="utf-8"), re.M)
    assert m and m.group(1) == zeta.__version__ == "0.2.0"
    assert b.USER_AGENT == "zeta-sdk-python/0.2.0"


# ---------- 4. a refused stream is not silent ----------

def refused(req: httpx.Request) -> httpx.Response:
    return httpx.Response(403, json={"error": {"code": "account_key", "message": "no"}})


def test_refused_stream_raises_without_on_error() -> None:
    z = Zeta("k", transport=httpx.MockTransport(refused))
    with pytest.raises(ZetaError) as ei:
        for _ in z.account("a").stream(["EURUSD"]):
            pass
    assert (ei.value.status, ei.value.code) == (403, "account_key")
    with pytest.raises(ZetaError):
        z.account("a").stream().run()
    errors: List[Tuple[str, bool]] = []
    z.account("a").stream(on_error=lambda e, r: errors.append((e.code, r))).run()  # told: not raised
    assert errors == [("account_key", False)]


async def test_refused_stream_raises_without_on_error_async() -> None:
    async with AsyncZeta("k", transport=httpx.MockTransport(refused)) as z:
        with pytest.raises(ZetaError) as ei:
            async for _ in z.account("a").stream(["EURUSD"]):
                pass
        assert ei.value.code == "account_key"
        errors: List[Tuple[str, bool]] = []
        await z.account("a").stream(on_error=lambda e, r: errors.append((e.code, r))).run()
        assert errors == [("account_key", False)]


# ---------- 5. types ----------

def test_snapshot_and_info_types() -> None:
    for t in (zeta.InfoSnapshot, zeta.PositionsSnapshot, zeta.OrdersSnapshot):
        assert "NotRequired[bool]" in str(t.__annotations__["incomplete"])
    assert "NotRequired[bool]" in str(zeta.AccountInfo.__annotations__["hedging"])
    z, s = make([ok({**INFO, "incomplete": True})])
    assert z.account(ACC).info().get("incomplete") is True


# ---------- 6. quotes_answer ----------

QUOTE = {"symbol": "EURUSD", "brokerSymbol": "EURUSD", "bid": 1.1, "ask": 1.2, "spread": 10, "time": "t"}


def test_quotes_answer_keeps_missing() -> None:
    z, s = make([ok({"data": [QUOTE], "missing": ["XAUUSD"]}), ok({"data": [QUOTE], "missing": ["XAUUSD"]})])
    acc = z.account(ACC)
    whole: QuotesAnswer = acc.quotes_answer(["EURUSD", "XAUUSD"])
    assert whole == {"data": [QUOTE], "missing": ["XAUUSD"]}
    assert acc.quotes(["EURUSD", "XAUUSD"]) == [QUOTE]  # the list, as before
    assert [c.url.params["symbols"] for c in s.calls] == ["EURUSD,XAUUSD"] * 2
    assert s.calls[0].url.path == f"/v1/accounts/{ACC}/quotes"


async def test_quotes_answer_async() -> None:
    z, s = amake([ok({"data": [QUOTE]})])
    async with z:
        assert await z.account(ACC).quotes_answer("EURUSD") == {"data": [QUOTE]}
    assert s.calls[0].url.params["symbols"] == "EURUSD"


# ---------- 7. balance ----------

BALANCE = {"balanceUsd": 9.42, "low": False, "perAccountHourUsd": 0.01, "awakeAccounts": 3, "hoursLeft": 314.0, "autoTopup": False}


def test_balance() -> None:
    z, s = make([api_error(503, "unavailable"), ok(BALANCE)])
    got: Balance = z.balance()
    assert got == BALANCE and got["hoursLeft"] == 314.0
    assert [(c.method, c.url.path) for c in s.calls] == [("GET", "/v1/balance")] * 2  # a read: sent again
    assert set(Balance.__annotations__) == set(BALANCE)


async def test_balance_async() -> None:
    z, s = amake([ok(BALANCE)])
    async with z:
        assert (await z.balance())["balanceUsd"] == 9.42
    assert s.calls[0].url.path == "/v1/balance"


# ---------- 9. modify_order: price cannot be removed ----------

def test_modify_order_refuses_none_price() -> None:
    z, s = make([ok(order(action="modify_order", status="done"))])
    acc = z.account(ACC)
    for kw in ({"price": None}, {"stop_limit_price": None}):
        with pytest.raises(ZetaError) as ei:
            acc.modify_order(7, **kw)  # type: ignore[arg-type]
        assert ei.value.code == "validation_failed" and list(ei.value.details["fields"]) == list(kw)  # type: ignore[index]
    assert s.calls == []
    acc.modify_order(7, price=1.2, sl=None, tp=None, expiration=None)  # None still removes these
    assert s.body(0) == {"price": 1.2, "sl": None, "tp": None, "expiration": None}


async def test_modify_order_refuses_none_price_async_and_ws() -> None:
    z, s = amake([])
    async with z:
        with pytest.raises(ZetaError) as ei:
            await z.account(ACC).modify_order(7, price=None)  # type: ignore[arg-type]
        assert ei.value.code == "validation_failed"
        ws: ZetaSocket = z.ws()
        with pytest.raises(ZetaError) as ei:
            await ws.modify_order(ACC, 7, stop_limit_price=None)  # type: ignore[arg-type]
        assert ei.value.code == "validation_failed" and ws._task is None  # never connected
    assert s.calls == []


# ---------- 11. async handlers ----------

def sse(name: str, data: Any) -> bytes:
    return f"event: {name}\ndata: {json.dumps(data)}\n\n".encode()


async def test_async_stream_runs_coroutine_handlers() -> None:
    async def body() -> AsyncIterator[bytes]:
        yield sse("tick", {"bid": 1})
        await asyncio.sleep(0.02)  # the first handler's task fails while the stream is still open
        yield sse("tick", {"bid": 2})
        yield sse("copy", {"id": "c1", "type": "opened"})

    def handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=body())

    seen: List[Any] = []
    errors: List[str] = []

    async def on_tick(d: Dict[str, Any]) -> None:
        await asyncio.sleep(0)
        if d["bid"] == 1:
            raise RuntimeError("boom")
        seen.append(d["bid"])

    async def on_copy(d: Dict[str, Any]) -> None:
        seen.append(d["type"])

    async def on_error(e: ZetaError, will_retry: bool) -> None:
        errors.append(f"{e.code}:{e.message}")

    async with AsyncZeta("k", transport=httpx.MockTransport(handler)) as z:
        stream = z.account("a").stream(on_tick=on_tick, on_copy=on_copy, on_event=lambda ev: seen.append(ev.type), on_error=on_error)
        n = 0
        async for _ in stream:
            n += 1
            if n == 3:
                stream.close()
        for _ in range(5):
            await asyncio.sleep(0)
        assert not stream._tasks  # every task was kept until done, then let go
    assert sorted(map(str, seen)) == ["2", "copy", "opened", "tick", "tick"]
    assert errors == ["handler_error:boom"]


def test_sync_stream_on_copy() -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=iter([sse("copy", {"id": "c1", "type": "skipped"})]))

    seen: List[str] = []
    z = Zeta("k", transport=httpx.MockTransport(handler))
    stream = z.account("a").stream(on_copy=lambda d: seen.append(d["type"]))
    for ev in stream:
        stream.close()
    assert seen == ["skipped"] and b.HANDLER_NAMES["copy"] == "on_copy"


# ---------- 12. input handling ----------

def test_empty_tag_filter_is_refused() -> None:
    z, s = make([ok({"data": [], "nextCursor": None})])
    for empty in ([], "", iter([])):
        with pytest.raises(ZetaError) as ei:
            z.accounts.list(tag=empty)
        assert ei.value.code == "validation_failed"
    with pytest.raises(ZetaError):
        list(z.accounts.list_all(tag=[]))
    assert s.calls == []
    z.accounts.list()  # no tag: every account, as before
    assert dict(s.calls[0].url.params) == {}


async def test_empty_tag_filter_is_refused_async() -> None:
    z, s = amake([])
    async with z:
        with pytest.raises(ZetaError) as ei:
            await z.accounts.list(tag=[])
        assert ei.value.code == "validation_failed" and s.calls == []


def test_bulk_add_takes_one_tag_as_str() -> None:
    z, s = make([ok({"data": [], "succeeded": 0, "failed": 0})])
    z.accounts.bulk_add([
        {"login": 1, "password": "a", "server": "S", "tags": "vip"},
        {"login": 2, "password": "b", "server": "S", "tags": ("a", "b"), "external_ref": "u2"},
        {"login": 3, "password": "c", "server": "S", "tags": None},
    ])
    sent = s.body(0)["accounts"]
    assert [a.get("tags") for a in sent] == [["vip"], ["a", "b"], None] and sent[1]["externalRef"] == "u2"


# ---------- 14. exports ----------

def test_exports() -> None:
    names = ["Copy", "AsyncCopy", "CloseAllError", "Side", "OrderType", "HistoryOrderType", "HistoryOrderState", "OrderError",
             "UsageTotals", "RiskAction", "RiskDay", "RiskTarget", "CopiedPosition", "MeTenant", "SideStats", "SymbolStats",
             "DayStats", "Balance", "QuotesAnswer"]
    for n in names:
        assert n in zeta.__all__ and getattr(zeta, n) is not None
    assert len(zeta.__all__) == len(set(zeta.__all__))
    assert isinstance(Zeta("k").copy, zeta.Copy) and isinstance(AsyncZeta("k").copy, zeta.AsyncCopy)


# ---------- 15. revoking is sent again ----------

def test_revoke_is_retried() -> None:
    z, s = make([api_error(503, "unavailable"), ok(None, 204), httpx.ConnectError("x"), ok(None, 204)])
    z.keys.revoke("k1")
    z.connect_links.revoke("l1")
    assert [(c.method, c.url.path) for c in s.calls] == [("DELETE", "/v1/keys/k1")] * 2 + [("DELETE", "/v1/connect-links/l1")] * 2


async def test_revoke_is_retried_async() -> None:
    z, s = amake([api_error(503, "unavailable"), ok(None, 204), api_error(502, "bad_gateway"), ok(None, 204)])
    async with z:
        await z.keys.revoke("k1")
        await z.connect_links.revoke("l1")
    assert len(s.calls) == 4


def test_remove_trailing_stop_is_still_sent_once() -> None:
    z, s = make([api_error(503, "unavailable")])
    with pytest.raises(ZetaError):
        z.account(ACC).remove_trailing_stop(5)
    assert len(s.calls) == 1


# ---------- 2, 8, 13, 15, 16, 18: the README ----------

def test_readme_says_what_the_code_does() -> None:
    text = " ".join((ROOT / "README.md").read_text(encoding="utf-8").split())  # line breaks do not matter
    assert "trade on them and put" not in text and "trade on them and wake them" in text
    assert "`deals()`" not in text.replace("`history.deals()`", "")
    assert "(5-120)" not in text and "20-55 s" not in text
    assert "Every endpoint is" not in text
    assert "on_copy" in text and "quotes_answer" in text and "zeta.balance()" in text
