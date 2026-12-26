from __future__ import annotations

import json
from typing import Any, Callable, Dict, List, Optional, Union

import httpx
import pytest

ACC = "11111111-1111-4111-8111-111111111111"

Reply = Union[Dict[str, Any], Exception]


class Script:
    """A MockTransport handler answering from a list and recording every request."""

    def __init__(self, replies: List[Reply]) -> None:
        self.replies = list(replies)
        self.calls: List[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.calls.append(request)
        if not self.replies:
            raise AssertionError("no more replies")
        r = self.replies.pop(0)
        if isinstance(r, Exception):
            raise r
        body = r.get("body")
        return httpx.Response(r["status"], headers=r.get("headers"), content=None if body is None else json.dumps(body).encode())

    def body(self, i: int) -> Any:
        c = self.calls[i].content
        return json.loads(c) if c else None

    def header(self, i: int, name: str) -> Optional[str]:
        return self.calls[i].headers.get(name)


def ok(body: Any, status: int = 200, **headers: str) -> Dict[str, Any]:
    return {"status": status, "body": body, "headers": headers or None}


def api_error(status: int, code: str, **extra: Any) -> Dict[str, Any]:
    return {"status": status, "body": {"error": {"code": code, "message": f"msg {code}", "requestId": "req-1", **extra}}}


def order(**kw: Any) -> Dict[str, Any]:
    return {"id": "o1", "action": "place", "status": "filled", "position": 123, **kw}


@pytest.fixture
def script() -> Callable[[List[Reply]], Script]:
    return Script
