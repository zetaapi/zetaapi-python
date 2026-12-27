"""MetaTrader 4 and 5 accounts behind the CCXT interface.

Needs the ``ccxt`` package: ``pip install "zetaapi[ccxt]"``.

>>> from zeta.ccxt import zeta
>>> exchange = zeta({"apiKey": "zk_...", "uid": "<Zeta account id>"})
>>> exchange.load_markets()
>>> exchange.fetch_ticker("EUR/USD:USD")
>>> exchange.create_order("EUR/USD:USD", "market", "buy", 0.01)

Every MetaTrader instrument is a margin contract without expiry, so markets are CCXT ``swap``
markets: ``EUR/USD:USD``, ``XAU/USD:USD``, ``US30/USD:USD``. The amount of an order is in lots
and ``contractSize`` is the size of one lot. The plain MetaTrader name (``EURUSD``) is the
market id and is accepted wherever a symbol is.

``zeta.ccxt.async_support.zeta`` is the same class for asyncio. :func:`register` puts both
into the ``ccxt`` package itself, for programs that find an exchange by its name.

The exchange code (``_sync.py``, ``_async.py``, ``_abstract.py``) is written once in CCXT's own
TypeScript and converted by CCXT's tools; ``sdk/scripts/sync-ccxt.py`` copies it here.
"""

from __future__ import annotations

from typing import Any, Dict

try:
    import ccxt as _ccxt  # absolute import: the CCXT library, not this package
except ImportError as e:  # pragma: no cover
    raise ImportError('zeta.ccxt needs the ccxt package: pip install "zetaapi[ccxt]"') from e

from .._base import __version__
from ._sync import zeta as _Generated

__all__ = ["zeta", "Zeta", "register"]

KEEP = "keep"


class zeta(_Generated):  # noqa: N801  (CCXT names exchange classes in lower case)
    """The CCXT exchange, plus three calls CCXT has no name for."""

    def describe(self) -> Any:
        return self.deep_extend(super().describe(), {"userAgent": "zetaapi-python/" + __version__ + " (ccxt)"})

    def add_account(self, login: Any, password: str, server: str, platform: str = "mt5", params: Dict[str, Any] = {}) -> Any:
        """Add a MetaTrader account to Zeta and use it from now on.

        Connecting takes under a minute: call :meth:`wait_until_connected` before trading.
        """
        account = self.privatePostV1Accounts(self.extend({"login": login, "password": password, "server": server, "platform": platform}, params))
        self.options["accountId"] = account["id"]
        return account

    def wait_until_connected(self, timeout: float = 300, params: Dict[str, Any] = {}) -> Any:
        """Wait until the account is connected to its broker."""
        account_id = self.get_account_id(params)
        end = self.milliseconds() + int(timeout * 1000)
        while True:
            try:
                account = self.privateGetV1AccountsId({"id": account_id})
            except _ccxt.NetworkError:
                account = None  # a dropped connection: ask again
            status = self.safe_string(account, "status")
            if status == "connected":
                return account
            if status == "auth_failed":
                raise _ccxt.AuthenticationError(self.id + " the broker refused the login: " + self.json(account))
            if self.milliseconds() > end:
                raise _ccxt.RequestTimeout(self.id + " account is still " + str(status) + " after " + str(timeout) + " s")
            self.sleep(2000)

    def set_position_stops(self, ticket: Any, stop_loss: Any = KEEP, take_profit: Any = KEEP, params: Dict[str, Any] = {}) -> Any:
        """Change the stop loss and take profit of an open position (``None`` removes one)."""
        request: Dict[str, Any] = {"id": self.get_account_id(params), "ticket": ticket}
        if stop_loss != KEEP:
            request["sl"] = stop_loss
        if take_profit != KEEP:
            request["tp"] = take_profit
        return self.parse_order(self.privatePatchV1AccountsIdPositionsTicket(self.extend(request, self.omit(params, "accountId"))))


Zeta = zeta


def register() -> None:
    """Make ``ccxt.zeta`` and ``ccxt.async_support.zeta`` exist.

    For programs that look an exchange up by name (``getattr(ccxt, "zeta")``,
    ``"zeta" in ccxt.exchanges``), such as trading bots built on CCXT. Call it once at start-up.
    """
    import ccxt.async_support as _async_ccxt

    from .async_support import zeta as _async_zeta

    for module, cls in ((_ccxt, zeta), (_async_ccxt, _async_zeta)):
        setattr(module, "zeta", cls)
        if "zeta" not in module.exchanges:
            module.exchanges.append("zeta")
