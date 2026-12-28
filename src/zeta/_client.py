"""The synchronous client."""

from __future__ import annotations

import threading
import time
from typing import Any, Callable, Dict, Iterable, Iterator, List, Mapping, Optional, Union, cast

import httpx

from . import _base as b
from ._base import UNSET, RequestSpec, Time
from ._errors import ZetaError, error_from_response
from ._sse import Event, SseMessage, SseParser
from ._types import (
    Account, AccountInfo, AccountPage, Broker, Candles, CopyEvent, CopyLink, CopySizing, Deals, Stats, Risk, InfoSnapshot, Order, OrdersSnapshot, PositionsSnapshot,
    Quote, Settings, SymbolSpec, Timeframe, Usage,
)

Handler = Optional[Callable[[Any], None]]


class _Http:
    def __init__(self, api_key: str, base_url: str, max_retries: int, timeout: float, retry_base: float, retry_max: float,
                 http_client: Optional[httpx.Client], transport: Optional[httpx.BaseTransport]) -> None:
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.max_retries = max_retries
        self.timeout = timeout
        self.retry_base = retry_base
        self.retry_max = retry_max
        self._own = http_client is None
        self.client = http_client or httpx.Client(transport=transport, timeout=timeout)

    def request(self, spec: RequestSpec) -> Any:
        attempt = 0
        while True:
            try:
                return self._once(spec)
            except ZetaError as err:
                if attempt >= self.max_retries or not b.should_retry(spec.retry, err):
                    raise err.with_key(spec.idempotency_key) from err.__cause__
                time.sleep(b.retry_delay(attempt, err, self.retry_base, self.retry_max))
                attempt += 1

    def _once(self, spec: RequestSpec) -> Any:
        try:
            resp = self.client.request(
                spec.method, self.base_url + spec.path, params=spec.params or None,
                content=b.encode_body(spec.body), headers=b.headers(self.api_key, spec), timeout=self.timeout,
            )
        except httpx.TransportError as e:
            raise b.transport_error(e) from e
        return b.parse_response(resp)

    def get(self, path: str, **params: Any) -> Any:
        return self.request(RequestSpec("GET", path, b.params(**params), retry="safe"))

    def close(self) -> None:
        if self._own:
            self.client.close()


class Zeta:
    """The Zeta API client (synchronous).

    >>> zeta = Zeta(api_key="zk_...")
    >>> acc = zeta.account(account_id)
    >>> acc.place_order(symbol="EURUSD", side="buy", volume=0.01)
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
        http_client: Optional[httpx.Client] = None,
        transport: Optional[httpx.BaseTransport] = None,
    ) -> None:
        if not api_key:
            raise ZetaError(0, "missing_api_key", "api_key is required")
        self._http = _Http(api_key, base_url, max_retries, timeout, retry_base, retry_max, http_client, transport)
        self.accounts = Accounts(self._http)
        self.copy = Copy(self._http)

    def account(self, account_id: str) -> "AccountHandle":
        """A handle for one account's data, trading and stream. No request is made."""
        return AccountHandle(self._http, account_id)

    def usage(self, from_: Optional[Time] = None, to: Optional[Time] = None) -> Usage:
        """Daily usage (UTC days, at most 92; default the last 30)."""
        return cast(Usage, self._http.get("/v1/usage", **{"from": b.day(from_), "to": b.day(to)}))

    def me(self) -> Dict[str, Any]:
        return cast(Dict[str, Any], self._http.get("/v1/me"))

    def settings(self) -> Settings:
        """Workspace settings: the idle timeout in use and the range allowed."""
        return cast(Settings, self._http.get("/v1/settings"))

    def update_settings(self, *, sleep_after_minutes: Optional[int]) -> Settings:
        """Sets the workspace's idle timeout: minutes without a request before an account sleeps.

        None = back to the standard value. An account's own value (accounts.update) wins over it."""
        return cast(Settings, self._http.request(
            RequestSpec("PATCH", "/v1/settings", body={"sleepAfterMinutes": sleep_after_minutes}, retry="never")))

    def brokers(self) -> List[Broker]:
        return cast(List[Broker], self._http.get("/v1/brokers")["data"])

    def ws(self, **kwargs: Any) -> Any:
        """An asyncio WebSocket client (needs ``pip install zetaapi[ws]``); use it inside ``async with``."""
        from ._ws import ZetaSocket

        return ZetaSocket(self._http.api_key, self._http.base_url, **kwargs)

    def close(self) -> None:
        self._http.close()

    def __enter__(self) -> "Zeta":
        return self

    def __exit__(self, *exc: Any) -> None:
        self.close()


class Copy:
    """Copy links (``zeta.copy``): a link copies every trade of a master account to a follower
    account (open, partial closes, close, stop changes). Both accounts stay connected while the
    link is active. One master can have many followers, one link each."""

    def __init__(self, http: _Http) -> None:
        self._http = http

    def create(self, source_account_id: str, target_account_id: str, *, sizing: CopySizing,
               symbols: Optional[List[str]] = None, symbol_map: Optional[Dict[str, str]] = None, max_volume: Optional[float] = None,
               reverse: Optional[bool] = None, copy_stops: Optional[bool] = None, status: Optional[str] = None) -> CopyLink:
        """Links a master to a follower. Positions the master already holds are not copied.

        sizing: {"mode": "multiplier", "value": 0.5}, {"mode": "fixedLot", "value": 0.1} or {"mode": "balanceRatio"}."""
        body = {"sourceAccountId": source_account_id, "targetAccountId": target_account_id, "sizing": sizing, **b.params(
            symbols=symbols, symbolMap=symbol_map, maxVolume=max_volume, reverse=reverse, copyStops=copy_stops, status=status)}
        return cast(CopyLink, self._http.request(RequestSpec("POST", "/v1/copy/links", body=body, retry="never")))

    def list(self) -> List[CopyLink]:
        return cast(List[CopyLink], (self._http.get("/v1/copy/links"))["data"])

    def get(self, link_id: str) -> CopyLink:
        """The link, with ``positions``: the copies open now."""
        return cast(CopyLink, self._http.get(f"/v1/copy/links/{b.seg(link_id)}"))

    def update(self, link_id: str, *, sizing: Any = UNSET, symbols: Any = UNSET, symbol_map: Any = UNSET, max_volume: Any = UNSET,
               reverse: Any = UNSET, copy_stops: Any = UNSET, status: Any = UNSET) -> CopyLink:
        """Changes the settings given (None removes symbols, symbol_map or max_volume).

        status="paused" pauses the link, status="active" starts it again."""
        body = b.modify_body(sizing=sizing, symbols=symbols, symbolMap=symbol_map, maxVolume=max_volume, reverse=reverse,
                             copyStops=copy_stops, status=status)
        return cast(CopyLink, self._http.request(RequestSpec("PATCH", f"/v1/copy/links/{b.seg(link_id)}", body=body, retry="never")))

    def delete(self, link_id: str) -> None:
        """Ends the copying. Positions already copied stay open on the follower."""
        self._http.request(RequestSpec("DELETE", f"/v1/copy/links/{b.seg(link_id)}", retry="never"))

    def events(self, link_id: str, *, limit: Optional[int] = None) -> List[CopyEvent]:
        """What was copied and what was skipped, newest first (limit 1-200, default 50)."""
        return cast(List[CopyEvent], (self._http.get(f"/v1/copy/links/{b.seg(link_id)}/events", limit=limit))["data"])


class Accounts:
    def __init__(self, http: _Http) -> None:
        self._http = http

    def create(self, login: int, password: str, server: str, *, platform: Optional[str] = None, external_ref: Optional[str] = None,
                     read_only: Optional[bool] = None, sleep_after_minutes: Optional[int] = None) -> Account:
        """Adds an account. Returns at once with status "provisioning": see wait_until_connected.

        read_only=True: `password` is the investor password; the account can be read, never traded.
        sleep_after_minutes: this account's own idle timeout (default: the workspace's setting)."""
        body = {"login": login, "password": password, "server": server,
                **b.params(platform=platform, externalRef=external_ref, readOnly=read_only, sleepAfterMinutes=sleep_after_minutes)}
        return cast(Account, self._http.request(RequestSpec("POST", "/v1/accounts", body=body, retry="never")))

    def list(self, *, limit: Optional[int] = None, cursor: Optional[str] = None, external_ref: Optional[str] = None) -> AccountPage:
        return cast(AccountPage, self._http.get("/v1/accounts", limit=limit, cursor=cursor, externalRef=external_ref))

    def list_all(self, *, limit: Optional[int] = None, external_ref: Optional[str] = None) -> Iterator[Account]:
        """Every account, following nextCursor."""
        cursor: Optional[str] = None
        while True:
            page = self.list(limit=limit, cursor=cursor, external_ref=external_ref)
            yield from page["data"]
            cursor = page.get("nextCursor")
            if not cursor:
                return

    def get(self, account_id: str) -> Account:
        return cast(Account, self._http.get(f"/v1/accounts/{b.seg(account_id)}"))

    def update_credentials(self, account_id: str, password: str, *, server: Optional[str] = None, read_only: Optional[bool] = None) -> Account:
        body = {"password": password, **b.params(server=server, readOnly=read_only)}
        return cast(Account, self._http.request(RequestSpec("PATCH", f"/v1/accounts/{b.seg(account_id)}/credentials", body=body, retry="never")))

    def update(self, account_id: str, *, sleep_after_minutes: Optional[int]) -> Account:
        """Sets this account's own idle timeout in minutes; None = the workspace's setting."""
        return cast(Account, self._http.request(
            RequestSpec("PATCH", f"/v1/accounts/{b.seg(account_id)}", body={"sleepAfterMinutes": sleep_after_minutes}, retry="never")))

    def sleep(self, account_id: str) -> Account:
        """Puts the account to sleep now: its terminal closes and connected time stops counting.

        Positions, stop loss, take profit and pending orders stay at the broker. The next data or
        trading request wakes it. Safe to repeat; works with a read-only key. Raises ZetaError
        order_in_progress (an order is still being confirmed) or account_cannot_sleep (nothing runs)."""
        return cast(Account, self._http.request(RequestSpec("POST", f"/v1/accounts/{b.seg(account_id)}/sleep", body={}, retry="safe")))

    def delete(self, account_id: str) -> None:
        """Removes the account (its terminal stops; open positions stay open at the broker)."""
        self._http.request(RequestSpec("DELETE", f"/v1/accounts/{b.seg(account_id)}", retry="never"))

    def wait_until_connected(self, account_id: str, *, timeout: float = 600.0, interval: float = 3.0,
                             on_status: Optional[Callable[[Account], None]] = None) -> Account:
        """Polls until connected. Raises ZetaError auth_failed, account_stopped or timeout."""
        deadline = time.monotonic() + timeout
        while True:
            a = self.get(account_id)
            if on_status:
                on_status(a)
            if b.check_wait_status(a):
                return a
            left = deadline - time.monotonic()
            if left <= 0:
                raise ZetaError(0, "timeout", f"Account still \"{a.get('status')}\" after the timeout", {"account": dict(a)})
            time.sleep(min(interval, left))


class _History:
    def __init__(self, http: _Http, base: str) -> None:
        self._http = http
        self._base = base

    def deals(self, *, from_: Optional[Time] = None, to: Optional[Time] = None, limit: Optional[int] = None) -> Deals:
        return cast(Deals, self._http.get(f"{self._base}/history/deals", **{"from": b.iso(from_), "to": b.iso(to), "limit": limit}))


class AccountHandle:
    """One account: data, trading and live stream. Create it with ``zeta.account(id)``."""

    def __init__(self, http: _Http, account_id: str) -> None:
        self._http = http
        self.id = account_id
        self._base = f"/v1/accounts/{b.seg(account_id)}"
        self.history = _History(http, self._base)

    def get(self) -> Account:
        return cast(Account, self._http.get(self._base))

    def wait_until_connected(self, **kwargs: Any) -> Account:
        return Accounts(self._http).wait_until_connected(self.id, **kwargs)

    def sleep(self) -> Account:
        """Puts the account to sleep now (see Accounts.sleep)."""
        return Accounts(self._http).sleep(self.id)

    def info(self) -> InfoSnapshot:
        """``{"asOf", "stale", "data": {balance, equity, margin, ...}}``"""
        return cast(InfoSnapshot, self._http.get(f"{self._base}/info"))

    def positions(self) -> PositionsSnapshot:
        return cast(PositionsSnapshot, self._http.get(f"{self._base}/positions"))

    def orders(self) -> OrdersSnapshot:
        """Pending orders."""
        return cast(OrdersSnapshot, self._http.get(f"{self._base}/orders"))

    def quotes(self, symbols: Union[str, Iterable[str]]) -> List[Quote]:
        return cast(List[Quote], self._http.get(f"{self._base}/quotes", symbols=b.csv(symbols))["data"])

    def candles(self, symbol: str, timeframe: Timeframe, *, limit: Optional[int] = None,
                from_: Optional[Time] = None, to: Optional[Time] = None) -> Candles:
        """Price history bars, oldest first, in ``["data"]``."""
        return cast(Candles, self._http.get(
            f"{self._base}/candles", symbol=symbol, timeframe=timeframe, limit=limit, **{"from": b.iso(from_), "to": b.iso(to)},
        ))

    def stats(self, *, from_: Optional[Time] = None, to: Optional[Time] = None) -> Stats:
        """Trading statistics for a period (default: the last 30 days): profit, win rate, profit
        factor, drawdown, growth, per symbol and per day."""
        return cast(Stats, self._http.get(f"{self._base}/stats", **{"from": b.iso(from_), "to": b.iso(to)}))

    # ---- risk rules ----

    def risk(self) -> Risk:
        """The account's risk rules and how close it is to each limit (``rules`` and ``state`` are None when none are set)."""
        return cast(Risk, self._http.get(f"{self._base}/risk"))

    def set_risk(self, *, daily_loss: Optional[Mapping[str, Any]] = None, max_drawdown: Optional[Mapping[str, Any]] = None,
                 profit_target: Optional[Mapping[str, Any]] = None, starting_balance: Optional[float] = None,
                 day_starts_at: Optional[int] = None, time_zone: Optional[str] = None, action: Optional[str] = None) -> Risk:
        """Sets or replaces the rules Zeta API checks on every account update.

        Give at least one of ``daily_loss``, ``max_drawdown``, ``profit_target``, each as
        ``{"percent": 5}`` (of the starting balance) or ``{"amount": 5000}`` (account currency).
        ``daily_loss`` may add ``"reference"``: balance (default), equity or higher. ``max_drawdown``
        may add ``"mode"``: fixed (default) or trailing. ``action``: notify (default) or close_all
        (close every position, cancel pending orders, refuse new orders until the trading day ends
        or ``reset_risk()``). An account with rules stays connected, and connected time is billed."""
        return cast(Risk, self._http.request(RequestSpec("PUT", f"{self._base}/risk", body=b.risk_body(daily_loss, max_drawdown, profit_target, starting_balance, day_starts_at, time_zone, action), retry="safe")))

    def delete_risk(self) -> None:
        """Removes the rules (this also ends a breach). Nothing changes at the broker."""
        self._http.request(RequestSpec("DELETE", f"{self._base}/risk", retry="safe"))

    def reset_risk(self) -> Risk:
        """Ends a breach and starts measuring again from the account as it is now."""
        return cast(Risk, self._http.request(RequestSpec("POST", f"{self._base}/risk/reset", body={}, retry="never")))

    def symbols(self, search: Optional[str] = None) -> List[SymbolSpec]:
        return cast(List[SymbolSpec], self._http.get(f"{self._base}/symbols", search=search)["data"])

    # ---- trading ----

    def place_order(
        self, symbol: str, side: str, volume: float, *, type: str = "market", price: Optional[float] = None,
        sl: Optional[float] = None, tp: Optional[float] = None, deviation: Optional[int] = None,
        expiration: Optional[Time] = None, comment: Optional[str] = None, client_ref: Optional[str] = None,
        adjust_stops: bool = False, idempotency_key: Optional[str] = None,
    ) -> Order:
        """Places an order. An Idempotency-Key is generated unless given, and reused for every retry.
        Rejections raise ZetaError (``err.order`` has the record). Status "sent" / "unknown" = outcome
        not known yet: poll ``get_order(order["id"])``."""
        body = b.place_body(symbol, side, volume, type, price, sl, tp, deviation, expiration, comment, client_ref, adjust_stops)
        return self._trade("POST", "/orders", body, idempotency_key)

    def close_position(self, ticket: int, *, volume: Optional[float] = None, comment: Optional[str] = None,
                       idempotency_key: Optional[str] = None) -> Order:
        return self._trade("POST", f"/positions/{b.ticket_str(ticket)}/close", b.close_body(volume, comment), idempotency_key)

    def modify_position(self, ticket: int, *, sl: Optional[float] = UNSET, tp: Optional[float] = UNSET,
                        adjust_stops: bool = False, idempotency_key: Optional[str] = None) -> Order:
        """Changes SL / TP: not given = keep, None = remove. ``adjust_stops=True``: a level closer than
        the broker allows is placed at the closest allowed one instead of being refused."""
        return self._trade("PATCH", f"/positions/{b.ticket_str(ticket)}", b.modify_body(adjust_stops, sl=sl, tp=tp), idempotency_key)

    def modify_order(self, ticket: int, *, price: Optional[float] = UNSET, sl: Optional[float] = UNSET,
                     tp: Optional[float] = UNSET, expiration: Optional[Time] = UNSET, adjust_stops: bool = False, idempotency_key: Optional[str] = None) -> Order:
        body = b.modify_body(adjust_stops, price=price, sl=sl, tp=tp, expiration=expiration)
        return self._trade("PATCH", f"/orders/{b.ticket_str(ticket)}", body, idempotency_key)

    def cancel_order(self, ticket: int, *, idempotency_key: Optional[str] = None) -> Order:
        return self._trade("DELETE", f"/orders/{b.ticket_str(ticket)}", None, idempotency_key)

    def get_order(self, order_id: str) -> Order:
        return cast(Order, self._http.get(f"{self._base}/orders/{b.seg(order_id)}"))

    def wait_for_order(self, order_id: str, *, timeout: float = 120.0, interval: float = 2.0) -> Order:
        """Polls get_order until the outcome is known (not pending / sent / unknown) or the timeout."""
        deadline = time.monotonic() + timeout
        while True:
            o = self.get_order(order_id)
            if o["status"] not in ("pending", "sent", "unknown") or time.monotonic() >= deadline:
                return o
            time.sleep(interval)

    def _trade(self, method: str, path: str, body: Any, key: Optional[str]) -> Order:
        spec = RequestSpec(method, self._base + path, body=body, idempotency_key=b.new_key(key), retry="idempotent")
        return cast(Order, self._http.request(spec))

    # ---- streaming ----

    def stream(
        self, symbols: Optional[Iterable[str]] = None, *, on_tick: Handler = None, on_account: Handler = None,
        on_positions: Handler = None, on_orders: Handler = None, on_status: Handler = None, on_subscribed: Handler = None, on_risk: Handler = None,
        on_event: Optional[Callable[[Event], None]] = None, on_error: Optional[Callable[[ZetaError, bool], None]] = None,
        max_reconnect_delay: float = 30.0, idle_timeout: float = 45.0,
    ) -> "Stream":
        """Live events over Server-Sent Events, reconnecting by itself.

        Iterate it (``for ev in acc.stream(["EURUSD"]): ...``) and/or give callbacks and call ``run()``.
        """
        handlers = {"on_tick": on_tick, "on_account": on_account, "on_positions": on_positions, "on_orders": on_orders,
                    "on_status": on_status, "on_subscribed": on_subscribed, "on_risk": on_risk, "on_event": on_event}
        return Stream(self._http, f"{self._base}/stream", b.stream_params(symbols), handlers, on_error, max_reconnect_delay, idle_timeout)


class Stream:
    """A reconnecting SSE stream. Iterate for ``Event``s, or ``run()`` to just dispatch callbacks.
    ``close()`` (from any thread) ends it."""

    def __init__(self, http: _Http, path: str, params: Dict[str, Any], handlers: Dict[str, Any],
                 on_error: Optional[Callable[[ZetaError, bool], None]], max_delay: float, idle_timeout: float) -> None:
        self._http = http
        self._path = path
        self._params = params
        self._handlers = handlers
        self._on_error = on_error
        self._max_delay = max_delay
        self._idle = idle_timeout
        self._closed = threading.Event()
        self._resp: Optional[httpx.Response] = None
        self._lock = threading.Lock()

    def close(self) -> None:
        self._closed.set()
        with self._lock:
            resp = self._resp
        if resp is not None:
            try:
                resp.close()
            except Exception:  # pragma: no cover
                pass

    @property
    def closed(self) -> bool:
        return self._closed.is_set()

    def __enter__(self) -> "Stream":
        return self

    def __exit__(self, *exc: Any) -> None:
        self.close()

    def run(self) -> None:
        """Dispatches callbacks until close() or a fatal error."""
        for _ in self:
            pass

    def _report(self, err: ZetaError, will_retry: bool) -> None:
        if self._on_error and not (self.closed and will_retry):
            try:
                self._on_error(err, will_retry)
            except Exception:
                pass

    def __iter__(self) -> Iterator[Event]:
        attempt = 0
        retry_s = 1.0
        while not self.closed:
            pending: List[SseMessage] = []
            parser = SseParser(pending.append)
            try:
                with self._http.client.stream(
                    "GET", self._http.base_url + self._path, params=self._params or None,
                    headers={**b.headers(self._http.api_key, accept="text/event-stream"), "Cache-Control": "no-cache"},
                    timeout=httpx.Timeout(self._http.timeout, read=self._idle),
                ) as resp:
                    with self._lock:
                        self._resp = resp
                    if resp.status_code != 200:
                        resp.read()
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
                    for chunk in resp.iter_text():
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
            finally:
                with self._lock:
                    self._resp = None
            if self.closed:
                break
            self._closed.wait(b.backoff(attempt, max(retry_s, 0.05), self._max_delay))
            attempt += 1

    def _event(self, m: SseMessage) -> Optional[Event]:
        import json

        try:
            data = json.loads(m.data)
        except ValueError:
            self._report(ZetaError(0, "invalid_event", f'Event "{m.event}" is not JSON'), True)
            return None
        ev = Event(m.event, data)
        try:
            b.dispatch(self._handlers, ev)
        except Exception as e:  # a throwing callback must not kill the stream
            err = ZetaError(0, "handler_error", str(e))
            err.__cause__ = e
            self._report(err, True)
        return ev


__all__ = ["Zeta", "Accounts", "AccountHandle", "Stream", "AccountInfo"]
