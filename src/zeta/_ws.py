"""WebSocket client (asyncio). Needs the ``websockets`` package: ``pip install zetaapi[ws]``."""

from __future__ import annotations

import asyncio
import contextlib
import json
from dataclasses import dataclass, field
from typing import Any, AsyncIterator, Callable, Dict, Iterable, List, Literal, Optional, Set, Union, cast

from . import _base as b
from ._base import UNSET, Time
from ._errors import ZetaError
from ._sse import Event
from ._types import Order, OrderType, Side, StopUnits, Timeframe

try:
    from websockets.asyncio.client import connect as _ws_connect
    from websockets.exceptions import ConnectionClosed, InvalidStatus
except ImportError:  # pragma: no cover
    _ws_connect = None  # type: ignore[assignment,misc]

Listener = Callable[..., Any]


@dataclass
class _Pending:
    msg: Dict[str, Any]
    future: "asyncio.Future[Dict[str, Any]]"


@dataclass
class _Sub:
    symbols: Optional[List[str]]
    candles: Optional[List[str]] = None
    deals: bool = False
    handlers: Dict[str, Any] = field(default_factory=dict)


class ZetaSocket:
    """One connection for many accounts: live events plus trading.

    Reconnects by itself, subscribes again and resends unanswered requests (trades with the
    same idempotencyKey, so nothing executes twice).

    >>> async with zeta.ws() as ws:
    ...     await ws.subscribe(account_id, ["EURUSD"])
    ...     async for ev in ws:
    ...         print(ev.type, ev.account_id, ev.data)
    """

    def __init__(
        self,
        api_key: str,
        base_url: str,
        *,
        url: Optional[str] = None,
        auth: Literal["header", "message"] = "header",
        reconnect: bool = True,
        max_reconnect_delay: float = 30.0,
        request_timeout: float = 60.0,
        ping_interval: Optional[float] = 20.0,
        queue_size: int = 10_000,
    ) -> None:
        if _ws_connect is None:
            raise ZetaError(0, "websocket_unavailable", 'The WebSocket client needs "websockets": pip install "zetaapi[ws]"')
        self._key = api_key
        self._url = url or b.ws_url(base_url)
        self._auth = auth
        self._reconnect = reconnect
        self._max_delay = max_reconnect_delay
        self._timeout = request_timeout
        self._ping_interval = ping_interval
        self._ws: Any = None
        self._authed = asyncio.Event()
        self._closed = False
        self._next_id = 1
        self._pending: Dict[int, _Pending] = {}
        self._subs: Dict[str, _Sub] = {}
        self._listeners: Dict[str, Set[Listener]] = {}
        self._queue: "asyncio.Queue[Optional[Event]]" = asyncio.Queue(maxsize=queue_size)
        self._task: Optional["asyncio.Task[None]"] = None
        self._fatal: Optional[ZetaError] = None
        self._tasks: Set["asyncio.Future[Any]"] = set()  # handlers that returned a coroutine, until they are done

    # ---- lifecycle ----

    async def connect(self) -> "ZetaSocket":
        """Starts the connection (done by ``async with``) and waits until authenticated."""
        if self._task is None:
            self._task = asyncio.ensure_future(self._run())
        waiter = asyncio.ensure_future(self._authed.wait())
        done, _ = await asyncio.wait({waiter, self._task}, timeout=self._timeout, return_when=asyncio.FIRST_COMPLETED)
        if waiter not in done:
            waiter.cancel()
            if self._fatal:
                raise self._fatal
            if not self._task.done():
                raise ZetaError(0, "timeout", "Could not connect in time")
            raise ZetaError(0, "connection_lost", "The connection ended")
        return self

    async def close(self) -> None:
        """Closes for good; pending requests fail with ``closed``."""
        self._closed = True
        self._fail_all(ZetaError(0, "closed", "The socket was closed"))
        ws = self._ws
        if ws is not None:
            with contextlib.suppress(Exception):
                await ws.close()
        if self._task is not None:
            self._task.cancel()
            with contextlib.suppress(BaseException):
                await self._task
        self._put(None)

    async def __aenter__(self) -> "ZetaSocket":
        return await self.connect()

    async def __aexit__(self, *exc: Any) -> None:
        await self.close()

    @property
    def connected(self) -> bool:
        return self._authed.is_set()

    # ---- events ----

    def on(self, event: str, fn: Listener) -> Callable[[], None]:
        """Listeners: tick / account / positions / orders / status / subscribed / risk / candle / deal / copy get ``(data, account_id)``;
        open, close (``code, reason, will_reconnect``), error (``ZetaError``), reconnecting (``attempt, delay``).
        Coroutine functions are scheduled as tasks. Returns a function that removes the listener."""
        self._listeners.setdefault(event, set()).add(fn)
        return lambda: self._listeners.get(event, set()).discard(fn)

    def __aiter__(self) -> AsyncIterator[Event]:
        return self._iter()

    async def _iter(self) -> AsyncIterator[Event]:
        while True:
            ev = await self._queue.get()
            if ev is None:
                return
            yield ev

    # ---- requests ----

    async def subscribe(self, account_id: str, symbols: Union[str, Iterable[str], None] = None, *,
                        candles: Union[str, Iterable[Timeframe], None] = None, deals: bool = False,
                        on_tick: Optional[Listener] = None, on_account: Optional[Listener] = None,
                        on_positions: Optional[Listener] = None, on_orders: Optional[Listener] = None,
                        on_status: Optional[Listener] = None, on_subscribed: Optional[Listener] = None,
                        on_risk: Optional[Listener] = None, on_candle: Optional[Listener] = None,
                        on_deal: Optional[Listener] = None, on_copy: Optional[Listener] = None,
                        on_event: Optional[Listener] = None) -> Dict[str, Any]:
        """Current state at once, then every change. Calling it again replaces the symbols, candles and deals.

        ``candles=["M1", "H1"]`` adds ``candle`` events for every symbol given (up to 3 timeframes, symbols
        times timeframes at most 20); ``deals=True`` adds a ``deal`` event for every deal made from then on.
        A str is one symbol or one timeframe. Handlers may be coroutine functions: they are run as tasks.
        A replacement the server refuses (4xx) leaves the subscription as it was."""
        syms = b.str_list(symbols) if symbols is not None else None
        tfs = b.str_list(candles) if candles else None
        handlers = {"on_tick": on_tick, "on_account": on_account, "on_positions": on_positions, "on_orders": on_orders,
                    "on_status": on_status, "on_subscribed": on_subscribed, "on_risk": on_risk,
                    "on_candle": on_candle, "on_deal": on_deal, "on_copy": on_copy, "on_event": on_event}
        sub = _Sub(syms, tfs, bool(deals), {k: v for k, v in handlers.items() if v})
        previous = self._subs.get(account_id)
        self._subs[account_id] = sub
        msg = self._sub_msg(account_id, sub)
        try:
            return dict(await self._request(msg))
        except ZetaError as e:
            if 400 <= e.status < 500 and self._subs.get(account_id) is sub:
                if previous is not None:
                    self._subs[account_id] = previous  # the server keeps the stream it had
                else:
                    self._subs.pop(account_id, None)
            raise

    @staticmethod
    def _sub_msg(account_id: str, sub: _Sub) -> Dict[str, Any]:
        msg: Dict[str, Any] = {"op": "subscribe", "accountId": account_id}
        if sub.symbols is not None:
            msg["symbols"] = sub.symbols
        if sub.candles:
            msg["candles"] = sub.candles
        if sub.deals:
            msg["deals"] = True
        return msg

    async def unsubscribe(self, account_id: str) -> None:
        self._subs.pop(account_id, None)
        await self._request({"op": "unsubscribe", "accountId": account_id})

    async def place_order(self, account_id: str, symbol: str, side: Side, volume: float, *, type: OrderType = "market",
                          price: Optional[float] = None, sl: Optional[float] = None, tp: Optional[float] = None,
                          deviation: Optional[int] = None, expiration: Optional[Time] = None, comment: Optional[str] = None,
                          client_ref: Optional[str] = None, adjust_stops: bool = False, stop_limit_price: Optional[float] = None,
                          sl_units: Optional[StopUnits] = None, tp_units: Optional[StopUnits] = None, idempotency_key: Optional[str] = None) -> Order:
        body = b.place_body(symbol, side, volume, type, price, sl, tp, deviation, expiration, comment, client_ref, adjust_stops,
                            stop_limit_price, sl_units, tp_units)
        return await self._trade({"op": "order", "accountId": account_id, **body}, idempotency_key)

    async def close_position(self, account_id: str, ticket: int, *, volume: Optional[float] = None,
                             comment: Optional[str] = None, idempotency_key: Optional[str] = None) -> Order:
        b.ticket_str(ticket)
        return await self._trade({"op": "close", "accountId": account_id, "ticket": ticket, **b.close_body(volume, comment)}, idempotency_key)

    async def close_position_by(self, account_id: str, ticket: int, by: int, *, idempotency_key: Optional[str] = None) -> Order:
        """Closes a position against an opposite position of the same symbol (``by`` is its ticket)."""
        b.ticket_str(ticket)
        return await self._trade({"op": "closeBy", "accountId": account_id, "ticket": ticket, "by": b.by_ticket(by)}, idempotency_key)

    async def modify_position(self, account_id: str, ticket: int, *, sl: Optional[float] = UNSET, tp: Optional[float] = UNSET,
                              adjust_stops: bool = False, sl_units: Optional[StopUnits] = None, tp_units: Optional[StopUnits] = None,
                              idempotency_key: Optional[str] = None) -> Order:
        b.ticket_str(ticket)
        body = b.modify_body(adjust_stops, sl_units, tp_units, sl=sl, tp=tp)
        return await self._trade({"op": "modifyPosition", "accountId": account_id, "ticket": ticket, **body}, idempotency_key)

    async def modify_order(self, account_id: str, ticket: int, *, price: float = UNSET, sl: Optional[float] = UNSET,
                           tp: Optional[float] = UNSET, expiration: Optional[Time] = UNSET,
                           adjust_stops: bool = False, stop_limit_price: float = UNSET,
                           sl_units: Optional[StopUnits] = None, tp_units: Optional[StopUnits] = None, idempotency_key: Optional[str] = None) -> Order:
        b.ticket_str(ticket)
        b.not_none(price=price, stop_limit_price=stop_limit_price)
        body = b.modify_body(adjust_stops, sl_units, tp_units, price=price, stopLimitPrice=stop_limit_price, sl=sl, tp=tp, expiration=expiration)
        return await self._trade({"op": "modifyOrder", "accountId": account_id, "ticket": ticket, **body}, idempotency_key)

    async def cancel_order(self, account_id: str, ticket: int, *, idempotency_key: Optional[str] = None) -> Order:
        b.ticket_str(ticket)
        return await self._trade({"op": "cancelOrder", "accountId": account_id, "ticket": ticket}, idempotency_key)

    async def ping(self) -> None:
        await self._request({"op": "ping"})

    # ---- internals ----

    async def _trade(self, msg: Dict[str, Any], key: Optional[str]) -> Order:
        k = b.new_key(key)
        msg["idempotencyKey"] = k
        try:
            return cast(Order, await self._request(msg))
        except ZetaError as e:
            raise e.with_key(k) from None

    async def _request(self, body: Dict[str, Any]) -> Any:
        if self._closed:
            raise self._fatal or ZetaError(0, "closed", "The socket was closed")
        if self._task is None:
            await self.connect()
        rid = self._next_id
        self._next_id += 1
        msg = {**body, "id": rid}
        fut: "asyncio.Future[Dict[str, Any]]" = asyncio.get_running_loop().create_future()
        self._pending[rid] = _Pending(msg, fut)
        if self._authed.is_set():
            await self._send(msg)
        try:
            result = await asyncio.wait_for(asyncio.shield(fut), self._timeout)
        except asyncio.TimeoutError:
            raise ZetaError(0, "timeout", f'No answer to "{body.get("op")}" in time') from None
        finally:
            self._pending.pop(rid, None)
        return result.get("data")

    async def _send(self, msg: Dict[str, Any]) -> None:
        ws = self._ws
        if ws is None:
            return
        try:
            await ws.send(json.dumps(msg))
        except Exception:
            pass  # the reader notices the drop; the request is sent again after reconnecting

    async def _run(self) -> None:
        attempt = 0
        while not self._closed:
            headers = {"Authorization": f"Bearer {self._key}"} if self._auth == "header" else None
            code, reason = 1006, ""
            try:
                async with _ws_connect(self._url, additional_headers=headers, ping_interval=self._ping_interval,
                                       user_agent_header=b.USER_AGENT, max_size=2 ** 22) as ws:
                    self._ws = ws
                    if self._auth == "message":
                        await ws.send(json.dumps({"op": "auth", "id": "__auth", "key": self._key}))
                    else:
                        await self._on_authed()
                        attempt = 0
                    async for raw in ws:
                        if await self._on_message(raw):
                            attempt = 0
            except ConnectionClosed as e:
                code = e.rcvd.code if e.rcvd else 1006
                reason = e.rcvd.reason if e.rcvd else ""
            except InvalidStatus as e:
                status = e.response.status_code
                if status == 401:
                    code, reason = 4401, "unauthorized"
                else:
                    self._emit("error", ZetaError(status, "connect_failed", f"WebSocket upgrade answered {status}"))
            except asyncio.CancelledError:
                raise
            except (OSError, asyncio.TimeoutError, Exception) as e:
                self._emit("error", ZetaError(0, "network_error", str(e) or e.__class__.__name__))
            finally:
                self._ws = None
                self._authed.clear()
            if code == 4401:
                err = ZetaError(401, "unauthorized", "Invalid or missing API key")
                self._fatal = err
                self._closed = True
                self._fail_all(err)
                self._emit("error", err)
                self._emit("close", code, reason, False)
                self._put(None)
                return
            will = not self._closed and self._reconnect
            self._emit("close", code, reason, will)
            if not will:
                self._fail_all(ZetaError(0, "connection_lost", f"Connection closed ({code})"))
                self._put(None)
                return
            delay = b.backoff(attempt, 0.5, self._max_delay)
            attempt += 1
            self._emit("reconnecting", attempt, delay)
            await asyncio.sleep(delay)

    async def _on_authed(self) -> None:
        self._authed.set()
        self._emit("open")
        pending_subs = {str(p.msg.get("accountId")) for p in self._pending.values() if p.msg.get("op") == "subscribe"}
        for account_id, sub in list(self._subs.items()):
            if account_id in pending_subs:
                continue
            await self._send({**self._sub_msg(account_id, sub), "id": f"__resub:{account_id}"})
        for p in list(self._pending.values()):
            await self._send(p.msg)

    async def _on_message(self, raw: Union[str, bytes]) -> bool:
        try:
            msg = json.loads(raw)
        except ValueError:
            return False
        if not isinstance(msg, dict):
            return False
        t = msg.get("type")
        if t == "result":
            return await self._on_result(msg)
        if t == "ready" or not isinstance(t, str):
            return False
        account_id = str(msg.get("accountId") or "")
        data = msg.get("data")
        ev = Event(t, data, account_id)
        self._put(ev)
        self._emit(t, data, account_id)
        sub = self._subs.get(account_id)
        if sub and sub.handlers:
            try:
                b.dispatch(sub.handlers, Event(t, data, account_id), lambda r: b.spawn(r, self._tasks, self._handler_failed))
            except Exception as e:
                self._handler_failed(e)
        return True

    def _handler_failed(self, e: BaseException) -> None:
        self._emit("error", b.handler_error(e))

    async def _on_result(self, msg: Dict[str, Any]) -> bool:
        rid = msg.get("id")
        if rid == "__auth":
            if msg.get("ok"):
                await self._on_authed()
                return True
            return False  # the server closes with 4401 next
        if isinstance(rid, str) and rid.startswith("__resub:"):
            if not msg.get("ok"):
                err = self._error(msg)
                if 400 <= err.status < 500:
                    self._subs.pop(rid[len("__resub:"):], None)
                self._emit("error", err)
            return True
        if not isinstance(rid, int):
            return True
        p = self._pending.get(rid)
        if p is None or p.future.done():
            return True
        if msg.get("ok"):
            p.future.set_result(msg)
        else:
            p.future.set_exception(self._error(msg))
        return True

    @staticmethod
    def _error(msg: Dict[str, Any]) -> ZetaError:
        e = msg.get("error") or {}
        status = e.get("status")
        details = e.get("details")
        return ZetaError(status if isinstance(status, int) else 0, str(e.get("code") or "error"),
                         str(e.get("message") or "Request failed"), details if isinstance(details, dict) else None)

    def _fail_all(self, err: ZetaError) -> None:
        for p in list(self._pending.values()):
            if not p.future.done():
                p.future.set_exception(err)
                # mark retrieved so an abandoned future does not log "exception never retrieved"
                p.future.exception()
        self._pending.clear()

    def _put(self, ev: Optional[Event]) -> None:
        while True:
            try:
                self._queue.put_nowait(ev)
                return
            except asyncio.QueueFull:
                with contextlib.suppress(asyncio.QueueEmpty):
                    self._queue.get_nowait()  # drop the oldest: a slow reader must not grow memory

    def _emit(self, event: str, *args: Any) -> None:
        for fn in list(self._listeners.get(event, ())):
            try:
                b.spawn(fn(*args), self._tasks, lambda e: None)
            except Exception:
                pass


__all__ = ["ZetaSocket"]
