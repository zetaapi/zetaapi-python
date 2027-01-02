from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, List, Optional


@dataclass(frozen=True)
class SseMessage:
    event: str
    data: str
    id: Optional[str] = None


@dataclass(frozen=True)
class Event:
    """A live event: ``type`` is status, account, positions, orders, tick, subscribed, risk, candle or deal.

    ``data`` is the parsed JSON. ``account_id`` is set on WebSocket events.
    """

    type: str
    data: Any
    account_id: Optional[str] = None


class SseParser:
    """Incremental Server-Sent Events parser (WHATWG rules): \\n, \\r\\n and \\r line ends,
    multi-line ``data:``, comments (``: keepalive``), ``retry:`` and frames split across chunks."""

    def __init__(self, on_message: Callable[[SseMessage], None], on_comment: Optional[Callable[[str], None]] = None) -> None:
        self._on_message = on_message
        self._on_comment = on_comment
        self._buf = ""
        self._event = ""
        self._data: List[str] = []
        self._id: Optional[str] = None
        self.retry_ms: Optional[int] = None
        self.last_event_id: Optional[str] = None

    def push(self, chunk: str) -> None:
        self._buf += chunk
        buf = self._buf
        start = 0
        n = len(buf)
        while True:
            i = start
            while i < n and buf[i] != "\n" and buf[i] != "\r":
                i += 1
            if i >= n:
                break
            if buf[i] == "\r" and i == n - 1:
                break  # may be the first half of \r\n
            line = buf[start:i]
            start = i + 2 if buf[i] == "\r" and buf[i + 1] == "\n" else i + 1
            self._line(line)
        self._buf = buf[start:]

    def _line(self, line: str) -> None:
        if line == "":
            self._dispatch()
            return
        if line.startswith(":"):
            if self._on_comment:
                self._on_comment(line[1:].lstrip())
            return
        field, sep, value = line.partition(":")
        if sep and value.startswith(" "):
            value = value[1:]
        if field == "event":
            self._event = value
        elif field == "data":
            self._data.append(value)
        elif field == "id":
            if "\0" not in value:
                self._id = value
        elif field == "retry":
            if value.isdigit():
                self.retry_ms = int(value)

    def _dispatch(self) -> None:
        if self._id is not None:
            self.last_event_id = self._id
        if self._data:
            self._on_message(SseMessage(self._event or "message", "\n".join(self._data), self._id))
        self._event = ""
        self._data = []
