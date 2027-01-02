"""The asyncio client: the same surface as ``Zeta``, with ``await``."""

from __future__ import annotations

import asyncio
import json
import time
from typing import Any, AsyncIterator, Callable, Dict, Iterable, List, Mapping, Optional, Set, Union, cast

import httpx

from . import _base as b
from ._base import UNSET, RequestSpec, Time
from ._errors import ZetaError, error_from_response
from ._sse import Event, SseMessage, SseParser
from ._types import (
    ApiKey, CreatedApiKey, Me, ConnectLink, ConnectLinkPage, CreatedConnectLink,
    Ticks, Account, AccountPage, BulkAnswer, Broker, Candles, CopyEvent, CopyLink, CopySizing, Deals, Stats, Risk, InfoSnapshot, Order, OrdersSnapshot, PositionsSnapshot, Quote, SymbolSpec, CloseAllResult, HistoryOrders,
    Settings, Timeframe, Usage, MarginEstimate, ServerTime, Side, TrailingStop,
    Balance, OrderType, QuotesAnswer, StopUnits, TrailingUnits,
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
                content=b.encode_body(spec.body), headers=b.headers(self.api_key, spec), timeout=spec.timeout or self.timeout,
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
        self.keys = AsyncKeys(self._http)
        self.connect_links = AsyncConnectLinks(self._http)

    def account(self, account_id: str) -> "AsyncAccountHandle":
        return AsyncAccountHandle(self._http, account_id)

    async def usage(self, from_: Optional[Time] = None, to: Optional[Time] = None) -> Usage:
        return cast(Usage, await self._http.get("/v1/usage", **{"from": b.day(from_), "to": b.day(to)}))

    async def me(self) -> Me:
        """The workspace and the key behind your API key: its scope, the accounts it is limited to
        (``accountIds``, empty = every account) and when it expires."""
        return cast(Me, await self._http.get("/v1/me"))

    async def balance(self) -> Balance:
        """The workspace's prepaid credit and the hours it lasts (see ``Zeta.balance``)."""
        return cast(Balance, await self._http.get("/v1/balance"))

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


class AsyncKeys:
    """Keys limited to accounts (``zeta.keys``), for a platform with its own customers. Your server
    makes a key for one customer's account (or up to 50) and hands it to that customer's browser or
    app; your own key never leaves your server. Such a key reads those accounts, follows their live
    stream, trades on them (unless ``read_only``) and wakes them. Everything else, putting an
    account to sleep included, raises ``ZetaError`` ``account_key`` (403), and any other account
    ``not_found`` (404).

    Call these with a ``full`` key for the whole workspace: a read-only key and a limited key cannot."""

    def __init__(self, http: _AsyncHttp) -> None:
        self._http = http

    async def create(self, name: str, account_ids: Iterable[str], *, scope: Optional[str] = None,
               expires_in_minutes: Optional[int] = None, expires_at: Optional[Time] = None) -> CreatedApiKey:
        """Makes a key for ``account_ids`` (1 to 50). ``scope``: "full" (default) or "read_only".

        It expires after one day unless ``expires_in_minutes`` or ``expires_at`` (a datetime or an
        ISO string; pass one, not both) says otherwise, at most 30 days. The full key is in
        ``key``, in this answer only."""
        body = b.key_body(name, account_ids, scope, expires_in_minutes, expires_at)
        return cast(CreatedApiKey, await self._http.request(RequestSpec("POST", "/v1/keys", body=body, retry="never")))

    async def list(self, *, account_id: Optional[str] = None) -> List[ApiKey]:
        """The keys limited to accounts that still work, newest first (at most 500)."""
        return cast(List[ApiKey], (await self._http.get("/v1/keys", accountId=account_id))["data"])

    async def revoke(self, key_id: str) -> None:
        """Revokes a key by its ``id`` (not the key itself): requests with it answer 401 from now
        on and its live streams end. Safe to repeat."""
        await self._http.request(RequestSpec("DELETE", f"/v1/keys/{b.seg(key_id)}", retry="safe"))


class AsyncConnectLinks:
    """Connect links (``zeta.connect_links``), for a platform whose customers bring their own
    MetaTrader accounts. Your server makes a link and sends its ``url`` to the customer; the page
    on zetaapi.cloud asks for the account number, the server and the password. The password goes
    from the customer's browser to Zeta: it never passes through your servers, and nothing returns it.

    A link adds one account, once. A key limited to some accounts cannot make or see links
    (``ZetaError`` ``account_key``, 403); a read-only key can list them."""

    def __init__(self, http: _AsyncHttp) -> None:
        self._http = http

    async def create(self, *, account_id: Optional[str] = None, platform: Optional[str] = None, server: Optional[str] = None,
               login: Optional[int] = None, read_only: Optional[bool] = None, external_ref: Optional[str] = None,
               tags: Optional[Iterable[str]] = None, expires_in_minutes: Optional[int] = None,
               return_url: Optional[str] = None) -> CreatedConnectLink:
        """Makes a link. Fix what you already know (``login``, ``server``, ``platform``) and your
        customer cannot change it; what is left out, they type.

        account_id: ask for a new password for this account of yours instead of adding one (only
        ``expires_in_minutes`` and ``return_url`` may come with it).
        read_only=True: the page asks for the investor (read-only) password.
        external_ref, tags: put on the account that is added.
        expires_in_minutes: 5 to 43,200 (30 days); default 7 days.
        return_url: an https address of yours; once connected, the page shows a button back to it.
        The address is in ``url``, in this answer only."""
        body = b.connect_link_body(account_id, platform, server, login, read_only, external_ref, tags, expires_in_minutes, return_url)
        return cast(CreatedConnectLink, await self._http.request(RequestSpec("POST", "/v1/connect-links", body=body, retry="never")))

    async def list(self, *, limit: Optional[int] = None, cursor: Optional[str] = None) -> ConnectLinkPage:
        """One page of your links, newest first. Follow ``nextCursor`` for the next page."""
        return cast(ConnectLinkPage, await self._http.get("/v1/connect-links", limit=limit, cursor=cursor))

    async def get(self, link_id: str) -> ConnectLink:
        """One link: its ``status``, and ``accountId`` from the moment details were typed."""
        return cast(ConnectLink, await self._http.get(f"/v1/connect-links/{b.seg(link_id)}"))

    async def revoke(self, link_id: str) -> None:
        """Revokes a link by its ``id``: its page stops working. An account it already connected
        stays. Safe to repeat."""
        await self._http.request(RequestSpec("DELETE", f"/v1/connect-links/{b.seg(link_id)}", retry="safe"))

    async def wait_until_done(self, link_id: str, *, timeout: float = 600.0, interval: float = 3.0) -> ConnectLink:
        """Polls until the link is no longer "open" or "connecting", and returns it: "connected"
        (read ``accountId``), "refused" (see ``lastError``; your customer can still correct the
        details on the same page), "used_up", "expired" or "revoked". Raises ZetaError timeout
        (the link is in ``details["link"]``)."""
        deadline = time.monotonic() + timeout
        while True:
            link = await self.get(link_id)
            if b.connect_link_done(link):
                return link
            left = deadline - time.monotonic()
            if left <= 0:
                raise ZetaError(0, "timeout", f"Connect link still \"{link.get('status')}\" after the timeout", {"link": dict(link)})
            await asyncio.sleep(min(interval, left))


class AsyncAccounts:
    def __init__(self, http: _AsyncHttp) -> None:
        self._http = http

    async def create(self, login: int, password: str, server: str, *, platform: Optional[str] = None,
                     external_ref: Optional[str] = None, read_only: Optional[bool] = None,
                     sleep_after_minutes: Optional[int] = None, tags: Optional[Iterable[str]] = None) -> Account:
        body = b.account_body(login, password, server, platform, external_ref, read_only, sleep_after_minutes, tags)
        return cast(Account, await self._http.request(RequestSpec("POST", "/v1/accounts", body=body, retry="never")))

    async def list(self, *, limit: Optional[int] = None, cursor: Optional[str] = None, external_ref: Optional[str] = None,
                   tag: Union[str, Iterable[str], None] = None, status: Optional[str] = None) -> AccountPage:
        """One page of accounts. tag: only accounts that carry it (several: all of them; an empty
        one raises ZetaError validation_failed).
        status: only accounts in this status, e.g. "sleeping" or "auth_failed"."""
        return cast(AccountPage, await self._http.get("/v1/accounts", limit=limit, cursor=cursor, externalRef=external_ref,
                                                      tag=b.tag_filter(tag), status=status))

    async def list_all(self, *, limit: Optional[int] = None, external_ref: Optional[str] = None,
                       tag: Union[str, Iterable[str], None] = None, status: Optional[str] = None) -> AsyncIterator[Account]:
        if tag is not None:
            tag = b.tag_filter(tag)  # an iterator must not be used up by the first page
        cursor: Optional[str] = None
        while True:
            page = await self.list(limit=limit, cursor=cursor, external_ref=external_ref, tag=tag, status=status)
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

    async def update(self, account_id: str, *, sleep_after_minutes: Optional[int] = UNSET,
                     tags: Optional[Iterable[str]] = UNSET) -> Account:
        """Changes the account's own settings (idle timeout, tags); what is not given stays as it is."""
        body = b.account_update_body(sleep_after_minutes, tags)
        return cast(Account, await self._http.request(RequestSpec("PATCH", f"/v1/accounts/{b.seg(account_id)}", body=body, retry="never")))

    async def set_tags(self, account_id: str, tags: Iterable[str]) -> Account:
        """Replaces the account's tags ([] removes them all)."""
        return await self.update(account_id, tags=tags)

    async def sleep(self, account_id: str) -> Account:
        """Puts the account to sleep now; connected time stops counting. Safe to repeat."""
        return cast(Account, await self._http.request(
            RequestSpec("POST", f"/v1/accounts/{b.seg(account_id)}/sleep", body={}, retry="safe")))

    async def wake(self, account_id: str) -> Account:
        """Wakes a sleeping account now; one that is not asleep is returned unchanged. Safe to repeat."""
        return cast(Account, await self._http.request(
            RequestSpec("POST", f"/v1/accounts/{b.seg(account_id)}/wake", body={}, retry="safe")))

    async def bulk_add(self, accounts: Iterable[Mapping[str, Any]]) -> BulkAnswer:
        """Adds 1 to 100 accounts in one call (see Accounts.bulk_add). Not sent twice."""
        return cast(BulkAnswer, await self._http.request(
            RequestSpec("POST", "/v1/bulk/accounts", body=b.bulk_add_body(accounts), retry="never")))

    async def bulk_wake(self, *, account_ids: Optional[Iterable[str]] = None, tag: Optional[str] = None,
                        cursor: Optional[str] = None) -> BulkAnswer:
        """Wakes many sleeping accounts: by id, or every one that carries a tag (see Accounts.bulk_wake)."""
        body = b.bulk_select_body(account_ids, tag, cursor)
        return cast(BulkAnswer, await self._http.request(RequestSpec("POST", "/v1/bulk/accounts/wake", body=body, retry="safe")))

    async def bulk_sleep(self, *, account_ids: Optional[Iterable[str]] = None, tag: Optional[str] = None,
                         cursor: Optional[str] = None) -> BulkAnswer:
        """Puts many accounts to sleep now: by id, or every one that carries a tag (see Accounts.bulk_sleep)."""
        body = b.bulk_select_body(account_ids, tag, cursor)
        return cast(BulkAnswer, await self._http.request(RequestSpec("POST", "/v1/bulk/accounts/sleep", body=body, retry="safe")))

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

    async def deals(self, *, from_: Optional[Time] = None, to: Optional[Time] = None, limit: Optional[int] = None,
              position: Optional[int] = None, order: Optional[int] = None) -> Deals:
        """Executed deals, oldest first. By period (default: the last 7 days, at most 90), or with ``position`` or
        ``order`` (a ticket, not both) only the deals of that position or order, from any time."""
        return cast(Deals, await self._http.get(
            f"{self._base}/history/deals", **{"from": b.iso(from_), "to": b.iso(to), "limit": limit, "position": position, "order": order},
        ))

    async def orders(self, *, from_: Optional[Time] = None, to: Optional[Time] = None, limit: Optional[int] = None,
               position: Optional[int] = None, order: Optional[int] = None) -> HistoryOrders:
        """Finished orders (filled, cancelled, expired or rejected), oldest first by the time they were finished.
        By period (default: the last 7 days, at most 90), or with ``position`` or ``order`` (a ticket, not both)
        only the orders of that position, or that one order, from any time. Orders still waiting: ``acc.orders()``."""
        return cast(HistoryOrders, await self._http.get(
            f"{self._base}/history/orders", **{"from": b.iso(from_), "to": b.iso(to), "limit": limit, "position": position, "order": order},
        ))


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

    async def wake(self) -> Account:
        """Wakes the account now (see AsyncAccounts.wake)."""
        return await AsyncAccounts(self._http).wake(self.id)

    async def info(self) -> InfoSnapshot:
        return cast(InfoSnapshot, await self._http.get(f"{self._base}/info"))

    async def positions(self) -> PositionsSnapshot:
        return cast(PositionsSnapshot, await self._http.get(f"{self._base}/positions"))

    async def orders(self) -> OrdersSnapshot:
        return cast(OrdersSnapshot, await self._http.get(f"{self._base}/orders"))

    async def quotes(self, symbols: Union[str, Iterable[str]]) -> List[Quote]:
        return cast(List[Quote], (await self._http.get(f"{self._base}/quotes", symbols=b.csv(symbols)))["data"])

    async def quotes_answer(self, symbols: Union[str, Iterable[str]]) -> QuotesAnswer:
        """The whole answer of ``quotes``, with ``missing`` (see ``AccountHandle.quotes_answer``)."""
        return cast(QuotesAnswer, await self._http.get(f"{self._base}/quotes", symbols=b.csv(symbols)))

    async def margin(self, symbol: str, side: Side, volume: float, *, price: Optional[float] = None) -> MarginEstimate:
        """The margin an order would need, before it is sent: ``margin`` (account currency), ``price`` (the price
        it was worked out at), ``freeMargin``, ``freeMarginAfter`` and ``enough``. Worked out by the account's
        terminal; nothing is sent to the broker. ``price``: for a pending order; default the current ask (buy) or
        bid (sell). MT4 always uses the current price. A broker that raises its margin at times (weekends, news)
        may take more when the order is placed."""
        return cast(MarginEstimate, await self._http.get(f"{self._base}/margin", symbol=symbol, side=side, volume=volume, price=price))

    async def server_time(self) -> ServerTime:
        """The time now (``time``, real UTC) and what the broker's trade server shows for it (``brokerTime``,
        ``offsetSeconds``). Every time in the API is already real UTC: use this to match a broker statement or
        the MetaTrader window."""
        return cast(ServerTime, await self._http.get(f"{self._base}/server-time"))

    async def candles(self, symbol: str, timeframe: Timeframe, *, limit: Optional[int] = None,
                      from_: Optional[Time] = None, to: Optional[Time] = None) -> Candles:
        return cast(Candles, await self._http.get(
            f"{self._base}/candles", symbol=symbol, timeframe=timeframe, limit=limit, **{"from": b.iso(from_), "to": b.iso(to)},
        ))

    async def ticks(self, symbol: str, *, from_: Time, to: Optional[Time] = None, limit: Optional[int] = None) -> Ticks:
        """Tick history (MT5), oldest first, in ``["data"]``: the first ``limit`` ticks from ``from_`` on
        (at most 30 days ago). While ``["truncated"]``, pass ``["nextFrom"]`` as ``from_`` for the next page."""
        return cast(Ticks, await self._http.get(
            f"{self._base}/ticks", symbol=symbol, limit=limit, **{"from": b.iso(from_), "to": b.iso(to)},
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

    async def set_trailing_stop(self, ticket: int, distance: float, *, units: Optional[TrailingUnits] = None,
                                activate_after: Optional[float] = None, step: Optional[float] = None) -> TrailingStop:
        """Sets or replaces the trailing stop of an open position (see ``AccountHandle.set_trailing_stop``)."""
        return cast(TrailingStop, await self._http.request(RequestSpec(
            "PUT", f"{self._base}/positions/{b.ticket_str(ticket)}/trailing-stop", body=b.trailing_body(distance, units, activate_after, step), retry="safe")))

    async def trailing_stop(self, ticket: int) -> TrailingStop:
        """The trailing stop of a position. Raises ZetaError not_found (404) when it has none."""
        return cast(TrailingStop, await self._http.get(f"{self._base}/positions/{b.ticket_str(ticket)}/trailing-stop"))

    async def trailing_stops(self) -> List[TrailingStop]:
        """The trailing stops of the account, one per position that has one."""
        return cast(List[TrailingStop], (await self._http.get(f"{self._base}/trailing-stops"))["data"])

    async def remove_trailing_stop(self, ticket: int) -> None:
        """Stops trailing. The stop loss stays at the broker where it is."""
        await self._http.request(RequestSpec("DELETE", f"{self._base}/positions/{b.ticket_str(ticket)}/trailing-stop", retry="never"))

    async def symbols(self, search: Optional[str] = None) -> List[SymbolSpec]:
        return cast(List[SymbolSpec], (await self._http.get(f"{self._base}/symbols", search=search))["data"])

    async def place_order(
        self, symbol: str, side: Side, volume: float, *, type: OrderType = "market", price: Optional[float] = None,
        sl: Optional[float] = None, tp: Optional[float] = None, deviation: Optional[int] = None,
        expiration: Optional[Time] = None, comment: Optional[str] = None, client_ref: Optional[str] = None,
        adjust_stops: bool = False, stop_limit_price: Optional[float] = None,
        sl_units: Optional[StopUnits] = None, tp_units: Optional[StopUnits] = None, idempotency_key: Optional[str] = None,
    ) -> Order:
        body = b.place_body(symbol, side, volume, type, price, sl, tp, deviation, expiration, comment, client_ref, adjust_stops,
                            stop_limit_price, sl_units, tp_units)
        return await self._trade("POST", "/orders", body, idempotency_key)

    async def close_position(self, ticket: int, *, volume: Optional[float] = None, comment: Optional[str] = None,
                             idempotency_key: Optional[str] = None) -> Order:
        return await self._trade("POST", f"/positions/{b.ticket_str(ticket)}/close", b.close_body(volume, comment), idempotency_key)

    async def close_position_by(self, ticket: int, by: int, *, idempotency_key: Optional[str] = None) -> Order:
        """Closes a position against an opposite position of the same symbol (see AccountHandle.close_position_by)."""
        return await self._trade("POST", f"/positions/{b.ticket_str(ticket)}/close-by", {"by": b.by_ticket(by)}, idempotency_key)

    async def close_all_positions(self, *, symbol: Optional[str] = None, side: Optional[Side] = None, comment: Optional[str] = None,
                                  idempotency_key: Optional[str] = None) -> CloseAllResult:
        """Closes every open position, or those of one symbol and/or side (see AccountHandle.close_all_positions)."""
        spec = RequestSpec("POST", f"{self._base}/positions/close", body=b.close_all_body(symbol, side, comment),
                           idempotency_key=b.new_key(idempotency_key), retry="idempotent",
                           timeout=max(self._http.timeout, b.CLOSE_ALL_TIMEOUT))
        return cast(CloseAllResult, await self._http.request(spec))

    async def modify_position(self, ticket: int, *, sl: Optional[float] = UNSET, tp: Optional[float] = UNSET,
                              adjust_stops: bool = False, sl_units: Optional[StopUnits] = None, tp_units: Optional[StopUnits] = None,
                              idempotency_key: Optional[str] = None) -> Order:
        return await self._trade("PATCH", f"/positions/{b.ticket_str(ticket)}", b.modify_body(adjust_stops, sl_units, tp_units, sl=sl, tp=tp), idempotency_key)

    async def modify_order(self, ticket: int, *, price: float = UNSET, sl: Optional[float] = UNSET,
                           tp: Optional[float] = UNSET, expiration: Optional[Time] = UNSET,
                           adjust_stops: bool = False, stop_limit_price: float = UNSET,
                           sl_units: Optional[StopUnits] = None, tp_units: Optional[StopUnits] = None, idempotency_key: Optional[str] = None) -> Order:
        """Changes a pending order (see ``AccountHandle.modify_order``); ``price`` and ``stop_limit_price`` cannot be None."""
        b.not_none(price=price, stop_limit_price=stop_limit_price)
        body = b.modify_body(adjust_stops, sl_units, tp_units, price=price, stopLimitPrice=stop_limit_price, sl=sl, tp=tp, expiration=expiration)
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
        self, symbols: Optional[Iterable[str]] = None, *, candles: Optional[Iterable[Timeframe]] = None, deals: bool = False,
        on_tick: Handler = None, on_account: Handler = None,
        on_positions: Handler = None, on_orders: Handler = None, on_status: Handler = None, on_subscribed: Handler = None, on_risk: Handler = None,
        on_candle: Handler = None, on_deal: Handler = None, on_copy: Handler = None,
        on_event: Optional[Callable[[Event], Any]] = None, on_error: Optional[Callable[[ZetaError, bool], Any]] = None,
        max_reconnect_delay: float = 30.0, idle_timeout: float = 45.0,
    ) -> "AsyncStream":
        """``async for ev in acc.stream(["EURUSD"]): ...`` or callbacks plus ``await stream.run()``.

        ``candles=["M1", "H1"]`` adds ``candle`` events (``LiveCandle``) for every symbol given: up to 3
        timeframes, symbols times timeframes at most 20. ``deals=True`` adds a ``deal`` event (``Deal``) for
        every deal made while the stream is open. ``on_copy`` gets the ``copy`` events (``CopyEvent``) of an
        account that is in a copy link. A stream that is refused (400, 401, 403, 404) ends: ``on_error``
        is called with ``will_retry`` False, or, when no ``on_error`` was given, the ``ZetaError`` is raised.
        A handler may be a coroutine function: it is run as a task.
        """
        handlers = {"on_tick": on_tick, "on_account": on_account, "on_positions": on_positions, "on_orders": on_orders,
                    "on_status": on_status, "on_subscribed": on_subscribed, "on_risk": on_risk,
                    "on_candle": on_candle, "on_deal": on_deal, "on_copy": on_copy, "on_event": on_event}
        return AsyncStream(self._http, f"{self._base}/stream", b.stream_params(symbols, candles, deals), handlers, on_error, max_reconnect_delay, idle_timeout)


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
        self._tasks: Set["asyncio.Future[Any]"] = set()  # handlers that returned a coroutine, until they are done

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
                b.spawn(self._on_error(err, will_retry), self._tasks, lambda e: None)
            except Exception:
                pass

    def _handler_failed(self, e: BaseException) -> None:
        self._report(b.handler_error(e), True)

    async def __aiter__(self) -> AsyncIterator[Event]:
        attempt = 0
        retry_s = 1.0
        fatal: Optional[ZetaError] = None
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
                            if self._on_error is None:
                                fatal = err  # nobody was told: raised below, once the connection is closed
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
        if fatal is not None:
            raise fatal

    def _event(self, m: SseMessage) -> Optional[Event]:
        try:
            data = json.loads(m.data)
        except ValueError:
            self._report(ZetaError(0, "invalid_event", f'Event "{m.event}" is not JSON'), True)
            return None
        ev = Event(m.event, data)
        try:
            b.dispatch(self._handlers, ev, lambda r: b.spawn(r, self._tasks, self._handler_failed))
        except Exception as e:
            self._handler_failed(e)
        return ev
