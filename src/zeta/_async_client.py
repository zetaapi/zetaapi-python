"""The asyncio client: the same surface as ``Zeta``, with ``await``."""

from __future__ import annotations

import asyncio
import json
import time
from typing import Any, AsyncIterator, Callable, Dict, Iterable, List, Mapping, Optional, Union, cast

import httpx

from . import _base as b
from ._base import UNSET, RequestSpec, Time
from ._errors import ZetaError, error_from_response
from ._sse import Event, SseMessage, SseParser
from ._types import (
    Account, AccountPage, Broker, Candles, CopyEvent, CopyLink, CopySizing, Deals, Stats, Risk, InfoSnapshot, Order, OrdersSnapshot, PositionsSnapshot, Quote, SymbolSpec,
    Settings, Timeframe, Usage,
)

Handler = Optional[Callable[[Any], Any]]


class _AsyncHttp:
    def __init__(self, api_key: str, base_url: str, max_retries: int, timeout: float, retry_base: float, retry_max: float,
                 http_client: Optional[httpx.AsyncClient], transport: Optional[httpx.AsyncBaseTransport]) -> None:
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.max_retries = max_retries
        self.timeout = timeout
        self.retry_base = retry_base
        self.retry_max = retry_max
        self._own = http_client is None
        self.client = http_client or httpx.AsyncClient(transport=transport, timeout=timeout)

    async def request(self, spec: RequestSpec) -> Any:
        attempt = 0
        while True:
            try:
                return await self._once(spec)
            except ZetaError as err:
                if attempt >= self.max_retries or not b.should_retry(spec.retry, err):
                    raise err.with_key(spec.idempotency_key) from err.__cause__
                await asyncio.sleep(b.retry_delay(attempt, err, self.retry_base, self.retry_max))
                attempt += 1

    async def _once(self, spec: RequestSpec) -> Any:
        try:
            resp = await self.client.request(
                spec.method, self.base_url + spec.path, params=spec.params or None,
                content=b.encode_body(spec.body), headers=b.headers(self.api_key, spec), timeout=self.timeout,
            )
        except httpx.TransportError as e:
            raise b.transport_error(e) from e
        return b.parse_response(resp)

    async def get(self, path: str, **params: Any) -> Any:
        return await self.request(RequestSpec("GET", path, b.params(**params), retry="safe"))

    async def aclose(self) -> None:
        if self._own:
            await self.client.aclose()


class AsyncZeta:
    """The Zeta API client (asyncio).

    >>> async with AsyncZeta(api_key="zk_...") as zeta:
    ...     await zeta.account(account_id).place_order(symbol="EURUSD", side="buy", volume=0.01)
    """

    def __init__(
        self,
        api_key: str,
        *,
        base_url: str = b.DEFAULT_BASE_URL,
        max_retries: int = 3,
        timeout: float = 60.0,
        retry_base: float = 0.5,
        retry_max: float = 8.0,
        http_client: Optional[httpx.AsyncClient] = None,
        transport: Optional[httpx.AsyncBaseTransport] = None,
    ) -> None:
        if not api_key:
            raise ZetaError(0, "missing_api_key", "api_key is required")
        self._http = _AsyncHttp(api_key, base_url, max_retries, timeout, retry_base, retry_max, http_client, transport)
        self.accounts = AsyncAccounts(self._http)
        self.copy = AsyncCopy(self._http)

    def account(self, account_id: str) -> "AsyncAccountHandle":
        return AsyncAccountHandle(self._http, account_id)

    async def usage(self, from_: Optional[Time] = None, to: Optional[Time] = None) -> Usage:
        return cast(Usage, await self._http.get("/v1/usage", **{"from": b.day(from_), "to": b.day(to)}))

    async def me(self) -> Dict[str, Any]:
        return cast(Dict[str, Any], await self._http.get("/v1/me"))

    async def settings(self) -> Settings:
        """Workspace settings: the idle timeout in use and the range allowed."""
        return cast(Settings, await self._http.get("/v1/settings"))

    async def update_settings(self, *, sleep_after_minutes: Optional[int]) -> Settings:
        """Sets the workspace's idle timeout in minutes; None = back to the standard value."""
        return cast(Settings, await self._http.request(
            RequestSpec("PATCH", "/v1/settings", body={"sleepAfterMinutes": sleep_after_minutes}, retry="never")))

    async def brokers(self) -> List[Broker]:
        return cast(List[Broker], (await self._http.get("/v1/brokers"))["data"])

    def ws(self, **kwargs: Any) -> Any:
        """A WebSocket client (``pip install zetaapi[ws]``): ``async with zeta.ws() as ws: ...``"""
        from ._ws import ZetaSocket

        return ZetaSocket(self._http.api_key, self._http.base_url, **kwargs)

    async def aclose(self) -> None:
        await self._http.aclose()

    async def __aenter__(self) -> "AsyncZeta":
        return self

    async def __aexit__(self, *exc: Any) -> None:
        await self.aclose()


class AsyncCopy:
    """Copy links (``zeta.copy``): a link copies every trade of a master account to a follower
    account (open, partial closes, close, stop changes). Both accounts stay connected while the
    link is active. One master can have many followers, one link each."""

    def __init__(self, http: _AsyncHttp) -> None:
        self._http = http

    async def create(self, source_account_id: str, target_account_id: str, *, sizing: CopySizing,
               symbols: Optional[List[str]] = None, symbol_map: Optional[Dict[str, str]] = None, max_volume: Optional[float] = None,
               reverse: Optional[bool] = None, copy_stops: Optional[bool] = None, status: Optional[str] = None) -> CopyLink:
        """Links a master to a follower. Positions the master already holds are not copied.

        sizing: {"mode": "multiplier", "value": 0.5}, {"mode": "fixedLot", "value": 0.1} or {"mode": "balanceRatio"}."""
        body = {"sourceAccountId": source_account_id, "targetAccountId": target_account_id, "sizing": sizing, **b.params(
            symbols=symbols, symbolMap=symbol_map, maxVolume=max_volume, reverse=reverse, copyStops=copy_stops, status=status)}
        return cast(CopyLink, await self._http.request(RequestSpec("POST", "/v1/copy/links", body=body, retry="never")))

    async def list(self) -> List[CopyLink]:
        return cast(List[CopyLink], (await self._http.get("/v1/copy/links"))["data"])

    async def get(self, link_id: str) -> CopyLink:
        """The link, with ``positions``: the copies open now."""
        return cast(CopyLink, await self._http.get(f"/v1/copy/links/{b.seg(link_id)}"))

    async def update(self, link_id: str, *, sizing: Any = UNSET, symbols: Any = UNSET, symbol_map: Any = UNSET, max_volume: Any = UNSET,
               reverse: Any = UNSET, copy_stops: Any = UNSET, status: Any = UNSET) -> CopyLink:
        """Changes the settings given (None removes symbols, symbol_map or max_volume).

        status="paused" pauses the link, status="active" starts it again."""
        body = b.modify_body(sizing=sizing, symbols=symbols, symbolMap=symbol_map, maxVolume=max_volume, reverse=reverse,
                             copyStops=copy_stops, status=status)
        return cast(CopyLink, await self._http.request(RequestSpec("PATCH", f"/v1/copy/links/{b.seg(link_id)}", body=body, retry="never")))

    async def delete(self, link_id: str) -> None:
        """Ends the copying. Positions already copied stay open on the follower."""
        await self._http.request(RequestSpec("DELETE", f"/v1/copy/links/{b.seg(link_id)}", retry="never"))

    async def events(self, link_id: str, *, limit: Optional[int] = None) -> List[CopyEvent]:
        """What was copied and what was skipped, newest first (limit 1-200, default 50)."""
        return cast(List[CopyEvent], (await self._http.get(f"/v1/copy/links/{b.seg(link_id)}/events", limit=limit))["data"])


class AsyncAccounts:
    def __init__(self, http: _AsyncHttp) -> None:
        self._http = http

    async def create(self, login: int, password: str, server: str, *, platform: Optional[str] = None,
                     external_ref: Optional[str] = None, read_only: Optional[bool] = None,
                     sleep_after_minutes: Optional[int] = None) -> Account:
        body = {"login": login, "password": password, "server": server,
                **b.params(platform=platform, externalRef=external_ref, readOnly=read_only, sleepAfterMinutes=sleep_after_minutes)}
        return cast(Account, await self._http.request(RequestSpec("POST", "/v1/accounts", body=body, retry="never")))

    async def list(self, *, limit: Optional[int] = None, cursor: Optional[str] = None, external_ref: Optional[str] = None) -> AccountPage:
        return cast(AccountPage, await self._http.get("/v1/accounts", limit=limit, cursor=cursor, externalRef=external_ref))

    async def list_all(self, *, limit: Optional[int] = None, external_ref: Optional[str] = None) -> AsyncIterator[Account]:
        cursor: Optional[str] = None
        while True:
            page = await self.list(limit=limit, cursor=cursor, external_ref=external_ref)
            for a in page["data"]:
                yield a
            cursor = page.get("nextCursor")
            if not cursor:
                return

    async def get(self, account_id: str) -> Account:
        return cast(Account, await self._http.get(f"/v1/accounts/{b.seg(account_id)}"))

    async def update_credentials(self, account_id: str, password: str, *, server: Optional[str] = None,
                                 read_only: Optional[bool] = None) -> Account:
        body = {"password": password, **b.params(server=server, readOnly=read_only)}
        return cast(Account, await self._http.request(
            RequestSpec("PATCH", f"/v1/accounts/{b.seg(account_id)}/credentials", body=body, retry="never")))

    async def update(self, account_id: str, *, sleep_after_minutes: Optional[int]) -> Account:
        """Sets this account's own idle timeout in minutes; None = the workspace's setting."""
        return cast(Account, await self._http.request(
            RequestSpec("PATCH", f"/v1/accounts/{b.seg(account_id)}", body={"sleepAfterMinutes": sleep_after_minutes}, retry="never")))

    async def sleep(self, account_id: str) -> Account:
        """Puts the account to sleep now; connected time stops counting. Safe to repeat."""
        return cast(Account, await self._http.request(
            RequestSpec("POST", f"/v1/accounts/{b.seg(account_id)}/sleep", body={}, retry="safe")))

    async def delete(self, account_id: str) -> None:
        await self._http.request(RequestSpec("DELETE", f"/v1/accounts/{b.seg(account_id)}", retry="never"))

    async def wait_until_connected(self, account_id: str, *, timeout: float = 600.0, interval: float = 3.0,
                                   on_status: Optional[Callable[[Account], Any]] = None) -> Account:
        deadline = time.monotonic() + timeout
        while True:
            a = await self.get(account_id)
            if on_status:
                on_status(a)
            if b.check_wait_status(a):
                return a
            left = deadline - time.monotonic()
            if left <= 0:
                raise ZetaError(0, "timeout", f"Account still \"{a.get('status')}\" after the timeout", {"account": dict(a)})
            await asyncio.sleep(min(interval, left))


class _AsyncHistory:
    def __init__(self, http: _AsyncHttp, base: str) -> None:
        self._http = http
        self._base = base

    async def deals(self, *, from_: Optional[Time] = None, to: Optional[Time] = None, limit: Optional[int] = None) -> Deals:
        return cast(Deals, await self._http.get(f"{self._base}/history/deals", **{"from": b.iso(from_), "to": b.iso(to), "limit": limit}))


class AsyncAccountHandle:
    def __init__(self, http: _AsyncHttp, account_id: str) -> None:
        self._http = http
        self.id = account_id
        self._base = f"/v1/accounts/{b.seg(account_id)}"
        self.history = _AsyncHistory(http, self._base)

    async def get(self) -> Account:
        return cast(Account, await self._http.get(self._base))

    async def wait_until_connected(self, **kwargs: Any) -> Account:
        return await AsyncAccounts(self._http).wait_until_connected(self.id, **kwargs)

    async def sleep(self) -> Account:
        """Puts the account to sleep now (see AsyncAccounts.sleep)."""
        return await AsyncAccounts(self._http).sleep(self.id)

    async def info(self) -> InfoSnapshot:
        return cast(InfoSnapshot, await self._http.get(f"{self._base}/info"))

    async def positions(self) -> PositionsSnapshot:
        return cast(PositionsSnapshot, await self._http.get(f"{self._base}/positions"))

    async def orders(self) -> OrdersSnapshot:
        return cast(OrdersSnapshot, await self._http.get(f"{self._base}/orders"))

    async def quotes(self, symbols: Union[str, Iterable[str]]) -> List[Quote]:
        return cast(List[Quote], (await self._http.get(f"{self._base}/quotes", symbols=b.csv(symbols)))["data"])

    async def candles(self, symbol: str, timeframe: Timeframe, *, limit: Optional[int] = None,
                      from_: Optional[Time] = None, to: Optional[Time] = None) -> Candles:
        return cast(Candles, await self._http.get(
            f"{self._base}/candles", symbol=symbol, timeframe=timeframe, limit=limit, **{"from": b.iso(from_), "to": b.iso(to)},
        ))

    async def stats(self, *, from_: Optional[Time] = None, to: Optional[Time] = None) -> Stats:
        """Trading statistics for a period (default: the last 30 days)."""
        return cast(Stats, await self._http.get(f"{self._base}/stats", **{"from": b.iso(from_), "to": b.iso(to)}))

    async def risk(self) -> Risk:
        """The account's risk rules and how close it is to each limit."""
        return cast(Risk, await self._http.get(f"{self._base}/risk"))

    async def set_risk(self, *, daily_loss: Optional[Mapping[str, Any]] = None, max_drawdown: Optional[Mapping[str, Any]] = None,
                       profit_target: Optional[Mapping[str, Any]] = None, starting_balance: Optional[float] = None,
                       day_starts_at: Optional[int] = None, time_zone: Optional[str] = None, action: Optional[str] = None) -> Risk:
        """Sets or replaces the risk rules (see ``AccountHandle.set_risk``)."""
        return cast(Risk, await self._http.request(RequestSpec("PUT", f"{self._base}/risk", body=b.risk_body(daily_loss, max_drawdown, profit_target, starting_balance, day_starts_at, time_zone, action), retry="safe")))

    async def delete_risk(self) -> None:
        """Removes the rules (this also ends a breach)."""
        await self._http.request(RequestSpec("DELETE", f"{self._base}/risk", retry="safe"))

    async def reset_risk(self) -> Risk:
        """Ends a breach and starts measuring again from the account as it is now."""
        return cast(Risk, await self._http.request(RequestSpec("POST", f"{self._base}/risk/reset", body={}, retry="never")))

    async def symbols(self, search: Optional[str] = None) -> List[SymbolSpec]:
        return cast(List[SymbolSpec], (await self._http.get(f"{self._base}/symbols", search=search))["data"])

    async def place_order(
        self, symbol: str, side: str, volume: float, *, type: str = "market", price: Optional[float] = None,
        sl: Optional[float] = None, tp: Optional[float] = None, deviation: Optional[int] = None,
        expiration: Optional[Time] = None, comment: Optional[str] = None, client_ref: Optional[str] = None,
        adjust_stops: bool = False, idempotency_key: Optional[str] = None,
    ) -> Order:
        body = b.place_body(symbol, side, volume, type, price, sl, tp, deviation, expiration, comment, client_ref, adjust_stops)
        return await self._trade("POST", "/orders", body, idempotency_key)

    async def close_position(self, ticket: int, *, volume: Optional[float] = None, comment: Optional[str] = None,
                             idempotency_key: Optional[str] = None) -> Order:
        return await self._trade("POST", f"/positions/{b.ticket_str(ticket)}/close", b.close_body(volume, comment), idempotency_key)

    async def modify_position(self, ticket: int, *, sl: Optional[float] = UNSET, tp: Optional[float] = UNSET,
                              adjust_stops: bool = False, idempotency_key: Optional[str] = None) -> Order:
        return await self._trade("PATCH", f"/positions/{b.ticket_str(ticket)}", b.modify_body(adjust_stops, sl=sl, tp=tp), idempotency_key)

    async def modify_order(self, ticket: int, *, price: Optional[float] = UNSET, sl: Optional[float] = UNSET,
                           tp: Optional[float] = UNSET, expiration: Optional[Time] = UNSET,
                           adjust_stops: bool = False, idempotency_key: Optional[str] = None) -> Order:
        body = b.modify_body(adjust_stops, price=price, sl=sl, tp=tp, expiration=expiration)
        return await self._trade("PATCH", f"/orders/{b.ticket_str(ticket)}", body, idempotency_key)

    async def cancel_order(self, ticket: int, *, idempotency_key: Optional[str] = None) -> Order:
        return await self._trade("DELETE", f"/orders/{b.ticket_str(ticket)}", None, idempotency_key)

    async def get_order(self, order_id: str) -> Order:
        return cast(Order, await self._http.get(f"{self._base}/orders/{b.seg(order_id)}"))

    async def wait_for_order(self, order_id: str, *, timeout: float = 120.0, interval: float = 2.0) -> Order:
        deadline = time.monotonic() + timeout
        while True:
            o = await self.get_order(order_id)
            if o["status"] not in ("pending", "sent", "unknown") or time.monotonic() >= deadline:
                return o
            await asyncio.sleep(interval)

    async def _trade(self, method: str, path: str, body: Any, key: Optional[str]) -> Order:
        spec = RequestSpec(method, self._base + path, body=body, idempotency_key=b.new_key(key), retry="idempotent")
        return cast(Order, await self._http.request(spec))

    def stream(
        self, symbols: Optional[Iterable[str]] = None, *, on_tick: Handler = None, on_account: Handler = None,
        on_positions: Handler = None, on_orders: Handler = None, on_status: Handler = None, on_subscribed: Handler = None, on_risk: Handler = None,
        on_event: Optional[Callable[[Event], Any]] = None, on_error: Optional[Callable[[ZetaError, bool], Any]] = None,
        max_reconnect_delay: float = 30.0, idle_timeout: float = 45.0,
    ) -> "AsyncStream":
        """``async for ev in acc.stream(["EURUSD"]): ...`` or callbacks plus ``await stream.run()``."""
        handlers = {"on_tick": on_tick, "on_account": on_account, "on_positions": on_positions, "on_orders": on_orders,
                    "on_status": on_status, "on_subscribed": on_subscribed, "on_risk": on_risk, "on_event": on_event}
        return AsyncStream(self._http, f"{self._base}/stream", b.stream_params(symbols), handlers, on_error, max_reconnect_delay, idle_timeout)


class AsyncStream:
    def __init__(self, http: _AsyncHttp, path: str, params: Dict[str, Any], handlers: Dict[str, Any],
                 on_error: Optional[Callable[[ZetaError, bool], Any]], max_delay: float, idle_timeout: float) -> None:
        self._http = http
        self._path = path
        self._params = params
        self._handlers = handlers
        self._on_error = on_error
        self._max_delay = max_delay
        self._idle = idle_timeout
        self._closed = asyncio.Event()

    @property
    def closed(self) -> bool:
        return self._closed.is_set()

    def close(self) -> None:
        """Ends the stream after the current event (cancel the task running it to stop at once)."""
        self._closed.set()

    async def aclose(self) -> None:
        self.close()

    async def __aenter__(self) -> "AsyncStream":
        return self

    async def __aexit__(self, *exc: Any) -> None:
        self.close()

    async def run(self) -> None:
        async for _ in self:
            pass

    def _report(self, err: ZetaError, will_retry: bool) -> None:
        if self._on_error and not (self.closed and will_retry):
            try:
                self._on_error(err, will_retry)
            except Exception:
                pass

    async def __aiter__(self) -> AsyncIterator[Event]:
        attempt = 0
        retry_s = 1.0
        while not self.closed:
            pending: List[SseMessage] = []
            parser = SseParser(pending.append)
            try:
                async with self._http.client.stream(
                    "GET", self._http.base_url + self._path, params=self._params or None,
                    headers={**b.headers(self._http.api_key, accept="text/event-stream"), "Cache-Control": "no-cache"},
                    timeout=httpx.Timeout(self._http.timeout, read=self._idle),
                ) as resp:
                    if resp.status_code != 200:
                        await resp.aread()
                        try:
                            body = resp.json()
                        except ValueError:
                            body = None
                        err = error_from_response(resp.status_code, body, resp.headers.get("x-request-id"))
                        if resp.status_code in b.FATAL_STREAM_STATUS:
                            self._report(err, False)
                            break
                        raise err
                    got = False
                    async for chunk in resp.aiter_text():
                        parser.push(chunk)
                        if parser.retry_ms is not None:
                            retry_s = parser.retry_ms / 1000
                        while pending:
                            m = pending.pop(0)
                            if not got:
                                got, attempt = True, 0
                            ev = self._event(m)
                            if ev is not None and not self.closed:
                                yield ev
                        if self.closed:
                            break
                    if not self.closed:
                        self._report(ZetaError(0, "connection_lost", "The stream ended"), True)
            except ZetaError as err:
                self._report(err, True)
            except (httpx.TransportError, httpx.StreamError) as e:
                if self.closed:
                    break
                self._report(b.transport_error(e), True)
            if self.closed:
                break
            try:
                await asyncio.wait_for(self._closed.wait(), b.backoff(attempt, max(retry_s, 0.05), self._max_delay))
            except asyncio.TimeoutError:
                pass
            attempt += 1

    def _event(self, m: SseMessage) -> Optional[Event]:
        try:
            data = json.loads(m.data)
        except ValueError:
            self._report(ZetaError(0, "invalid_event", f'Event "{m.event}" is not JSON'), True)
            return None
        ev = Event(m.event, data)
        try:
            b.dispatch(self._handlers, ev)
        except Exception as e:
            err = ZetaError(0, "handler_error", str(e))
            err.__cause__ = e
            self._report(err, True)
        return ev
