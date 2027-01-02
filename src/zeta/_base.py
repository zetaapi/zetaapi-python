"""Logic shared by the sync and async clients."""

from __future__ import annotations

import asyncio
import json
import random
import re
import uuid
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from typing import Any, Callable, Dict, Iterable, List, Literal, Mapping, Optional, Set, Union
from urllib.parse import quote

import httpx

from ._errors import ZetaError, error_from_response
from ._sse import Event

__version__ = "0.2.0"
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
    timeout: Optional[float] = None  # seconds for this request; None = the client's timeout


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


# Close all works through the positions one after another: the answer can take over a minute.
CLOSE_ALL_TIMEOUT = 100.0


def invalid(name: str, problem: str) -> ZetaError:
    return ZetaError(0, "validation_failed", f"{name} must be {problem}", {"fields": {name: [problem]}})


def not_none(**kw: Any) -> None:
    """Fields the API cannot remove: None is refused here (leave the argument out to keep the value)."""
    for name, v in kw.items():
        if v is None:
            raise invalid(name, "a number (leave it out to keep the value)")


def params(**kw: Any) -> Dict[str, Any]:
    return {k: v for k, v in kw.items() if v is not None and v != ""}


def risk_body(daily_loss: Any, max_drawdown: Any, profit_target: Any, starting_balance: Any, day_starts_at: Any,
              time_zone: Any, action: Any) -> Dict[str, Any]:
    """The body of PUT /v1/accounts/{id}/risk: only what was given (the server fills in the defaults)."""
    kw = {"dailyLoss": daily_loss, "maxDrawdown": max_drawdown, "profitTarget": profit_target, "startingBalance": starting_balance,
          "dayStartsAt": day_starts_at, "timeZone": time_zone, "action": action}
    return {k: (dict(v) if isinstance(v, Mapping) else v) for k, v in kw.items() if v is not None}


def trailing_body(distance: float, units: Any, activate_after: Any, step: Any) -> Dict[str, Any]:
    """The body of PUT .../positions/{ticket}/trailing-stop: only what was given (the server fills in the defaults)."""
    body: Dict[str, Any] = {"distance": distance}
    extra = {"units": units, "activateAfter": activate_after, "step": step}
    body.update({k: v for k, v in extra.items() if v is not None})
    return body


def key_body(name: str, account_ids: Iterable[str], scope: Optional[str], expires_in_minutes: Optional[int],
             expires_at: Optional[Time]) -> Dict[str, Any]:
    """The body of POST /v1/keys: only what was given (the server fills in the defaults)."""
    if isinstance(account_ids, str):  # one id given without a list
        account_ids = [account_ids]
    body: Dict[str, Any] = {"name": name, "accountIds": list(account_ids)}
    extra = {"scope": scope, "expiresInMinutes": expires_in_minutes, "expiresAt": iso(expires_at)}
    body.update({k: v for k, v in extra.items() if v is not None})
    return body


def connect_link_body(account_id: Optional[str], platform: Optional[str], server: Optional[str], login: Optional[int],
                      read_only: Optional[bool], external_ref: Optional[str], tags: Optional[Iterable[str]],
                      expires_in_minutes: Optional[int], return_url: Optional[str]) -> Dict[str, Any]:
    """The body of POST /v1/connect-links: only what was given (the server fills in the defaults)."""
    if isinstance(tags, str):  # one tag given without a list
        tags = [tags]
    kw = {"accountId": account_id, "platform": platform, "server": server, "login": login, "readOnly": read_only,
          "externalRef": external_ref, "tags": None if tags is None else list(tags), "expiresInMinutes": expires_in_minutes,
          "returnUrl": return_url}
    return {k: v for k, v in kw.items() if v is not None}


def connect_link_done(link: Mapping[str, Any]) -> bool:
    """True once a connect link is no longer open or connecting."""
    return link.get("status") not in ("open", "connecting")


_ACCOUNT_KEYS = {"external_ref": "externalRef", "read_only": "readOnly", "sleep_after_minutes": "sleepAfterMinutes"}


def account_body(login: int, password: str, server: str, platform: Optional[str], external_ref: Optional[str],
                 read_only: Optional[bool], sleep_after_minutes: Optional[int], tags: Optional[Iterable[str]]) -> Dict[str, Any]:
    """The body of POST /v1/accounts: only what was given."""
    return {"login": login, "password": password, "server": server,
            **params(platform=platform, externalRef=external_ref, readOnly=read_only, sleepAfterMinutes=sleep_after_minutes,
                     tags=None if tags is None else tag_list(tags))}


def tag_list(tags: Union[str, Iterable[str]]) -> List[str]:
    return [tags] if isinstance(tags, str) else list(tags)  # one tag given without a list


def account_update_body(sleep_after_minutes: Any, tags: Any) -> Dict[str, Any]:
    """The body of PATCH /v1/accounts/{id}: UNSET is left out (unchanged), None is kept."""
    body: Dict[str, Any] = {}
    if sleep_after_minutes is not UNSET:
        body["sleepAfterMinutes"] = sleep_after_minutes
    if tags is not UNSET:
        body["tags"] = [] if tags is None else tag_list(tags)
    return body


def bulk_add_body(accounts: Iterable[Mapping[str, Any]]) -> Dict[str, Any]:
    """The body of POST /v1/bulk/accounts. Each account: the arguments of accounts.create by name
    (external_ref or externalRef: both are understood); None values are left out."""
    return {"accounts": [_bulk_account(a) for a in accounts]}


def _bulk_account(a: Mapping[str, Any]) -> Dict[str, Any]:
    out = {_ACCOUNT_KEYS.get(k, k): v for k, v in a.items() if v is not None}
    if "tags" in out:
        out["tags"] = tag_list(out["tags"])
    return out


def bulk_select_body(account_ids: Optional[Iterable[str]], tag: Optional[str], cursor: Optional[str]) -> Dict[str, Any]:
    """The body of POST /v1/bulk/accounts/wake and /sleep: the ids, or a tag (with the cursor)."""
    if isinstance(account_ids, str):  # one id given without a list
        account_ids = [account_ids]
    return params(accountIds=None if account_ids is None else list(account_ids), tag=tag, cursor=cursor)


def csv(symbols: Union[str, Iterable[str]]) -> str:
    return symbols if isinstance(symbols, str) else ",".join(symbols)


def tag_filter(tag: Union[str, Iterable[str], None]) -> Optional[str]:
    """The tag filter of accounts.list. An empty one is refused: it would list every account."""
    if tag is None:
        return None
    s = csv(tag)
    if not s:
        raise invalid("tag", "at least one tag")
    return s


def str_list(v: Union[str, Iterable[str]]) -> List[str]:
    """A str is one value (or several with commas), as on the SSE stream."""
    return v.split(",") if isinstance(v, str) else [str(x) for x in v]


def place_body(
    symbol: str, side: str, volume: float, type: str = "market", price: Optional[float] = None,
    sl: Optional[float] = None, tp: Optional[float] = None, deviation: Optional[int] = None,
    expiration: Optional[Time] = None, comment: Optional[str] = None, client_ref: Optional[str] = None,
    adjust_stops: bool = False, stop_limit_price: Optional[float] = None, sl_units: Optional[str] = None, tp_units: Optional[str] = None,
) -> Dict[str, Any]:
    b: Dict[str, Any] = {"symbol": symbol, "side": side, "type": type, "volume": volume}
    extra = {"price": price, "stopLimitPrice": stop_limit_price, "sl": sl, "tp": tp, "slUnits": sl_units, "tpUnits": tp_units,
             "deviation": deviation, "expiration": iso(expiration), "comment": comment, "clientRef": client_ref}
    b.update({k: v for k, v in extra.items() if v is not None})
    if adjust_stops:
        b["adjustStops"] = True
    return b


def close_body(volume: Optional[float] = None, comment: Optional[str] = None) -> Dict[str, Any]:
    return {k: v for k, v in {"volume": volume, "comment": comment}.items() if v is not None}


def by_ticket(by: int) -> int:
    """The opposite position of a close-by, checked like a ticket."""
    if isinstance(by, bool) or not isinstance(by, int) or by <= 0:
        raise ZetaError(0, "validation_failed", "by must be a positive integer", {"fields": {"by": ["a positive integer"]}})
    return by


def close_all_body(symbol: Optional[str] = None, side: Optional[str] = None, comment: Optional[str] = None) -> Dict[str, Any]:
    return {k: v for k, v in {"symbol": symbol, "side": side, "comment": comment}.items() if v is not None}


def modify_body(adjust_stops: bool = False, sl_units: Optional[str] = None, tp_units: Optional[str] = None, **kw: Any) -> Dict[str, Any]:
    """Keeps None (remove) and drops UNSET (keep); datetimes become ISO strings."""
    out: Dict[str, Any] = {}
    for k, v in kw.items():
        if v is UNSET:
            continue
        out[k] = iso(v) if isinstance(v, (datetime, date)) else v
    if sl_units is not None:
        out["slUnits"] = sl_units
    if tp_units is not None:
        out["tpUnits"] = tp_units
    if adjust_stops:
        out["adjustStops"] = True
    return out


HANDLER_NAMES = {
    "tick": "on_tick", "account": "on_account", "positions": "on_positions",
    "orders": "on_orders", "status": "on_status", "subscribed": "on_subscribed", "risk": "on_risk",
    "candle": "on_candle", "deal": "on_deal", "copy": "on_copy",
}
FATAL_STREAM_STATUS = frozenset({400, 401, 403, 404})


def dispatch(handlers: Mapping[str, Optional[Callable[..., Any]]], ev: Event,
             after: Optional[Callable[[Any], None]] = None) -> None:
    """Calls the handler of the event, then on_event. ``after`` gets what each returned (asyncio: see spawn)."""
    name = HANDLER_NAMES.get(ev.type)
    fn = handlers.get(name) if name else None
    if fn:
        r = fn(ev.data)
        if after:
            after(r)
    on_event = handlers.get("on_event")
    if on_event:
        r = on_event(ev)
        if after:
            after(r)


def spawn(r: Any, tasks: Set["asyncio.Future[Any]"], failed: Callable[[BaseException], None]) -> None:
    """A handler that returned a coroutine: run it as a task. The task is kept in ``tasks`` until it
    is done (an unreferenced task can be garbage collected); what it raises goes to ``failed``."""
    if not asyncio.iscoroutine(r):
        return
    task = asyncio.ensure_future(r)
    tasks.add(task)

    def done(t: "asyncio.Future[Any]") -> None:
        tasks.discard(t)
        if t.cancelled():
            return
        e = t.exception()
        if e is not None:
            try:
                failed(e)
            except Exception:
                pass

    task.add_done_callback(done)


def handler_error(e: BaseException) -> ZetaError:
    err = ZetaError(0, "handler_error", str(e))
    err.__cause__ = e
    return err


def stream_params(symbols: Optional[Union[str, Iterable[str]]], candles: Optional[Union[str, Iterable[str]]] = None,
                  deals: bool = False) -> Dict[str, Any]:
    out: Dict[str, Any] = {}
    s = csv(symbols) if symbols else ""
    if s:
        out["symbols"] = s
    c = csv(candles) if candles else ""
    if c:
        out["candles"] = c
    if deals:
        out["deals"] = "true"
    return out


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
