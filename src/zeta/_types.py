"""Response shapes of the Zeta API (see docs/API.md). Plain dicts at runtime; keys are the API's camelCase."""

from __future__ import annotations

import sys
from typing import Any, Dict, List, Optional

if sys.version_info >= (3, 11):
    from typing import Literal, NotRequired, TypedDict
else:  # pragma: no cover
    from typing_extensions import Literal, NotRequired, TypedDict

AccountStatus = Literal[
    "provisioning", "connecting", "connected", "broker_unreachable", "auth_failed",
    "disconnected", "stale", "stopped", "sleeping",
]
Timeframe = Literal[
    "M1", "M2", "M3", "M4", "M5", "M6", "M10", "M12", "M15", "M20", "M30",
    "H1", "H2", "H3", "H4", "H6", "H8", "H12", "D1", "W1", "MN1",
]
Side = Literal["buy", "sell"]
OrderType = Literal["market", "limit", "stop", "stop_limit"]
# How sl / tp are given: "price" is the level itself, the others a distance from the entry price.
StopUnits = Literal["price", "distance", "points", "pips", "money", "balance_percent"]
OrderStatus = Literal["pending", "sent", "filled", "partially_filled", "placed", "done", "rejected", "unknown"]


class Account(TypedDict):
    id: str
    externalRef: Optional[str]
    platform: str
    login: int
    server: str
    status: AccountStatus
    statusReason: Optional[str]
    isDemo: Optional[bool]
    readOnly: bool
    passwordCanTrade: Optional[bool]
    sleepAfterMinutes: Optional[int]
    tags: List[str]  # your own labels on this account
    createdAt: str
    updatedAt: str


class Settings(TypedDict):
    """Workspace settings (``GET /v1/settings``)."""

    sleepAfterMinutes: Optional[int]
    sleepAfterMinutesCustom: bool
    sleepAfterMinutesDefault: Optional[int]
    sleepAfterMinutesMin: int
    sleepAfterMinutesMax: int
    readOnlyWorkspace: bool
    readOnlyWorkspaceSince: Optional[str]


class AccountPage(TypedDict):
    data: List[Account]
    nextCursor: Optional[str]


class BulkError(TypedDict):
    code: str  # the same code the single call answers with, e.g. account_exists
    message: str
    details: NotRequired[Dict[str, Any]]


class BulkResult(TypedDict):
    """One account's outcome in a bulk call. ``ok`` False never stops the others."""
    index: NotRequired[int]  # position in the list sent (bulk_add only)
    id: Optional[str]  # the account; None when none was made
    ok: bool
    account: NotRequired[Account]  # the account as it is now (when ok)
    error: NotRequired[BulkError]  # why this one was not done (when not ok)


class BulkAnswer(TypedDict):
    """The answer of ``accounts.bulk_add``, ``bulk_wake`` and ``bulk_sleep``."""
    data: List[BulkResult]  # one entry per account, in the order sent
    succeeded: int
    failed: int
    nextCursor: NotRequired[Optional[str]]  # with a tag: pass it as cursor for the next accounts; None = all done


class AccountInfo(TypedDict):
    balance: float
    equity: float
    margin: float
    freeMargin: float
    marginLevel: float
    profit: float
    leverage: int
    currency: str
    isDemo: bool
    hedging: NotRequired[bool]  # MT5 only: False on a netting account (one position per symbol)


class Position(TypedDict):
    ticket: int
    symbol: str
    brokerSymbol: str
    side: Side
    volume: float
    openPrice: float
    currentPrice: float
    sl: Optional[float]
    tp: Optional[float]
    profit: float
    swap: float
    openTime: str
    comment: str
    magic: Optional[str]


class PendingOrder(TypedDict):
    ticket: int
    symbol: str
    brokerSymbol: str
    type: str
    volume: float
    price: float
    stopLimitPrice: NotRequired[float]  # stop-limit orders only (MT5): the price of the limit order placed once ``price`` is reached
    sl: Optional[float]
    tp: Optional[float]
    createdAt: str
    expiration: Optional[str]
    comment: str
    magic: Optional[str]


class InfoSnapshot(TypedDict):
    asOf: str
    stale: bool
    incomplete: NotRequired[bool]  # True when a position or order could not be read and is missing from the data
    data: AccountInfo


class PositionsSnapshot(TypedDict):
    asOf: str
    stale: bool
    incomplete: NotRequired[bool]  # True when a position could not be read and is missing from data
    data: List[Position]


class OrdersSnapshot(TypedDict):
    asOf: str
    stale: bool
    incomplete: NotRequired[bool]  # True when an order could not be read and is missing from data
    data: List[PendingOrder]


class Quote(TypedDict):
    symbol: str
    brokerSymbol: str
    bid: float
    ask: float
    spread: int
    time: str


Tick = Quote


class QuotesAnswer(TypedDict):
    """The whole answer of ``quotes_answer``."""
    data: List[Quote]
    missing: NotRequired[List[str]]  # symbols without a price right now (a closed market, an expired future)


class Balance(TypedDict):
    """The workspace's prepaid credit (``GET /v1/balance``)."""
    balanceUsd: Optional[float]  # None when this workspace does not pay with credits
    low: bool  # True under the level at which the "balance is low" email is sent
    perAccountHourUsd: float
    awakeAccounts: int  # accounts that are not asleep or stopped
    hoursLeft: Optional[float]  # until the balance is empty if those accounts stay awake; None when none is awake
    autoTopup: bool  # automatic top-up is on and not paused


class MarginEstimate(TypedDict):
    """The margin an order would need, as the account's terminal works it out."""

    symbol: str
    brokerSymbol: str
    side: Side
    volume: float
    # The price it was worked out at.
    price: float
    # In the account currency.
    margin: float
    currency: str
    # Free margin now, and what would be left: freeMargin minus margin.
    freeMargin: float
    freeMarginAfter: float
    # False when freeMarginAfter is below zero.
    enough: bool


class ServerTime(TypedDict):
    # Now, real UTC (ISO 8601).
    time: str
    # The same moment on the broker's trade server clock: "YYYY-MM-DD HH:MM:SS.mmm".
    brokerTime: str
    # brokerTime minus time, in seconds.
    offsetSeconds: int


class Candle(TypedDict):
    time: str
    open: float
    high: float
    low: float
    close: float
    tickVolume: int
    spread: int
    volume: int


class LiveCandle(Candle):
    """A ``candle`` stream event: one bar of a symbol and timeframe, straight from the account's terminal.

    ``complete`` false: the bar is still forming and is sent again when it changes (at most once a second).
    ``complete`` true: the bar is finished, this is its last state. ``time`` is the bar's open time in UTC.
    """
    symbol: str
    brokerSymbol: str
    timeframe: Timeframe
    complete: bool


class Candles(TypedDict):
    symbol: str
    brokerSymbol: str
    timeframe: Timeframe
    truncated: bool
    data: List[Candle]


class HistoryTick(TypedDict):
    time: str
    bid: Optional[float]
    ask: Optional[float]
    last: Optional[float]
    volume: float


class Ticks(TypedDict):
    symbol: str
    brokerSymbol: str
    truncated: bool
    nextFrom: Optional[str]
    data: List[HistoryTick]


class SymbolSpec(TypedDict):
    symbol: str
    brokerSymbol: str
    description: str
    digits: int
    point: float
    contractSize: float
    volumeMin: float
    volumeMax: float
    volumeStep: float
    stopsLevel: int
    tradable: bool
    currencyBase: str
    currencyProfit: str


class Deal(TypedDict):
    ticket: int
    order: int
    positionId: int
    symbol: str
    brokerSymbol: str
    type: str
    entry: str
    volume: float
    price: float
    profit: float
    commission: float
    swap: float
    fee: float
    # Stop loss / take profit: on the "in" deal the levels the position was opened with, on the
    # closing deal the levels it had when it closed.
    sl: Optional[float]
    tp: Optional[float]
    # Why the deal happened: "client", "mobile", "web", "expert" (a program, which includes orders sent
    # through Zeta), "sl", "tp", "so" (stop out), "rollover", "vmargin", "split", "corporate_action",
    # "other". MT4: "sl", "tp" or "so" on the closing row, otherwise None.
    reason: Optional[str]
    time: str
    comment: str
    magic: Optional[str]


class Deals(TypedDict):
    data: List[Deal]
    truncated: bool


HistoryOrderType = Literal[
    "buy", "sell", "buy_limit", "sell_limit", "buy_stop", "sell_stop", "buy_stop_limit", "sell_stop_limit", "close_by", "other",
]
HistoryOrderState = Literal[
    "started", "placed", "canceled", "partial", "filled", "rejected", "expired", "request_add", "request_modify", "request_cancel", "other",
]


class HistoryOrder(TypedDict):
    """An order that is finished: filled, cancelled, expired or rejected."""

    ticket: int
    # The position it opened, added to or closed; 0 when the order made no deal.
    positionId: int
    # A close-by order: the opposite position. Otherwise None.
    positionById: Optional[int]
    symbol: str
    brokerSymbol: str
    type: HistoryOrderType
    state: HistoryOrderState
    # The volume asked for, and how much of it was filled.
    volume: float
    filledVolume: float
    # The price in the order; None for a market order without one.
    price: Optional[float]
    # A stop-limit order: its limit price. Otherwise None.
    stopLimitPrice: Optional[float]
    sl: Optional[float]
    tp: Optional[float]
    # When the order was placed, and when it was filled, cancelled, expired or rejected.
    createdAt: str
    doneAt: str
    expiration: Optional[str]
    # Who or what placed it: "client", "mobile", "web", "expert" (a program, which includes orders sent
    # through Zeta), "sl", "tp", "so" (the broker), "other". MT4: None.
    reason: Optional[str]
    comment: str
    magic: Optional[str]


class HistoryOrders(TypedDict):
    data: List[HistoryOrder]
    truncated: bool


class SideStats(TypedDict):
    trades: int
    wonTrades: int
    netProfit: float


class SymbolStats(TypedDict):
    symbol: str
    trades: int
    wonTrades: int
    volume: float
    netProfit: float


class DayStats(TypedDict):
    date: str
    trades: int
    netProfit: float
    balance: Optional[float]


Stats = TypedDict("Stats", {
    "from": str, "to": str, "currency": Optional[str], "startBalance": Optional[float], "endBalance": Optional[float],
    "deposits": float, "withdrawals": float, "netProfit": float, "grossProfit": float, "grossLoss": float,
    "commission": float, "swap": float, "fee": float, "growthPercent": Optional[float],
    "trades": int, "wonTrades": int, "lostTrades": int, "winRatePercent": Optional[float], "profitFactor": Optional[float],
    "expectancy": Optional[float], "averageWin": Optional[float], "averageLoss": Optional[float],
    "bestTrade": Optional[float], "worstTrade": Optional[float], "maxConsecutiveWins": int, "maxConsecutiveLosses": int,
    "volume": float, "averageHoldingSeconds": Optional[int], "maxDrawdown": float, "maxDrawdownPercent": Optional[float],
    "long": SideStats, "short": SideStats, "bySymbol": List[SymbolStats], "daily": List[DayStats], "truncated": bool,
})


class OrderError(TypedDict):
    code: str
    message: str


class Order(TypedDict):
    """Zeta's record of a trading action.

    status filled / partially_filled / placed / done = done; sent / unknown / pending = outcome
    not known yet (poll ``get_order``, never retry with a new key); rejected arrives as ZetaError.
    """

    id: str
    action: str
    status: OrderStatus
    symbol: Optional[str]
    brokerSymbol: Optional[str]
    side: Optional[str]
    type: Optional[str]
    volume: Optional[float]
    price: Optional[float]
    sl: Optional[float]  # always a price, also when the request gave a distance (sl_units)
    tp: Optional[float]
    stopLimitPrice: Optional[float]  # stop-limit orders: the limit price
    targetTicket: Optional[int]
    position: Optional[int]
    order: Optional[int]
    deal: Optional[int]
    fillPrice: Optional[float]
    filledVolume: Optional[float]
    remainingVolume: Optional[float]
    retcode: Optional[int]
    error: Optional[OrderError]
    clientRef: Optional[str]
    comment: Optional[str]
    magic: Optional[str]
    stopsAdjusted: bool  # adjust_stops changed sl or tp: sl / tp are the levels in place
    createdAt: str
    updatedAt: str


class CloseAllResult(TypedDict):
    """The answer of ``close_all_positions``: one order record per position that was open."""

    data: List[Order]
    errors: List["CloseAllError"]  # positions without an order record: refused, or not attempted
    closed: int
    failed: int  # not closed, or not known yet: the other records in data, plus errors


class CloseAllError(TypedDict):
    ticket: int
    code: str  # an error code of the API, or "not_attempted" (send the request again with the same key)
    message: str


class UsageDay(TypedDict):
    day: str
    accountMinutesAwake: int
    trades: int
    apiRequests: int
    minimumMinutes: int


class UsageTotals(TypedDict):
    accountMinutesAwake: int
    trades: int
    apiRequests: int
    minimumMinutes: int


# "from" is a Python keyword: functional syntax.
Usage = TypedDict("Usage", {"from": str, "to": str, "data": List[UsageDay], "totals": UsageTotals})


class MeTenant(TypedDict):
    id: str
    name: str


class MeApiKey(TypedDict):
    """The key a request was made with (``me()["apiKey"]``)."""
    id: str
    prefix: str
    scope: str  # full | read_only
    accountIds: List[str]  # the only accounts this key works on; empty = every account of the workspace
    expiresAt: Optional[str]  # when this key stops working; None = it does not expire


class MeLimits(TypedDict):
    """The limits that hold for the caller right now; they grow with the workspace's number of accounts."""
    requestsPerMinute: int
    wsAccountsPerConnection: int
    wsMessagesPer10s: int


class _MeRequired(TypedDict):
    tenant: MeTenant
    apiKey: Optional[MeApiKey]


class Me(_MeRequired, total=False):
    limits: MeLimits


class ApiKey(TypedDict):
    """A key limited to some accounts (``/v1/keys``). The key itself is never in it: only ``prefix``."""
    id: str
    name: Optional[str]
    prefix: str  # the first 12 characters of the key, safe to display
    scope: str  # full | read_only
    accountIds: List[str]  # the only accounts the key works on
    expiresAt: Optional[str]
    createdAt: str
    lastUsedAt: Optional[str]
    revokedAt: Optional[str]


class CreatedApiKey(ApiKey):
    """The answer of ``keys.create``: ``key`` is the full key, shown only this once."""
    key: str


class ConnectLink(TypedDict):
    """A connect link (``/v1/connect-links``). The address itself is never in it: see ``CreatedConnectLink``."""
    id: str
    # open: not used yet | connecting: details were typed, the account is logging in | connected: done |
    # refused: the details were not accepted, your customer can correct them on the same page |
    # used_up: all tries used | expired | revoked
    status: str
    purpose: str  # add | password
    accountId: Optional[str]  # the account, once details were typed
    platform: str  # mt5 | mt4
    server: Optional[str]
    login: Optional[int]
    readOnly: bool
    externalRef: Optional[str]
    tags: List[str]
    returnUrl: Optional[str]
    attempts: int  # how many times details were typed
    lastError: Optional[str]  # why the last try made no account, e.g. account_exists; your customer is not shown it
    createdAt: str
    expiresAt: str
    connectedAt: Optional[str]


class CreatedConnectLink(ConnectLink):
    """The answer of ``connect_links.create``: ``url`` is the address to send to your customer, shown only this once."""
    url: str


class ConnectLinkPage(TypedDict):
    data: List[ConnectLink]
    nextCursor: Optional[str]


class Broker(TypedDict):
    id: str
    name: str
    platform: str
    tested: bool
    source: str
    servers: List[str]
    serverPrefixes: List[str]
    listPrefixes: NotRequired[List[str]]


class RiskLimit(TypedDict, total=False):
    """A limit: ``percent`` of the starting balance, or ``amount`` in the account currency. Give one."""
    percent: float
    amount: float


class DailyLossRule(RiskLimit, total=False):
    reference: Literal["balance", "equity", "higher"]


class MaxDrawdownRule(RiskLimit, total=False):
    mode: Literal["fixed", "trailing"]


RiskAction = Literal["notify", "close_all"]


class RiskRules(TypedDict):
    dailyLoss: Optional[DailyLossRule]
    maxDrawdown: Optional[MaxDrawdownRule]
    profitTarget: Optional[RiskLimit]
    startingBalance: Optional[float]
    dayStartsAt: int
    timeZone: str
    action: RiskAction


class RiskMeter(TypedDict):
    """One limit: its size, how much is used and left, and the equity ``level`` that breaches it."""
    limit: float
    current: float
    remaining: float
    usedPercent: float
    level: float


class RiskDay(TypedDict):
    startedAt: str
    endsAt: str
    startBalance: float
    startEquity: float


class RiskTarget(TypedDict):
    target: float
    current: float
    remaining: float
    level: float
    reached: bool
    reachedAt: Optional[str]


class RiskBreach(TypedDict):
    rule: Literal["daily_loss", "max_drawdown"]
    at: str
    equity: float
    balance: float
    limit: float
    level: float
    action: RiskAction
    until: Optional[str]


class RiskState(TypedDict):
    asOf: Optional[str]
    watching: bool
    currency: Optional[str]
    balance: Optional[float]
    equity: Optional[float]
    startingBalance: Optional[float]
    highestEquity: Optional[float]
    day: Optional[RiskDay]
    dailyLoss: Optional[RiskMeter]
    maxDrawdown: Optional[RiskMeter]
    profitTarget: Optional[RiskTarget]
    deposits: float
    breached: bool
    breach: Optional[RiskBreach]
    tradingBlocked: bool
    trackingSince: str


class Risk(TypedDict):
    """The risk rules of an account and how close it is to each limit. ``rules`` and ``state`` are None when no rules are set."""
    accountId: str
    rules: Optional[RiskRules]
    state: Optional[RiskState]
    createdAt: Optional[str]
    updatedAt: Optional[str]


TrailingUnits = Literal["points", "pips", "price"]


class TrailingStopError(TypedDict):
    code: str
    message: str
    at: str


class TrailingStop(TypedDict):
    """The trailing stop of a position: Zeta API moves the stop loss behind the best price the
    position reaches, and never back. ``distance``, ``activateAfter`` and ``step`` are in ``units``."""
    accountId: str
    ticket: int
    symbol: str
    brokerSymbol: str
    side: Literal["buy", "sell"]
    distance: float
    units: TrailingUnits
    activateAfter: float
    step: float
    active: bool  # False while the position has not yet reached activateAfter
    bestPrice: Optional[float]  # highest for a buy, lowest for a sell, since the trailing stop was set
    stopLoss: Optional[float]  # the last stop loss of the trailing stop that the broker confirmed; None before the first move
    moves: int
    lastMoveAt: Optional[str]
    lastError: Optional[TrailingStopError]  # set when the last move was refused (tried again after 15 s, then after longer waits)
    createdAt: str
    updatedAt: str


class RiskEvent(TypedDict):
    """A ``risk`` stream event. ``event`` is breach, target_reached, reset or closed; the other fields depend on it."""
    event: Literal["breach", "target_reached", "reset", "closed"]
    at: str
    state: RiskState
    rule: NotRequired[str]
    action: NotRequired[RiskAction]
    equity: NotRequired[float]
    limit: NotRequired[float]
    level: NotRequired[float]
    reason: NotRequired[str]
    closed: NotRequired[int]
    cancelled: NotRequired[int]
    failed: NotRequired[int]


class StatusEvent(TypedDict):
    status: AccountStatus
    statusReason: Optional[str]


Json = Any


class CopySizing(TypedDict, total=False):
    """How a copied order is sized. ``value`` is optional for balanceRatio (default 1)."""
    mode: str  # multiplier | fixedLot | balanceRatio
    value: float


class CopiedPosition(TypedDict):
    sourceTicket: int
    targetTicket: Optional[int]
    symbol: str
    targetSymbol: Optional[str]
    volume: Optional[float]
    status: str


class _CopyLinkBase(TypedDict):
    id: str
    sourceAccountId: str
    targetAccountId: str
    sizing: CopySizing
    symbols: Optional[List[str]]
    symbolMap: Optional[Dict[str, str]]
    maxVolume: Optional[float]
    reverse: bool
    copyStops: bool
    status: str  # active | paused | stopped
    statusReason: Optional[str]
    createdAt: str


class CopyLink(_CopyLinkBase, total=False):
    """A master account copied to a follower account. ``positions`` only from ``copy.get``."""
    positions: List[CopiedPosition]


class CopyEvent(TypedDict):
    """One copied action or skip. Also the data of a ``copy`` stream event."""
    id: str
    linkId: str
    type: str  # opened | partially_closed | closed | modified | skipped | failed | stopped
    sourceTicket: Optional[int]
    targetTicket: Optional[int]
    symbol: Optional[str]
    volume: Optional[float]
    reason: Optional[str]
    orderId: Optional[str]
    at: str
