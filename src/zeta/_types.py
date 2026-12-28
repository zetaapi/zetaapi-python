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
Timeframe = Literal["M1", "M5", "M15", "M30", "H1", "H4", "D1", "W1", "MN1"]
Side = Literal["buy", "sell"]
OrderType = Literal["market", "limit", "stop"]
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
    sleepAfterMinutes: Optional[int]
    createdAt: str
    updatedAt: str


class Settings(TypedDict):
    """Workspace settings (``GET /v1/settings``)."""

    sleepAfterMinutes: Optional[int]
    sleepAfterMinutesCustom: bool
    sleepAfterMinutesDefault: Optional[int]
    sleepAfterMinutesMin: int
    sleepAfterMinutesMax: int


class AccountPage(TypedDict):
    data: List[Account]
    nextCursor: Optional[str]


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
    sl: Optional[float]
    tp: Optional[float]
    createdAt: str
    expiration: Optional[str]
    comment: str
    magic: Optional[str]


class InfoSnapshot(TypedDict):
    asOf: str
    stale: bool
    data: AccountInfo


class PositionsSnapshot(TypedDict):
    asOf: str
    stale: bool
    data: List[Position]


class OrdersSnapshot(TypedDict):
    asOf: str
    stale: bool
    data: List[PendingOrder]


class Quote(TypedDict):
    symbol: str
    brokerSymbol: str
    bid: float
    ask: float
    spread: int
    time: str


Tick = Quote


class Candle(TypedDict):
    time: str
    open: float
    high: float
    low: float
    close: float
    tickVolume: int
    spread: int
    volume: int


class Candles(TypedDict):
    symbol: str
    brokerSymbol: str
    timeframe: Timeframe
    truncated: bool
    data: List[Candle]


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
    sl: Optional[float]
    tp: Optional[float]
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
