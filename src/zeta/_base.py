"""Logic shared by the sync and async clients."""

from __future__ import annotations

import json
import random
import re
import uuid
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from typing import Any, Callable, Dict, Iterable, Literal, Mapping, Optional, Union
from urllib.parse import quote

import httpx

from ._errors import ZetaError, error_from_response
from ._sse import Event

__version__ = "0.1.12"
DEFAULT_BASE_URL = "https://zetaapi.cloud"
USER_AGENT = f"zeta-sdk-python/{__version__}"


class _Unset:
    """Marks an argument that was not given (``None`` means "remove" for sl / tp)."""

    _instance: Optional["_Unset"] = None

    def __new__(cls) -> "_Unset":
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __repr__(self) -> str:
        return "UNSET"

    def __bool__(self) -> bool:
        return False


UNSET: Any = _Unset()

RetryMode = Literal["safe", "idempotent", "never"]
RETRY_STATUS = frozenset({429, 500, 502, 503, 504})
_KEY = re.compile(r"^[A-Za-z0-9_\-:.]{8,128}$")
Time = Union[datetime, date, str]


@dataclass
class RequestSpec:
    method: str
    path: str
    params: Dict[str, Any] = field(default_factory=dict)
    body: Any = None
    idempotency_key: Optional[str] = None
    retry: RetryMode = "never"


def headers(api_key: str, spec: Optional[RequestSpec] = None, accept: str = "application/json") -> Dict[str, str]:
    h = {"Authorization": f"Bearer {api_key}", "Accept": accept, "User-Agent": USER_AGENT}
    if spec is not None:
        if spec.body is not None:
            h["Content-Type"] = "application/json"
        if spec.idempotency_key:
            h["Idempotency-Key"] = spec.idempotency_key
    return h


def encode_body(body: Any) -> Optional[bytes]:
    return None if body is None else json.dumps(body, separators=(",", ":")).encode()


def parse_response(resp: httpx.Response) -> Any:
    text = resp.text
    body: Any = None
    if text:
        try:
            body = json.loads(text)
        except ValueError:
            body = None
    if 200 <= resp.status_code < 300:
        if text and body is None:
            raise ZetaError(resp.status_code, "invalid_response", "The answer was not JSON")
        return body
    err = error_from_response(resp.status_code, body, resp.headers.get("x-request-id"))
    ra = resp.headers.get("retry-after")
    if ra and re.fullmatch(r"\d+(\.\d+)?", ra):
        err._retry_after = float(ra)  # type: ignore[attr-defined]
    raise err


def transport_error(e: Exception) -> ZetaError:
    if isinstance(e, httpx.TimeoutException):
        err = ZetaError(0, "timeout", "No answer before the timeout")
    else:
        err = ZetaError(0, "network_error", str(e) or e.__class__.__name__)
    err.__cause__ = e
    return err


def should_retry(mode: RetryMode, err: ZetaError) -> bool:
    if mode == "never" or err.code in ("aborted", "invalid_response"):
        return False
    if not (err.status == 0 or err.status in RETRY_STATUS):
        return False
    # A recorded trade outcome (e.g. a "busy" rejection) is replayed for the same key: a retry cannot change it.
    if mode == "idempotent" and err.order is not None:
        return False
    return True


def backoff(attempt: int, base: float, maximum: float) -> float:
    """Exponential backoff with jitter: base * 2^attempt, capped, randomised to [50%, 100%]."""
    d: float = min(maximum, base * 2.0 ** attempt)
    return d / 2 + random.random() * d / 2


def retry_delay(attempt: int, err: ZetaError, base: float, maximum: float) -> float:
    ra = float(getattr(err, "_retry_after", None) or 0.0)
    return min(maximum, max(ra, backoff(attempt, base, maximum)))


def new_key(given: Optional[str]) -> str:
    if given is None:
        return str(uuid.uuid4())
    if not isinstance(given, str) or not _KEY.match(given):
        raise ZetaError(0, "invalid_idempotency_key", "idempotency_key must be 8-128 letters, digits or _ - : .")
    return given


def ticket_str(ticket: int) -> str:
    if isinstance(ticket, bool) or not isinstance(ticket, int) or ticket <= 0:
        raise ZetaError(0, "validation_failed", "ticket must be a positive integer", {"fields": {"ticket": ["a positive integer"]}})
    return str(ticket)


def seg(v: str) -> str:
    return quote(str(v), safe="")


def iso(v: Optional[Time]) -> Optional[str]:
    """datetime -> ISO 8601 (naive = UTC), date -> midnight UTC, str unchanged."""
    if v is None or isinstance(v, str):
        return v
    if isinstance(v, datetime):
        if v.tzinfo is None:
            v = v.replace(tzinfo=timezone.utc)
        return v.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
    return datetime(v.year, v.month, v.day, tzinfo=timezone.utc).isoformat().replace("+00:00", "Z")


def day(v: Optional[Time]) -> Optional[str]:
    if v is None or isinstance(v, str):
        return v
    if isinstance(v, datetime):
        if v.tzinfo is not None:
            v = v.astimezone(timezone.utc)
        return v.date().isoformat()
    return v.isoformat()


def params(**kw: Any) -> Dict[str, Any]:
    return {k: v for k, v in kw.items() if v is not None and v != ""}


def risk_body(daily_loss: Any, max_drawdown: Any, profit_target: Any, starting_balance: Any, day_starts_at: Any,
              time_zone: Any, action: Any) -> Dict[str, Any]:
    """The body of PUT /v1/accounts/{id}/risk: only what was given (the server fills in the defaults)."""
    kw = {"dailyLoss": daily_loss, "maxDrawdown": max_drawdown, "profitTarget": profit_target, "startingBalance": starting_balance,
          "dayStartsAt": day_starts_at, "timeZone": time_zone, "action": action}
    return {k: (dict(v) if isinstance(v, Mapping) else v) for k, v in kw.items() if v is not None}


def csv(symbols: Union[str, Iterable[str]]) -> str:
    return symbols if isinstance(symbols, str) else ",".join(symbols)


def place_body(
    symbol: str, side: str, volume: float, type: str = "market", price: Optional[float] = None,
    sl: Optional[float] = None, tp: Optional[float] = None, deviation: Optional[int] = None,
    expiration: Optional[Time] = None, comment: Optional[str] = None, client_ref: Optional[str] = None,
    adjust_stops: bool = False,
) -> Dict[str, Any]:
    b: Dict[str, Any] = {"symbol": symbol, "side": side, "type": type, "volume": volume}
    extra = {"price": price, "sl": sl, "tp": tp, "deviation": deviation, "expiration": iso(expiration), "comment": comment, "clientRef": client_ref}
    b.update({k: v for k, v in extra.items() if v is not None})
    if adjust_stops:
        b["adjustStops"] = True
    return b


def close_body(volume: Optional[float] = None, comment: Optional[str] = None) -> Dict[str, Any]:
    return {k: v for k, v in {"volume": volume, "comment": comment}.items() if v is not None}


def modify_body(adjust_stops: bool = False, **kw: Any) -> Dict[str, Any]:
    """Keeps None (remove) and drops UNSET (keep); datetimes become ISO strings."""
    out: Dict[str, Any] = {}
    for k, v in kw.items():
        if v is UNSET:
            continue
        out[k] = iso(v) if isinstance(v, (datetime, date)) else v
    if adjust_stops:
        out["adjustStops"] = True
    return out


HANDLER_NAMES = {
    "tick": "on_tick", "account": "on_account", "positions": "on_positions",
    "orders": "on_orders", "status": "on_status", "subscribed": "on_subscribed", "risk": "on_risk",
}
FATAL_STREAM_STATUS = frozenset({400, 401, 403, 404})


def dispatch(handlers: Mapping[str, Optional[Callable[..., Any]]], ev: Event) -> None:
    name = HANDLER_NAMES.get(ev.type)
    fn = handlers.get(name) if name else None
    if fn:
        fn(ev.data)
    on_event = handlers.get("on_event")
    if on_event:
        on_event(ev)


def stream_params(symbols: Optional[Iterable[str]]) -> Dict[str, Any]:
    s = csv(symbols) if symbols else ""
    return {"symbols": s} if s else {}


TERMINAL_STATUSES = {"auth_failed", "stopped"}


def check_wait_status(account: Mapping[str, Any]) -> bool:
    """True when connected; raises for auth_failed / stopped."""
    status = account.get("status")
    if status == "connected":
        return True
    if status == "auth_failed":
        raise ZetaError(0, "auth_failed", "The broker refused the login, password or server", {"account": dict(account)})
    if status == "stopped":
        raise ZetaError(0, "account_stopped", f"The account was stopped ({account.get('statusReason') or 'unknown reason'})", {"account": dict(account)})
    return False


def ws_url(base_url: str) -> str:
    return re.sub(r"^http", "ws", base_url.rstrip("/")) + "/v1/ws"
