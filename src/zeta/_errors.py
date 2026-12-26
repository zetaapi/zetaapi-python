from __future__ import annotations

from typing import Any, Dict, Mapping, Optional

_CODE_BY_STATUS = {
    400: "bad_request", 401: "unauthorized", 403: "forbidden", 404: "not_found", 409: "conflict",
    422: "rejected", 429: "rate_limited", 502: "bad_gateway", 503: "unavailable", 504: "timeout",
}


class ZetaError(Exception):
    """Every failure the SDK reports. Branch on ``code``, never on ``message``.

    ``status`` is the HTTP status, or 0 when no answer arrived (``network_error``,
    ``timeout``, ``connection_lost``, ``closed``).
    """

    def __init__(
        self,
        status: int,
        code: str,
        message: str,
        details: Optional[Mapping[str, Any]] = None,
        request_id: Optional[str] = None,
    ) -> None:
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message
        self.details: Optional[Dict[str, Any]] = dict(details) if details is not None else None
        self.request_id = request_id

    @property
    def order(self) -> Optional[Dict[str, Any]]:
        """For a rejected trade: Zeta's record of it (``error.details.order``)."""
        o = (self.details or {}).get("order")
        return o if isinstance(o, dict) else None

    @property
    def idempotency_key(self) -> Optional[str]:
        """The Idempotency-Key the SDK used for a trading call (retry yourself with the same one)."""
        k = (self.details or {}).get("idempotencyKey")
        return k if isinstance(k, str) else None

    @property
    def retryable(self) -> bool:
        return self.status == 0 or self.status == 429 or self.status >= 500

    def with_key(self, key: Optional[str]) -> "ZetaError":
        if not key or self.idempotency_key:
            return self
        err = ZetaError(self.status, self.code, self.message, {**(self.details or {}), "idempotencyKey": key}, self.request_id)
        err.__cause__ = self.__cause__
        return err

    def __repr__(self) -> str:
        return f"ZetaError(status={self.status}, code={self.code!r}, message={self.message!r}, request_id={self.request_id!r})"

    def __str__(self) -> str:
        return f"{self.code}: {self.message}" + (f" (status {self.status})" if self.status else "")


def error_from_response(status: int, body: Any, header_request_id: Optional[str] = None) -> ZetaError:
    e = body.get("error") if isinstance(body, dict) else None
    fallback = _CODE_BY_STATUS.get(status, "server_error" if status >= 500 else "http_error")
    if isinstance(e, dict):
        code = e.get("code")
        msg = e.get("message")
        rid = e.get("requestId")
        details = e.get("details")
        return ZetaError(
            status,
            code if isinstance(code, str) else fallback,
            msg if isinstance(msg, str) else f"HTTP {status}",
            details if isinstance(details, dict) else None,
            rid if isinstance(rid, str) else header_request_id,
        )
    return ZetaError(status, fallback, f"HTTP {status}", None, header_request_id)
