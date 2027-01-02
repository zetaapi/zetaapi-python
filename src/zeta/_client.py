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
    ApiKey, CreatedApiKey, Me, ConnectLink, ConnectLinkPage, CreatedConnectLink,
    Ticks, Account, AccountInfo, AccountPage, BulkAnswer, Broker, Candles, CopyEvent, CopyLink, CopySizing, Deals, Stats, Risk, InfoSnapshot, Order, OrdersSnapshot, PositionsSnapshot, CloseAllResult, HistoryOrders,
    Quote, Settings, SymbolSpec, Timeframe, Usage, MarginEstimate, ServerTime, Side, TrailingStop,
    Balance, OrderType, QuotesAnswer, StopUnits, TrailingUnits,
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
                content=b.encode_body(spec.body), headers=b.headers(self.api_key, spec), timeout=spec.timeout or self.timeout,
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
        self.keys = Keys(self._http)
        self.connect_links = ConnectLinks(self._http)

    def account(self, account_id: str) -> "AccountHandle":
        """A handle for one account's data, trading and stream. No request is made."""
        return AccountHandle(self._http, account_id)

    def usage(self, from_: Optional[Time] = None, to: Optional[Time] = None) -> Usage:
        """Daily usage (UTC days, at most 92; default the last 30)."""
        return cast(Usage, self._http.get("/v1/usage", **{"from": b.day(from_), "to": b.day(to)}))

    def me(self) -> Me:
        """The workspace and the key behind your API key: its scope, the accounts it is limited to
        (``accountIds``, empty = every account) and when it expires."""
        return cast(Me, self._http.get("/v1/me"))

    def balance(self) -> Balance:
        """The workspace's prepaid credit: ``balanceUsd``, ``low``, ``perAccountHourUsd``,
        ``awakeAccounts``, ``hoursLeft`` and ``autoTopup``. Poll it about once a minute to warn or
        top up before accounts go to sleep; reading it never wakes an account. Works with a
        read-only key; not with a key limited to accounts."""
        return cast(Balance, self._http.get("/v1/balance"))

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


class Keys:
    """Keys limited to accounts (``zeta.keys``), for a platform with its own customers. Your server
    makes a key for one customer's account (or up to 50) and hands it to that customer's browser or
    app; your own key never leaves your server. Such a key reads those accounts, follows their live
    stream, trades on them (unless ``read_only``) and wakes them. Everything else, putting an
    account to sleep included, raises ``ZetaError`` ``account_key`` (403), and any other account
    ``not_found`` (404).

    Call these with a ``full`` key for the whole workspace: a read-only key and a limited key cannot."""

    def __init__(self, http: _Http) -> None:
        self._http = http

    def create(self, name: str, account_ids: Iterable[str], *, scope: Optional[str] = None,
               expires_in_minutes: Optional[int] = None, expires_at: Optional[Time] = None) -> CreatedApiKey:
        """Makes a key for ``account_ids`` (1 to 50). ``scope``: "full" (default) or "read_only".

        It expires after one day unless ``expires_in_minutes`` or ``expires_at`` (a datetime or an
        ISO string; pass one, not both) says otherwise, at most 30 days. The full key is in
        ``key``, in this answer only."""
        body = b.key_body(name, account_ids, scope, expires_in_minutes, expires_at)
        return cast(CreatedApiKey, self._http.request(RequestSpec("POST", "/v1/keys", body=body, retry="never")))

    def list(self, *, account_id: Optional[str] = None) -> List[ApiKey]:
        """The keys limited to accounts that still work, newest first (at most 500)."""
        return cast(List[ApiKey], (self._http.get("/v1/keys", accountId=account_id))["data"])

    def revoke(self, key_id: str) -> None:
        """Revokes a key by its ``id`` (not the key itself): requests with it answer 401 from now
        on and its live streams end. Safe to repeat."""
        self._http.request(RequestSpec("DELETE", f"/v1/keys/{b.seg(key_id)}", retry="safe"))


class ConnectLinks:
    """Connect links (``zeta.connect_links``), for a platform whose customers bring their own
    MetaTrader accounts. Your server makes a link and sends its ``url`` to the customer; the page
    on zetaapi.cloud asks for the account number, the server and the password. The password goes
    from the customer's browser to Zeta: it never passes through your servers, and nothing returns it.

    A link adds one account, once. A key limited to some accounts cannot make or see links
    (``ZetaError`` ``account_key``, 403); a read-only key can list them."""

    def __init__(self, http: _Http) -> None:
        self._http = http

    def create(self, *, account_id: Optional[str] = None, platform: Optional[str] = None, server: Optional[str] = None,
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
        return cast(CreatedConnectLink, self._http.request(RequestSpec("POST", "/v1/connect-links", body=body, retry="never")))

    def list(self, *, limit: Optional[int] = None, cursor: Optional[str] = None) -> ConnectLinkPage:
        """One page of your links, newest first. Follow ``nextCursor`` for the next page."""
        return cast(ConnectLinkPage, self._http.get("/v1/connect-links", limit=limit, cursor=cursor))

    def get(self, link_id: str) -> ConnectLink:
        """One link: its ``status``, and ``accountId`` from the moment details were typed."""
        return cast(ConnectLink, self._http.get(f"/v1/connect-links/{b.seg(link_id)}"))

    def revoke(self, link_id: str) -> None:
        """Revokes a link by its ``id``: its page stops working. An account it already connected
        stays. Safe to repeat."""
        self._http.request(RequestSpec("DELETE", f"/v1/connect-links/{b.seg(link_id)}", retry="safe"))

    def wait_until_done(self, link_id: str, *, timeout: float = 600.0, interval: float = 3.0) -> ConnectLink:
        """Polls until the link is no longer "open" or "connecting", and returns it: "connected"
        (read ``accountId``), "refused" (see ``lastError``; your customer can still correct the
        details on the same page), "used_up", "expired" or "revoked". Raises ZetaError timeout
        (the link is in ``details["link"]``)."""
        deadline = time.monotonic() + timeout
        while True:
            link = self.get(link_id)
            if b.connect_link_done(link):
                return link
            left = deadline - time.monotonic()
            if left <= 0:
                raise ZetaError(0, "timeout", f"Connect link still \"{link.get('status')}\" after the timeout", {"link": dict(link)})
            time.sleep(min(interval, left))


class Accounts:
    def __init__(self, http: _Http) -> None:
        self._http = http

    def create(self, login: int, password: str, server: str, *, platform: Optional[str] = None, external_ref: Optional[str] = None,
                     read_only: Optional[bool] = None, sleep_after_minutes: Optional[int] = None,
                     tags: Optional[Iterable[str]] = None) -> Account:
        """Adds an account. Returns at once with status "provisioning": see wait_until_connected.

        read_only=True: `password` is the investor password; the account can be read, never traded.
        sleep_after_minutes: this account's own idle timeout (default: the workspace's setting).
        tags: your own labels, at most 20. Each: 1-64 characters, letters, digits and . _ : = / @ + -
        (no spaces or commas)."""
        body = b.account_body(login, password, server, platform, external_ref, read_only, sleep_after_minutes, tags)
        return cast(Account, self._http.request(RequestSpec("POST", "/v1/accounts", body=body, retry="never")))

    def list(self, *, limit: Optional[int] = None, cursor: Optional[str] = None, external_ref: Optional[str] = None,
             tag: Union[str, Iterable[str], None] = None, status: Optional[str] = None) -> AccountPage:
        """One page of accounts. tag: only accounts that carry it (several: all of them; an empty
        one raises ZetaError validation_failed).
        status: only accounts in this status, e.g. "sleeping" or "auth_failed"."""
        return cast(AccountPage, self._http.get("/v1/accounts", limit=limit, cursor=cursor, externalRef=external_ref,
                                                tag=b.tag_filter(tag), status=status))

    def list_all(self, *, limit: Optional[int] = None, external_ref: Optional[str] = None,
                 tag: Union[str, Iterable[str], None] = None, status: Optional[str] = None) -> Iterator[Account]:
        """Every account, following nextCursor."""
        if tag is not None:
            tag = b.tag_filter(tag)  # an iterator must not be used up by the first page
        cursor: Optional[str] = None
        while True:
            page = self.list(limit=limit, cursor=cursor, external_ref=external_ref, tag=tag, status=status)
            yield from page["data"]
            cursor = page.get("nextCursor")
            if not cursor:
                return

    def get(self, account_id: str) -> Account:
        return cast(Account, self._http.get(f"/v1/accounts/{b.seg(account_id)}"))

    def update_credentials(self, account_id: str, password: str, *, server: Optional[str] = None, read_only: Optional[bool] = None) -> Account:
        body = {"password": password, **b.params(server=server, readOnly=read_only)}
        return cast(Account, self._http.request(RequestSpec("PATCH", f"/v1/accounts/{b.seg(account_id)}/credentials", body=body, retry="never")))

    def update(self, account_id: str, *, sleep_after_minutes: Optional[int] = UNSET, tags: Optional[Iterable[str]] = UNSET) -> Account:
        """Changes the account's own settings; what is not given stays as it is.

        sleep_after_minutes: its own idle timeout in minutes; None = the workspace's setting.
        tags: its labels from now on: the list replaces the one it had ([] removes them all)."""
        body = b.account_update_body(sleep_after_minutes, tags)
        return cast(Account, self._http.request(RequestSpec("PATCH", f"/v1/accounts/{b.seg(account_id)}", body=body, retry="never")))

    def set_tags(self, account_id: str, tags: Iterable[str]) -> Account:
        """Replaces the account's tags ([] removes them all)."""
        return self.update(account_id, tags=tags)

    def sleep(self, account_id: str) -> Account:
        """Puts the account to sleep now: its terminal closes and connected time stops counting.

        Positions, stop loss, take profit and pending orders stay at the broker. The next data or
        trading request wakes it. Safe to repeat; works with a read-only key. Raises ZetaError
        order_in_progress (an order is still being confirmed) or account_cannot_sleep (nothing runs)."""
        return cast(Account, self._http.request(RequestSpec("POST", f"/v1/accounts/{b.seg(account_id)}/sleep", body={}, retry="safe")))

    def wake(self, account_id: str) -> Account:
        """Wakes a sleeping account now, without waiting for the first data request.

        Returns at once with status "provisioning": see wait_until_connected. An account that is
        not asleep is returned unchanged. Safe to repeat; works with a read-only key."""
        return cast(Account, self._http.request(RequestSpec("POST", f"/v1/accounts/{b.seg(account_id)}/wake", body={}, retry="safe")))

    def bulk_add(self, accounts: Iterable[Mapping[str, Any]]) -> BulkAnswer:
        """Adds 1 to 100 accounts in one call. Each is a dict of the arguments of ``create``:
        login, password, server and, if wanted, platform, external_ref, read_only,
        sleep_after_minutes, tags (a list, or one tag as a str).

        Never raises for one account: read ``ok`` on each entry of ``data`` (``index`` is its
        position in the list sent). A malformed entry refuses the whole call (400
        validation_failed) and adds nothing. Not sent twice: after a timeout, list your accounts
        before sending it again."""
        return cast(BulkAnswer, self._http.request(RequestSpec("POST", "/v1/bulk/accounts", body=b.bulk_add_body(accounts), retry="never")))

    def bulk_wake(self, *, account_ids: Optional[Iterable[str]] = None, tag: Optional[str] = None, cursor: Optional[str] = None) -> BulkAnswer:
        """Wakes many sleeping accounts: ``account_ids`` (1 to 500) or ``tag``, every account that
        carries the tag, 500 per call. While the answer has a ``nextCursor``, call again with it
        as ``cursor``. Safe to repeat; works with a read-only key."""
        body = b.bulk_select_body(account_ids, tag, cursor)
        return cast(BulkAnswer, self._http.request(RequestSpec("POST", "/v1/bulk/accounts/wake", body=body, retry="safe")))

    def bulk_sleep(self, *, account_ids: Optional[Iterable[str]] = None, tag: Optional[str] = None, cursor: Optional[str] = None) -> BulkAnswer:
        """Puts many accounts to sleep now: ``account_ids`` (1 to 500) or ``tag``, every running
        account that carries the tag, 500 per call. While the answer has a ``nextCursor``, call
        again with it as ``cursor``. Safe to repeat; works with a read-only key."""
        body = b.bulk_select_body(account_ids, tag, cursor)
        return cast(BulkAnswer, self._http.request(RequestSpec("POST", "/v1/bulk/accounts/sleep", body=body, retry="safe")))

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

    def deals(self, *, from_: Optional[Time] = None, to: Optional[Time] = None, limit: Optional[int] = None,
              position: Optional[int] = None, order: Optional[int] = None) -> Deals:
        """Executed deals, oldest first. By period (default: the last 7 days, at most 90), or with ``position`` or
        ``order`` (a ticket, not both) only the deals of that position or order, from any time."""
        return cast(Deals, self._http.get(
            f"{self._base}/history/deals", **{"from": b.iso(from_), "to": b.iso(to), "limit": limit, "position": position, "order": order},
        ))

    def orders(self, *, from_: Optional[Time] = None, to: Optional[Time] = None, limit: Optional[int] = None,
               position: Optional[int] = None, order: Optional[int] = None) -> HistoryOrders:
        """Finished orders (filled, cancelled, expired or rejected), oldest first by the time they were finished.
        By period (default: the last 7 days, at most 90), or with ``position`` or ``order`` (a ticket, not both)
        only the orders of that position, or that one order, from any time. Orders still waiting: ``acc.orders()``."""
        return cast(HistoryOrders, self._http.get(
            f"{self._base}/history/orders", **{"from": b.iso(from_), "to": b.iso(to), "limit": limit, "position": position, "order": order},
        ))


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

    def wake(self) -> Account:
        """Wakes the account now (see Accounts.wake)."""
        return Accounts(self._http).wake(self.id)

    def info(self) -> InfoSnapshot:
        """``{"asOf", "stale", "data": {balance, equity, margin, ...}}``"""
        return cast(InfoSnapshot, self._http.get(f"{self._base}/info"))

    def positions(self) -> PositionsSnapshot:
        return cast(PositionsSnapshot, self._http.get(f"{self._base}/positions"))

    def orders(self) -> OrdersSnapshot:
        """Pending orders."""
        return cast(OrdersSnapshot, self._http.get(f"{self._base}/orders"))

    def quotes(self, symbols: Union[str, Iterable[str]]) -> List[Quote]:
        """The live prices of 1-20 symbols. A symbol without a price right now is left out: see ``quotes_answer``."""
        return cast(List[Quote], self._http.get(f"{self._base}/quotes", symbols=b.csv(symbols))["data"])

    def quotes_answer(self, symbols: Union[str, Iterable[str]]) -> QuotesAnswer:
        """The whole answer of ``quotes``: ``{"data": [Quote], "missing": [symbols]}``. ``missing``
        names the symbols without a price right now (a closed market, an expired future); it is
        absent when every symbol has one. When none has a price: ZetaError no_price (409)."""
        return cast(QuotesAnswer, self._http.get(f"{self._base}/quotes", symbols=b.csv(symbols)))

    def margin(self, symbol: str, side: Side, volume: float, *, price: Optional[float] = None) -> MarginEstimate:
        """The margin an order would need, before it is sent: ``margin`` (account currency), ``price`` (the price
        it was worked out at), ``freeMargin``, ``freeMarginAfter`` and ``enough``. Worked out by the account's
        terminal; nothing is sent to the broker. ``price``: for a pending order; default the current ask (buy) or
        bid (sell). MT4 always uses the current price. A broker that raises its margin at times (weekends, news)
        may take more when the order is placed."""
        return cast(MarginEstimate, self._http.get(f"{self._base}/margin", symbol=symbol, side=side, volume=volume, price=price))

    def server_time(self) -> ServerTime:
        """The time now (``time``, real UTC) and what the broker's trade server shows for it (``brokerTime``,
        ``offsetSeconds``). Every time in the API is already real UTC: use this to match a broker statement or
        the MetaTrader window."""
        return cast(ServerTime, self._http.get(f"{self._base}/server-time"))

    def candles(self, symbol: str, timeframe: Timeframe, *, limit: Optional[int] = None,
                from_: Optional[Time] = None, to: Optional[Time] = None) -> Candles:
        """Price history bars, oldest first, in ``["data"]``."""
        return cast(Candles, self._http.get(
            f"{self._base}/candles", symbol=symbol, timeframe=timeframe, limit=limit, **{"from": b.iso(from_), "to": b.iso(to)},
        ))

    def ticks(self, symbol: str, *, from_: Time, to: Optional[Time] = None, limit: Optional[int] = None) -> Ticks:
        """Tick history (MT5), oldest first, in ``["data"]``: the first ``limit`` ticks from ``from_`` on
        (at most 30 days ago). While ``["truncated"]``, pass ``["nextFrom"]`` as ``from_`` for the next page."""
        return cast(Ticks, self._http.get(
            f"{self._base}/ticks", symbol=symbol, limit=limit, **{"from": b.iso(from_), "to": b.iso(to)},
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

    # ---- trailing stop ----

    def set_trailing_stop(self, ticket: int, distance: float, *, units: Optional[TrailingUnits] = None,
                          activate_after: Optional[float] = None, step: Optional[float] = None) -> TrailingStop:
        """Sets or replaces the trailing stop of an open position: Zeta API moves its stop loss to
        ``distance`` behind the best price the position reaches, and never back.

        ``units``: points (default), pips or price. ``activate_after``: start only once the position
        is this far in profit (default 0: at once). ``step``: move the stop only when it can move by
        at least this much (default: a tenth of the distance). The price is checked about every
        2 seconds. The stop loss itself is held by the broker. The account must be connected, and
        stays connected (connected time is billed) while it has a trailing stop. It ends when the
        position is closed or with ``remove_trailing_stop``. Setting it again starts from the
        current price."""
        return cast(TrailingStop, self._http.request(RequestSpec(
            "PUT", f"{self._base}/positions/{b.ticket_str(ticket)}/trailing-stop", body=b.trailing_body(distance, units, activate_after, step), retry="safe")))

    def trailing_stop(self, ticket: int) -> TrailingStop:
        """The trailing stop of a position. Raises ZetaError not_found (404) when it has none."""
        return cast(TrailingStop, self._http.get(f"{self._base}/positions/{b.ticket_str(ticket)}/trailing-stop"))

    def trailing_stops(self) -> List[TrailingStop]:
        """The trailing stops of the account, one per position that has one."""
        return cast(List[TrailingStop], self._http.get(f"{self._base}/trailing-stops")["data"])

    def remove_trailing_stop(self, ticket: int) -> None:
        """Stops trailing. The stop loss stays at the broker where it is. Raises ZetaError not_found
        (404) when the position has no trailing stop."""
        self._http.request(RequestSpec("DELETE", f"{self._base}/positions/{b.ticket_str(ticket)}/trailing-stop", retry="never"))

    def symbols(self, search: Optional[str] = None) -> List[SymbolSpec]:
        return cast(List[SymbolSpec], self._http.get(f"{self._base}/symbols", search=search)["data"])

    # ---- trading ----

    def place_order(
        self, symbol: str, side: Side, volume: float, *, type: OrderType = "market", price: Optional[float] = None,
        sl: Optional[float] = None, tp: Optional[float] = None, deviation: Optional[int] = None,
        expiration: Optional[Time] = None, comment: Optional[str] = None, client_ref: Optional[str] = None,
        adjust_stops: bool = False, stop_limit_price: Optional[float] = None,
        sl_units: Optional[StopUnits] = None, tp_units: Optional[StopUnits] = None, idempotency_key: Optional[str] = None,
    ) -> Order:
        """Places an order. An Idempotency-Key is generated unless given, and reused for every retry.
        Rejections raise ZetaError (``err.order`` has the record). Status "sent" / "unknown" = outcome
        not known yet: poll ``get_order(order["id"])``.

        ``type="stop_limit"`` (MT5 only): ``price`` wakes the order up, ``stop_limit_price`` is where its
        limit order then waits. ``sl_units`` / ``tp_units``: how ``sl`` / ``tp`` are given. "price"
        (default) is the level itself; "distance", "points", "pips", "money" and "balance_percent" are a
        distance from the entry price. The answer always gives ``sl`` / ``tp`` as prices."""
        body = b.place_body(symbol, side, volume, type, price, sl, tp, deviation, expiration, comment, client_ref, adjust_stops,
                            stop_limit_price, sl_units, tp_units)
        return self._trade("POST", "/orders", body, idempotency_key)

    def close_position(self, ticket: int, *, volume: Optional[float] = None, comment: Optional[str] = None,
                       idempotency_key: Optional[str] = None) -> Order:
        return self._trade("POST", f"/positions/{b.ticket_str(ticket)}/close", b.close_body(volume, comment), idempotency_key)

    def close_position_by(self, ticket: int, by: int, *, idempotency_key: Optional[str] = None) -> Order:
        """Closes a position against an opposite position of the same symbol (``by`` is its ticket).
        The smaller volume leaves both, and the spread is paid once instead of twice. For MT4 accounts
        and MT5 hedging accounts. ``remainingVolume`` is what is left of position ``ticket``."""
        return self._trade("POST", f"/positions/{b.ticket_str(ticket)}/close-by", {"by": b.by_ticket(by)}, idempotency_key)

    def close_all_positions(self, *, symbol: Optional[str] = None, side: Optional[Side] = None, comment: Optional[str] = None,
                            idempotency_key: Optional[str] = None) -> CloseAllResult:
        """Closes every open position, or those of one ``symbol`` and/or one ``side`` ("buy" / "sell").
        Returns ``{"data": [order records], "errors": [...], "closed": n, "failed": n}``: one record per position that
        was open. One that cannot be closed does not stop the others, and does not raise: look at each
        record's ``status``. The same key sent again closes nothing twice. The positions are closed one
        after another, so this request waits at least 100 seconds for its answer (longer when the
        client's ``timeout`` is longer)."""
        spec = RequestSpec("POST", f"{self._base}/positions/close", body=b.close_all_body(symbol, side, comment),
                           idempotency_key=b.new_key(idempotency_key), retry="idempotent",
                           timeout=max(self._http.timeout, b.CLOSE_ALL_TIMEOUT))
        return cast(CloseAllResult, self._http.request(spec))

    def modify_position(self, ticket: int, *, sl: Optional[float] = UNSET, tp: Optional[float] = UNSET,
                        adjust_stops: bool = False, sl_units: Optional[StopUnits] = None, tp_units: Optional[StopUnits] = None,
                        idempotency_key: Optional[str] = None) -> Order:
        """Changes SL / TP: not given = keep, None = remove. ``adjust_stops=True``: a level closer than
        the broker allows is placed at the closest allowed one instead of being refused.
        ``sl_units`` / ``tp_units``: see ``place_order``; the distance is from the position's open price."""
        return self._trade("PATCH", f"/positions/{b.ticket_str(ticket)}", b.modify_body(adjust_stops, sl_units, tp_units, sl=sl, tp=tp), idempotency_key)

    def modify_order(self, ticket: int, *, price: float = UNSET, sl: Optional[float] = UNSET,
                     tp: Optional[float] = UNSET, expiration: Optional[Time] = UNSET, adjust_stops: bool = False,
                     stop_limit_price: float = UNSET, sl_units: Optional[StopUnits] = None, tp_units: Optional[StopUnits] = None,
                     idempotency_key: Optional[str] = None) -> Order:
        """Changes a pending order: not given = keep. ``sl``, ``tp`` and ``expiration`` take None = remove;
        ``price`` and ``stop_limit_price`` cannot be removed (None raises ZetaError validation_failed).
        ``stop_limit_price``: a stop-limit order's limit price (MT5).
        ``sl_units`` / ``tp_units``: see ``place_order``; the distance is from the order's price after the change."""
        b.not_none(price=price, stop_limit_price=stop_limit_price)
        body = b.modify_body(adjust_stops, sl_units, tp_units, price=price, stopLimitPrice=stop_limit_price, sl=sl, tp=tp, expiration=expiration)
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
        self, symbols: Optional[Iterable[str]] = None, *, candles: Optional[Iterable[Timeframe]] = None, deals: bool = False,
        on_tick: Handler = None, on_account: Handler = None,
        on_positions: Handler = None, on_orders: Handler = None, on_status: Handler = None, on_subscribed: Handler = None, on_risk: Handler = None,
        on_candle: Handler = None, on_deal: Handler = None, on_copy: Handler = None,
        on_event: Optional[Callable[[Event], None]] = None, on_error: Optional[Callable[[ZetaError, bool], None]] = None,
        max_reconnect_delay: float = 30.0, idle_timeout: float = 45.0,
    ) -> "Stream":
        """Live events over Server-Sent Events, reconnecting by itself.

        Iterate it (``for ev in acc.stream(["EURUSD"]): ...``) and/or give callbacks and call ``run()``.
        ``candles=["M1", "H1"]`` adds ``candle`` events (``LiveCandle``) for every symbol given: up to 3
        timeframes, symbols times timeframes at most 20. ``deals=True`` adds a ``deal`` event (``Deal``) for
        every deal made while the stream is open. ``on_copy`` gets the ``copy`` events (``CopyEvent``) of an
        account that is in a copy link. A stream that is refused (400, 401, 403, 404) ends: ``on_error``
        is called with ``will_retry`` False, or, when no ``on_error`` was given, the ``ZetaError`` is raised.
        """
        handlers = {"on_tick": on_tick, "on_account": on_account, "on_positions": on_positions, "on_orders": on_orders,
                    "on_status": on_status, "on_subscribed": on_subscribed, "on_risk": on_risk,
                    "on_candle": on_candle, "on_deal": on_deal, "on_copy": on_copy, "on_event": on_event}
        return Stream(self._http, f"{self._base}/stream", b.stream_params(symbols, candles, deals), handlers, on_error, max_reconnect_delay, idle_timeout)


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
        """Dispatches callbacks until close() or a fatal error (raised when no on_error was given)."""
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
        fatal: Optional[ZetaError] = None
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
                            if self._on_error is None:
                                fatal = err  # nobody was told: raised below, once the connection is closed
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
        if fatal is not None:
            raise fatal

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
