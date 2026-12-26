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
