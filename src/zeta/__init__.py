"""Official Python client for the Zeta API: cloud MetaTrader 4/5 over REST, SSE and WebSocket.

>>> from zeta import Zeta
>>> zeta = Zeta(api_key="zk_...")
>>> acc = zeta.account(account_id)
>>> acc.place_order(symbol="EURUSD", side="buy", volume=0.01)
"""

from typing import TYPE_CHECKING, Any

from ._async_client import AsyncAccountHandle, AsyncAccounts, AsyncConnectLinks, AsyncCopy, AsyncKeys, AsyncStream, AsyncZeta
from ._base import DEFAULT_BASE_URL, UNSET, __version__
from ._client import AccountHandle, Accounts, ConnectLinks, Copy, Keys, Stream, Zeta
from ._errors import ZetaError
from ._sse import Event, SseMessage, SseParser
from ._types import (
    Ticks, Account, AccountInfo, AccountPage, AccountStatus, Broker, BulkAnswer, BulkError, BulkResult, Candle, Candles, Deal, Deals, HistoryTick, InfoSnapshot, Order, HistoryOrder, HistoryOrders, LiveCandle,
    OrdersSnapshot, OrderStatus, PendingOrder, Position, PositionsSnapshot, Quote, Settings, StatusEvent, SymbolSpec, Tick,
    Timeframe, Usage, UsageDay, Stats, CopyEvent, CopyLink, CopySizing, ApiKey, CreatedApiKey, Me, MeApiKey, MeLimits, CloseAllResult, StopUnits,
    ConnectLink, ConnectLinkPage, CreatedConnectLink,
    DailyLossRule, MaxDrawdownRule, RiskLimit, Risk, RiskRules, RiskState, RiskMeter, RiskBreach, RiskEvent,
    MarginEstimate, ServerTime,
    TrailingStop, TrailingStopError, TrailingUnits,
    Balance, QuotesAnswer, CloseAllError, Side, OrderType, HistoryOrderType, HistoryOrderState, OrderError, UsageTotals,
    RiskAction, RiskDay, RiskTarget, CopiedPosition, MeTenant, SideStats, SymbolStats, DayStats,
)

if TYPE_CHECKING:
    from ._ws import ZetaSocket


def __getattr__(name: str) -> Any:
    # ZetaSocket imports the optional "websockets" package: load it only when asked for.
    if name == "ZetaSocket":
        from ._ws import ZetaSocket

        return ZetaSocket
    raise AttributeError(name)


__all__ = [
    "Zeta", "AsyncZeta", "ZetaError", "ZetaSocket", "Accounts", "AsyncAccounts", "AccountHandle", "AsyncAccountHandle",
    "Stream", "AsyncStream", "Event", "SseMessage", "SseParser", "UNSET", "DEFAULT_BASE_URL", "__version__",
    "Account", "AccountInfo", "Stats", "AccountPage", "AccountStatus", "Broker", "Candle", "Candles", "LiveCandle", "Deal", "Deals", "HistoryOrder", "HistoryOrders", "HistoryTick", "Ticks", "InfoSnapshot",
    "Order", "OrdersSnapshot", "OrderStatus", "PendingOrder", "Position", "PositionsSnapshot", "Quote", "Settings", "StatusEvent",
    "SymbolSpec", "Tick", "Timeframe", "Usage", "UsageDay", "CopyEvent", "CopyLink", "CopySizing",
    "BulkAnswer", "BulkError", "BulkResult",
    "Keys", "AsyncKeys", "ApiKey", "CreatedApiKey", "Me", "MeApiKey", "MeLimits", "CloseAllResult", "StopUnits",
    "ConnectLinks", "AsyncConnectLinks", "ConnectLink", "ConnectLinkPage", "CreatedConnectLink",
    "DailyLossRule", "MaxDrawdownRule", "RiskLimit", "Risk", "RiskRules", "RiskState", "RiskMeter", "RiskBreach", "RiskEvent",
    "MarginEstimate", "ServerTime",
    "TrailingStop", "TrailingStopError", "TrailingUnits",
    "Copy", "AsyncCopy", "Balance", "QuotesAnswer", "CloseAllError", "Side", "OrderType", "HistoryOrderType", "HistoryOrderState",
    "OrderError", "UsageTotals", "RiskAction", "RiskDay", "RiskTarget", "CopiedPosition", "MeTenant", "SideStats", "SymbolStats",
    "DayStats",
]
