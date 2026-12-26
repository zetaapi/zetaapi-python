"""One WebSocket for several accounts: prices plus trading on the same connection.

pip install "zetaapi[ws]"
ZETA_API_KEY=zk_... ACCOUNT_IDS=id1,id2 python examples/websocket.py
"""

import asyncio
import os

from zeta import AsyncZeta


async def main() -> None:
    async with AsyncZeta(api_key=os.environ["ZETA_API_KEY"]) as zeta, zeta.ws() as ws:
        for account_id in os.environ["ACCOUNT_IDS"].split(","):
            await ws.subscribe(account_id, ["EURUSD", "XAUUSD"])

        # Trades answer on the same socket; the SDK adds the idempotencyKey:
        # order = await ws.place_order(account_id, "EURUSD", "buy", 0.01)

        async for ev in ws:
            if ev.type == "tick":
                print(ev.account_id[:8], ev.data["symbol"], ev.data["bid"], ev.data["ask"])
            elif ev.type == "status":
                print(ev.account_id[:8], "status", ev.data["status"])


asyncio.run(main())
