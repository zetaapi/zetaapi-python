"""The CCXT exchange for asyncio: ``from zeta.ccxt.async_support import zeta``."""

from __future__ import annotations

import asyncio
from typing import Any, Dict

import ccxt as _ccxt

from .._base import __version__
from ._async import zeta as _Generated

__all__ = ["zeta", "Zeta"]

KEEP = "keep"


class zeta(_Generated):  # noqa: N801
    """The CCXT exchange for asyncio, plus three calls CCXT has no name for."""

    def describe(self) -> Any:
        return self.deep_extend(super().describe(), {"userAgent": "zetaapi-python/" + __version__ + " (ccxt)"})

    async def add_account(self, login: Any, password: str, server: str, platform: str = "mt5", params: Dict[str, Any] = {}) -> Any:
        """Add a MetaTrader account to Zeta and use it from now on."""
        account = await self.privatePostV1Accounts(self.extend({"login": login, "password": password, "server": server, "platform": platform}, params))
        self.options["accountId"] = account["id"]
        return account

    async def wait_until_connected(self, timeout: float = 300, params: Dict[str, Any] = {}) -> Any:
        """Wait until the account is connected to its broker."""
        account_id = await self.get_account_id(params)
        end = self.milliseconds() + int(timeout * 1000)
        while True:
            try:
                account = await self.privateGetV1AccountsId({"id": account_id})
            except _ccxt.NetworkError:
                account = None  # a dropped connection: ask again
            status = self.safe_string(account, "status")
            if status == "connected":
                return account
            if status == "auth_failed":
                raise _ccxt.AuthenticationError(self.id + " the broker refused the login: " + self.json(account))
            if self.milliseconds() > end:
                raise _ccxt.RequestTimeout(self.id + " account is still " + str(status) + " after " + str(timeout) + " s")
            await asyncio.sleep(2)

    async def set_position_stops(self, ticket: Any, stop_loss: Any = KEEP, take_profit: Any = KEEP, params: Dict[str, Any] = {}) -> Any:
        """Change the stop loss and take profit of an open position (``None`` removes one)."""
        request: Dict[str, Any] = {"id": await self.get_account_id(params), "ticket": ticket}
        if stop_loss != KEEP:
            request["sl"] = stop_loss
        if take_profit != KEEP:
            request["tp"] = take_profit
        return self.parse_order(await self.privatePatchV1AccountsIdPositionsTicket(self.extend(request, self.omit(params, "accountId"))))


Zeta = zeta
