from __future__ import annotations

import asyncio
import json
import re
from typing import Any, AsyncIterator, Awaitable, Callable, Dict, List, Optional, Tuple

import pytest
from http import HTTPStatus

from websockets.asyncio.server import ServerConnection, serve
from websockets.exceptions import ConnectionClosed
from websockets.http11 import Request, Response

from zeta import AsyncZeta, ZetaError, ZetaSocket

UUID = re.compile(r"^[0-9a-f-]{36}$")
Msg = Dict[str, Any]


class Conn:
    def __init__(self, ws: ServerConnection) -> None:
        self.ws = ws
        self.auth: Optional[str] = ws.request.headers.get("Authorization") if ws.request else None
        self.msgs: List[Msg] = []

    async def reply(self, m: Msg, data: Any, **extra: Any) -> None:
        await self.ws.send(json.dumps({"type": "result", "id": m.get("id"), "ok": True, "data": data, **extra}))

    async def fail(self, m: Msg, error: Msg) -> None:
        await self.ws.send(json.dumps({"type": "result", "id": m.get("id"), "ok": False, "error": error}))


OnMsg = Callable[[Conn, Msg, List[Conn]], Awaitable[None]]


class FakeZeta:
    """A small fake of the Zeta WebSocket API."""

    def __init__(self, on_msg: OnMsg) -> None:
        self.on_msg = on_msg
        self.conns: List[Conn] = []
        self.base = ""

    async def handler(self, ws: ServerConnection) -> None:
        c = Conn(ws)
        self.conns.append(c)
        if c.auth:
            await ws.send(json.dumps({"type": "ready"}))
        try:
            await self.serve(c)
        except ConnectionClosed:
            pass

    @staticmethod
    def process_request(connection: ServerConnection, request: Request) -> Optional[Response]:
        # Like Zeta: a wrong key in the header is refused at the upgrade (HTTP 401).
        auth = request.headers.get("Authorization")
        if auth is not None and auth != "Bearer zk_good":
            return connection.respond(HTTPStatus.UNAUTHORIZED, "Unauthorized\n")
        return None

    async def serve(self, c: Conn) -> None:
        ws = c.ws
        async for raw in ws:
            m = json.loads(raw)
            c.msgs.append(m)
            if m.get("op") == "auth":
                if m.get("key") == "zk_good":
                    await c.reply(m, {"authenticated": True})
                else:
                    await c.fail(m, {"code": "unauthorized", "message": "bad"})
                    await ws.close(4401, "unauthorized")
                continue
            if m.get("op") == "ping":
                await c.reply(m, {"pong": True})
                continue
            await self.on_msg(c, m, self.conns)


@pytest.fixture
async def server() -> AsyncIterator[Callable[[OnMsg], Awaitable[FakeZeta]]]:
    servers: List[Any] = []

    async def start(on_msg: OnMsg) -> FakeZeta:
        fake = FakeZeta(on_msg)
        srv = await serve(fake.handler, "127.0.0.1", 0, process_request=fake.process_request)
        servers.append(srv)
        port = list(srv.sockets)[0].getsockname()[1]
        fake.base = f"http://127.0.0.1:{port}"
        return fake

    yield start
    for s in servers:
        s.close()
        await s.wait_closed()


def socket(fake: FakeZeta, key: str = "zk_good", **kw: Any) -> ZetaSocket:
    return AsyncZeta(key, base_url=fake.base).ws(**kw)  # type: ignore[no-any-return]


async def nothing(c: Conn, m: Msg, conns: List[Conn]) -> None:
    return None


async def test_header_auth_and_out_of_order_answers(server: Any) -> None:
    held: List[Tuple[Conn, Msg]] = []

    async def on_msg(c: Conn, m: Msg, conns: List[Conn]) -> None:
        if m["op"] == "order":
            held.append((c, m))
            if len(held) == 2:
                for cc, mm in reversed(held):
                    await cc.reply(mm, {"id": f"ord-{mm['symbol']}", "status": "filled"}, status=201)

    fake = await server(on_msg)
    async with socket(fake) as ws:
        a, b = await asyncio.gather(
            ws.place_order("acc", "EURUSD", "buy", 0.01),
            ws.place_order("acc", "XAUUSD", "sell", 0.02, idempotency_key="key-00000001"),
        )
    assert (a["id"], b["id"]) == ("ord-EURUSD", "ord-XAUUSD")
    assert fake.conns[0].auth == "Bearer zk_good"
    orders = [m for m in fake.conns[0].msgs if m["op"] == "order"]
    first = next(m for m in orders if m["symbol"] == "EURUSD")
    assert {k: first[k] for k in ("accountId", "side", "type", "volume")} == {"accountId": "acc", "side": "buy", "type": "market", "volume": 0.01}
    assert UUID.match(first["idempotencyKey"])
    assert next(m for m in orders if m["symbol"] == "XAUUSD")["idempotencyKey"] == "key-00000001"


async def test_message_auth(server: Any) -> None:
    async def on_msg(c: Conn, m: Msg, conns: List[Conn]) -> None:
        if m["op"] == "subscribe":
            await c.reply(m, {"accountId": m["accountId"], "symbols": m.get("symbols", [])})

    fake = await server(on_msg)
    async with socket(fake, auth="message") as ws:
        r = await ws.subscribe("acc", ["EURUSD"])
    assert r == {"accountId": "acc", "symbols": ["EURUSD"]}
    assert fake.conns[0].auth is None
    assert fake.conns[0].msgs[0]["op"] == "auth" and fake.conns[0].msgs[0]["key"] == "zk_good"


async def test_events_iteration_listeners_and_handlers(server: Any) -> None:
    async def on_msg(c: Conn, m: Msg, conns: List[Conn]) -> None:
        if m["op"] == "subscribe":
            await c.reply(m, {"accountId": m["accountId"]})
            await c.ws.send(json.dumps({"type": "status", "accountId": m["accountId"], "data": {"status": "connected", "statusReason": None}}))
            await c.ws.send(json.dumps({"type": "tick", "accountId": m["accountId"], "data": {"symbol": "EURUSD", "bid": 1.1, "ask": 1.2}}))

    fake = await server(on_msg)
    heard: List[str] = []
    mine: List[float] = []
    async with socket(fake) as ws:
        ws.on("tick", lambda d, acc: heard.append(f"{acc}:{d['symbol']}"))
        await ws.subscribe("A", ["EURUSD"], on_tick=lambda d: mine.append(d["bid"]))
        got = []
        async for e in ws:
            got.append((e.type, e.account_id))
            if e.type == "tick":
                break
    assert got == [("status", "A"), ("tick", "A")]
    assert heard == ["A:EURUSD"] and mine == [1.1]


async def test_error_results(server: Any) -> None:
    async def on_msg(c: Conn, m: Msg, conns: List[Conn]) -> None:
        await c.fail(m, {"code": "invalid_stops", "message": "Invalid stops", "status": 422, "details": {"order": {"id": "o", "status": "rejected"}}})

    fake = await server(on_msg)
    async with socket(fake) as ws:
        with pytest.raises(ZetaError) as ei:
            await ws.place_order("acc", "EURUSD", "buy", 0.01)
    e = ei.value
    assert (e.status, e.code, e.message) == (422, "invalid_stops", "Invalid stops")
    assert e.order == {"id": "o", "status": "rejected"}
    assert UUID.match(e.idempotency_key or "")


async def test_close_by_stop_limit_and_stop_units(server: Any) -> None:
    async def on_msg(c: Conn, m: Msg, conns: List[Conn]) -> None:
        await c.reply(m, {"id": "ord-1", "action": "close_by" if m["op"] == "closeBy" else "place", "status": "filled"}, status=201)

    fake = await server(on_msg)
    async with socket(fake) as ws:
        o = await ws.close_position_by("acc", 11, 22, idempotency_key="key-00000002")
        await ws.place_order("acc", "EURUSD", "buy", 0.01, type="stop_limit", price=1.1, stop_limit_price=1.099, sl=50, sl_units="pips")
        await ws.modify_order("acc", 33, stop_limit_price=1.098, tp=20, tp_units="money")
        await ws.modify_position("acc", 44, sl=1, sl_units="balance_percent")
        with pytest.raises(ZetaError) as ei:
            await ws.close_position_by("acc", 11, 0)
    assert o["action"] == "close_by" and ei.value.code == "validation_failed"
    sent = [{k: v for k, v in m.items() if k != "id"} for m in fake.conns[0].msgs]
    assert sent[0] == {"op": "closeBy", "accountId": "acc", "ticket": 11, "by": 22, "idempotencyKey": "key-00000002"}
    assert {k: sent[1][k] for k in ("op", "type", "price", "stopLimitPrice", "sl", "slUnits")} == {
        "op": "order", "type": "stop_limit", "price": 1.1, "stopLimitPrice": 1.099, "sl": 50, "slUnits": "pips"}
    assert {k: v for k, v in sent[2].items() if k != "idempotencyKey"} == {
        "op": "modifyOrder", "accountId": "acc", "ticket": 33, "stopLimitPrice": 1.098, "tp": 20, "tpUnits": "money"}
    assert {k: v for k, v in sent[3].items() if k != "idempotencyKey"} == {
        "op": "modifyPosition", "accountId": "acc", "ticket": 44, "sl": 1, "slUnits": "balance_percent"}
    assert len(sent) == 4


async def test_reconnect_resubscribe_and_resend_trade(server: Any) -> None:
    async def on_msg(c: Conn, m: Msg, conns: List[Conn]) -> None:
        if m["op"] == "subscribe":
            await c.reply(m, {"accountId": m["accountId"]})
        elif m["op"] == "order":
            if conns.index(c) == 0:
                await c.ws.close(1012, "restart")  # dies before answering
            else:
                await c.reply(m, {"id": "ord-1", "status": "filled"}, status=201)

    fake = await server(on_msg)
    events: List[str] = []
    async with socket(fake, max_reconnect_delay=0.05) as ws:
        ws.on("open", lambda: events.append("open"))
        ws.on("close", lambda code, reason, will: events.append(f"close:{code}:{will}"))
        await ws.subscribe("A", ["EURUSD"])
        await ws.subscribe("B")
        o = await ws.place_order("A", "EURUSD", "buy", 0.01)
    assert o["id"] == "ord-1"
    assert len(fake.conns) == 2
    second = fake.conns[1].msgs
    assert [(m["accountId"], m.get("symbols")) for m in second if m["op"] == "subscribe"] == [("A", ["EURUSD"]), ("B", None)]
    k1 = next(m for m in fake.conns[0].msgs if m["op"] == "order")["idempotencyKey"]
    k2 = next(m for m in second if m["op"] == "order")["idempotencyKey"]
    assert k1 == k2
    assert events[:2] == ["close:1012:True", "open"]  # then the final close


async def test_subscribe_candles_and_deals_and_resubscribe(server: Any) -> None:
    async def on_msg(c: Conn, m: Msg, conns: List[Conn]) -> None:
        if m["op"] == "subscribe":
            await c.reply(m, {"accountId": m["accountId"]})
            if m["accountId"] == "A":
                await c.ws.send(json.dumps({"type": "candle", "accountId": "A", "data": {"symbol": "EURUSD", "timeframe": "M1", "complete": False}}))
                await c.ws.send(json.dumps({"type": "deal", "accountId": "A", "data": {"ticket": 77}}))
        elif m["op"] == "order":
            if conns.index(c) == 0:
                await c.ws.close(1012, "restart")  # dies before answering
            else:
                await c.reply(m, {"id": "ord-1", "status": "filled"}, status=201)

    fake = await server(on_msg)
    mine: List[Any] = []
    heard: List[str] = []
    async with socket(fake, max_reconnect_delay=0.05) as ws:
        ws.on("candle", lambda d, acc: heard.append(f"candle:{acc}"))
        ws.on("deal", lambda d, acc: heard.append(f"deal:{acc}"))
        await ws.subscribe("A", ["EURUSD"], candles=["M1", "H1"], deals=True,
                           on_candle=lambda c: mine.append(c["timeframe"]), on_deal=lambda d: mine.append(d["ticket"]))
        await ws.subscribe("B", ["EURUSD"])
        await ws.place_order("A", "EURUSD", "buy", 0.01)  # the first connection drops here; answered on the second
    first = [m for m in fake.conns[0].msgs if m["op"] == "subscribe"]
    assert (first[0]["symbols"], first[0]["candles"], first[0]["deals"]) == (["EURUSD"], ["M1", "H1"], True)
    assert "candles" not in first[1] and "deals" not in first[1]
    again = {m["accountId"]: m for m in fake.conns[1].msgs if m["op"] == "subscribe"}
    assert (again["A"]["candles"], again["A"]["deals"]) == (["M1", "H1"], True)
    assert "candles" not in again["B"] and "deals" not in again["B"]
    assert mine[:2] == ["M1", 77] and heard[:2] == ["candle:A", "deal:A"]


async def test_bad_key_stops(server: Any) -> None:
    fake = await server(nothing)
    ws = socket(fake, key="zk_bad")
    errors: List[str] = []
    ws.on("error", lambda e: errors.append(e.code))
    with pytest.raises(ZetaError) as ei:
        await ws.connect()
    assert (ei.value.status, ei.value.code) == (401, "unauthorized")
    await asyncio.sleep(0.05)
    assert len(fake.conns) == 0  # refused at the upgrade, never retried
    assert "unauthorized" in errors
    with pytest.raises(ZetaError):
        await ws.ping()
    await ws.close()

    ws2 = socket(fake, key="zk_bad", auth="message")
    with pytest.raises(ZetaError) as ei2:
        await ws2.connect()
    assert ei2.value.code == "unauthorized"
    await ws2.close()


async def test_close_rejects_pending_and_timeout(server: Any) -> None:
    fake = await server(nothing)  # never answers
    ws = socket(fake, request_timeout=0.1)
    await ws.connect()
    with pytest.raises(ZetaError) as e1:
        await ws.subscribe("A")
    assert e1.value.code == "timeout"
    task = asyncio.ensure_future(ws.place_order("A", "EURUSD", "buy", 0.01))
    await asyncio.sleep(0.02)
    await ws.close()
    with pytest.raises(ZetaError) as e2:
        await task
    assert e2.value.code == "closed"
    with pytest.raises(ZetaError):
        await ws.ping()


# ---------- release 0.2.0 ----------

async def test_refused_replacement_keeps_the_previous_subscription(server: Any) -> None:
    async def on_msg(c: Conn, m: Msg, conns: List[Conn]) -> None:
        if m["op"] != "subscribe":
            return
        if m["accountId"] == "B" or len(m.get("symbols", [])) > 1:
            await c.fail(m, {"code": "validation_failed", "message": "too many", "status": 400})
        else:
            await c.reply(m, {"accountId": m["accountId"]})

    fake = await server(on_msg)
    async with socket(fake) as ws:
        await ws.subscribe("A", ["EURUSD"])
        first = ws._subs["A"]
        with pytest.raises(ZetaError):
            await ws.subscribe("A", ["EURUSD", "XAUUSD"])
        assert ws._subs["A"] is first and first.symbols == ["EURUSD"]  # the server kept the old stream: so do we
        with pytest.raises(ZetaError):
            await ws.subscribe("B", ["EURUSD"])
        assert "B" not in ws._subs  # there was none before: dropped


async def test_one_timeframe_as_str_and_on_copy(server: Any) -> None:
    async def on_msg(c: Conn, m: Msg, conns: List[Conn]) -> None:
        if m["op"] == "subscribe":
            await c.reply(m, {"accountId": m["accountId"]})
            await c.ws.send(json.dumps({"type": "copy", "accountId": m["accountId"], "data": {"id": "c1", "type": "opened"}}))

    fake = await server(on_msg)
    seen: List[str] = []
    async with socket(fake) as ws:
        await ws.subscribe("A", "EURUSD", candles="M1", on_copy=lambda d: seen.append(d["type"]))
        async for e in ws:
            break
    sent = next(m for m in fake.conns[0].msgs if m["op"] == "subscribe")
    assert (sent["symbols"], sent["candles"]) == (["EURUSD"], ["M1"])
    assert seen == ["opened"]


async def test_coroutine_handlers_run_and_report(server: Any) -> None:
    async def on_msg(c: Conn, m: Msg, conns: List[Conn]) -> None:
        if m["op"] == "subscribe":
            await c.reply(m, {"accountId": m["accountId"]})
            for bid in (1, 2):
                await c.ws.send(json.dumps({"type": "tick", "accountId": m["accountId"], "data": {"symbol": "EURUSD", "bid": bid}}))

    fake = await server(on_msg)
    mine: List[int] = []
    heard: List[int] = []
    errors: List[str] = []
    done = asyncio.Event()

    async def on_tick(d: Dict[str, Any]) -> None:
        await asyncio.sleep(0)
        if d["bid"] == 2:
            raise RuntimeError("boom")
        mine.append(d["bid"])

    async def listener(d: Dict[str, Any], account_id: str) -> None:
        heard.append(d["bid"])

    async def on_error(e: ZetaError) -> None:
        errors.append(f"{e.code}:{e.message}")
        done.set()

    async with socket(fake) as ws:
        ws.on("tick", listener)
        ws.on("error", on_error)
        await ws.subscribe("A", ["EURUSD"], on_tick=on_tick)
        await asyncio.wait_for(done.wait(), 5)
        await asyncio.sleep(0)
        assert not ws._tasks
    assert mine == [1] and heard == [1, 2] and errors == ["handler_error:boom"]
