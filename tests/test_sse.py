from __future__ import annotations

import json
from typing import Any, AsyncIterator, List, Tuple

import httpx

from zeta import AsyncZeta, Deal, Event, LiveCandle, SseMessage, SseParser, Zeta


def parse(chunks: List[str]) -> Tuple[List[SseMessage], List[str], SseParser]:
    out: List[SseMessage] = []
    comments: List[str] = []
    p = SseParser(out.append, comments.append)
    for c in chunks:
        p.push(c)
    return out, comments, p


def test_parser_events_comments_retry() -> None:
    out, comments, p = parse(['retry: 2000\n\n: keepalive\n\nevent: tick\ndata: {"bid":1}\n\n'])
    assert out == [SseMessage("tick", '{"bid":1}')]
    assert comments == ["keepalive"]
    assert p.retry_ms == 2000


def test_parser_split_anywhere_crlf_cr() -> None:
    text = 'event: status\r\ndata: {"status":"connected"}\r\n\r\nevent: tick\rdata: {"a":2}\r\r\n'
    want = [SseMessage("status", '{"status":"connected"}'), SseMessage("tick", '{"a":2}')]
    for cut in range(1, len(text)):
        assert parse([text[:cut], text[cut:]])[0] == want
    assert parse(list(text))[0] == want


def test_parser_multiline_default_event_id() -> None:
    out, _, p = parse(["id: 7\ndata: a\ndata: b\n\ndata:c\n\nevent: x\n\n"])
    assert out == [SseMessage("message", "a\nb", "7"), SseMessage("message", "c", "7")]
    assert p.last_event_id == "7"


def ev(name: str, data: Any) -> bytes:
    return f"event: {name}\ndata: {json.dumps(data)}\n\n".encode()


FIRST = [b"retry: 1\n\n", ev("status", {"status": "connected", "statusReason": None}), b": keepalive\n\n",
         ev("account", {"asOf": "t", "data": {"balance": 100}}), ev("positions", {"asOf": "t", "data": []}),
         ev("orders", {"asOf": "t", "data": []}), ev("subscribed", {"symbols": ["EURUSD"], "unknown": []})]


def tick(n: int) -> List[bytes]:
    t = ev("tick", {"symbol": "EURUSD", "bid": n, "ask": n + 0.0001})
    return [t[:10], t[10:]]  # split mid-frame


def test_sync_stream_events_and_reconnect() -> None:
    calls: List[httpx.Request] = []

    def handler(req: httpx.Request) -> httpx.Response:
        calls.append(req)
        n = len(calls)
        return httpx.Response(200, headers={"content-type": "text/event-stream"}, content=iter(FIRST + tick(n)))

    z = Zeta("zk_x", base_url="https://api.test", transport=httpx.MockTransport(handler))
    got: List[str] = []
    errors: List[Tuple[str, bool]] = []
    stream = z.account("acc-1").stream(
        ["EURUSD", "XAUUSD"],
        on_status=lambda d: got.append(f"status:{d['status']}"),
        on_account=lambda d: got.append(f"account:{d['data']['balance']}"),
        on_positions=lambda d: got.append("positions"),
        on_orders=lambda d: got.append("orders"),
        on_subscribed=lambda d: got.append("subscribed"),
        on_error=lambda e, r: errors.append((e.code, r)),
    )
    ticks: List[float] = []
    for e in stream:
        if e.type == "tick":
            ticks.append(e.data["bid"])
            if len(ticks) == 2:
                stream.close()
    assert ticks == [1, 2]
    assert got[:6] == ["status:connected", "account:100", "positions", "orders", "subscribed", "status:connected"]
    assert calls[0].url.params["symbols"] == "EURUSD,XAUUSD"
    assert calls[0].headers["accept"] == "text/event-stream"
    assert calls[0].headers["authorization"] == "Bearer zk_x"
    assert errors[0] == ("connection_lost", True)


def test_stream_candles_and_deals_sync() -> None:
    candle = {"symbol": "EURUSD", "brokerSymbol": "EURUSDm", "timeframe": "M1", "time": "2027-01-02T10:00:00.000Z", "open": 1.1,
              "high": 1.2, "low": 1.0, "close": 1.15, "tickVolume": 7, "spread": 2, "volume": 0, "complete": False}
    deal = {"ticket": 55, "symbol": "EURUSD", "entry": "in", "profit": 0.0}
    calls: List[httpx.Request] = []

    def handler(req: httpx.Request) -> httpx.Response:
        calls.append(req)
        return httpx.Response(200, content=iter([ev("candle", candle), ev("candle", {**candle, "complete": True}), ev("deal", deal)]))

    candles: List[LiveCandle] = []
    deals: List[Deal] = []
    s = Zeta("k", base_url="https://api.test", transport=httpx.MockTransport(handler)).account("a").stream(
        ["EURUSD", "XAUUSD"], candles=["M1", "H1"], deals=True, on_candle=candles.append, on_deal=deals.append)
    types: List[str] = []
    for e in s:
        types.append(e.type)
        if e.type == "deal":
            s.close()
    assert types == ["candle", "candle", "deal"]
    assert [c["complete"] for c in candles] == [False, True] and candles[0]["timeframe"] == "M1"
    assert deals == [deal]
    assert dict(calls[0].url.params) == {"symbols": "EURUSD,XAUUSD", "candles": "M1,H1", "deals": "true"}


def test_stream_without_extras_sends_only_symbols() -> None:
    calls: List[httpx.Request] = []

    def handler(req: httpx.Request) -> httpx.Response:
        calls.append(req)
        return httpx.Response(404, json={"error": {"code": "not_found", "message": "x"}})

    z = Zeta("k", base_url="https://api.test", transport=httpx.MockTransport(handler))
    quiet: Any = lambda e, r: None  # the 404 ends each stream; without on_error it would be raised
    z.account("a").stream(["EURUSD"], on_error=quiet).run()
    z.account("a").stream(on_error=quiet).run()
    z.account("a").stream(["EURUSD"], candles=[], deals=False, on_error=quiet).run()
    assert [dict(c.url.params) for c in calls] == [{"symbols": "EURUSD"}, {}, {"symbols": "EURUSD"}]


async def test_stream_candles_and_deals_async() -> None:
    calls: List[httpx.Request] = []

    async def body() -> AsyncIterator[bytes]:
        yield ev("candle", {"symbol": "EURUSD", "timeframe": "H4", "complete": False})
        yield ev("deal", {"ticket": 9})

    def handler(req: httpx.Request) -> httpx.Response:
        calls.append(req)
        return httpx.Response(200, content=body())

    async with AsyncZeta("k", base_url="https://api.test", transport=httpx.MockTransport(handler)) as z:
        seen: List[Any] = []
        stream = z.account("a").stream(["EURUSD"], candles=["H4"], deals=True, on_candle=lambda c: seen.append(c["timeframe"]),
                                       on_deal=lambda d: seen.append(d["ticket"]))
        async for e in stream:
            if e.type == "deal":
                stream.close()
    assert seen == ["H4", 9]
    assert dict(calls[0].url.params) == {"symbols": "EURUSD", "candles": "H4", "deals": "true"}


def test_sync_stream_retry_then_fatal() -> None:
    answers = [
        httpx.Response(429, json={"error": {"code": "too_many_streams", "message": "x"}}),
        httpx.ConnectError("refused"),
        httpx.Response(401, json={"error": {"code": "unauthorized", "message": "bad key"}}),
    ]

    def handler(req: httpx.Request) -> httpx.Response:
        a = answers.pop(0)
        if isinstance(a, Exception):
            raise a
        return a

    errors: List[Tuple[str, bool]] = []
    z = Zeta("k", transport=httpx.MockTransport(handler))
    z.account("a").stream(on_error=lambda e, r: errors.append((e.code, r)), max_reconnect_delay=0.01).run()
    assert errors == [("too_many_streams", True), ("network_error", True), ("unauthorized", False)]


def test_sync_handler_error_reported() -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=iter([ev("tick", {"bid": 1}), ev("tick", {"bid": 2})]))

    seen: List[int] = []
    errors: List[str] = []

    def on_tick(d: Any) -> None:
        seen.append(d["bid"])
        if d["bid"] == 1:
            raise RuntimeError("boom")

    s = Zeta("k", transport=httpx.MockTransport(handler)).account("a").stream(on_tick=on_tick, on_error=lambda e, r: errors.append(e.code))
    for e in s:
        if e.data["bid"] == 2:
            s.close()
    assert seen == [1, 2]
    assert "handler_error" in errors


async def test_async_stream_events_and_reconnect() -> None:
    calls: List[httpx.Request] = []

    async def body(n: int) -> AsyncIterator[bytes]:
        for c in FIRST + tick(n):
            yield c

    def handler(req: httpx.Request) -> httpx.Response:
        calls.append(req)
        return httpx.Response(200, content=body(len(calls)))

    async with AsyncZeta("zk", transport=httpx.MockTransport(handler)) as z:
        events: List[Event] = []
        statuses: List[str] = []
        stream = z.account("a").stream(["EURUSD"], on_status=lambda d: statuses.append(d["status"]))
        async for e in stream:
            events.append(e)
            if sum(1 for x in events if x.type == "tick") == 2:
                stream.close()
        assert [e.data["bid"] for e in events if e.type == "tick"] == [1, 2]
        assert statuses == ["connected", "connected"]
        assert len(calls) == 2


async def test_async_stream_fatal() -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(404, json={"error": {"code": "not_found", "message": "Account not found"}})

    errors: List[Tuple[str, bool]] = []
    async with AsyncZeta("zk", transport=httpx.MockTransport(handler)) as z:
        await z.account("a").stream(on_error=lambda e, r: errors.append((e.code, r))).run()
    assert errors == [("not_found", False)]

