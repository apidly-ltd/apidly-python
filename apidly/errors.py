"""Typed errors. Branch on ``code`` (stable host code), not on ``message``."""

from __future__ import annotations

import datetime
import email.utils
import math
import time
from typing import Any, Dict, List, Optional, Type, cast


class ApidlyError(Exception):
    """Base class of everything this package raises."""


#: Where the limit and balance refusals are explained (the section on answers that need a person).
LIMIT_DOCS_URL = (
    "https://apidly.com/docs/agent-errors-and-retries#stop-and-ask-a-person"
)

#: Codes of a launch refused because a limit or the balance was reached, and which limit each one is. Every one is set
#: outside the agent and the key, by a person, so a retry never helps (only 429 and 5xx are retried).
LIMIT_ERROR_CODES: Dict[str, str] = {
    "key_limit_reached": "key",
    "member_limit_reached": "member",
    "budget_reached": "budget",
    "hard_limit_reached": "spending",
    "child_limit_reached": "child",
    "insufficient_balance": "balance",
    "owner_debt_elsewhere": "balance",
}

_LIMIT_WHICH: Dict[str, str] = {
    "key": "This key's monthly spending limit is used up.",
    "member": "The team member's monthly spending limit is used up.",
    "budget": "The organization's monthly budget is used up.",
    "spending": "A spending limit you set would be exceeded.",
    "child": "This sub-account's monthly spending limit, set by its parent organization, is used up.",
    "balance": "The balance does not cover this.",
}


class ApidlyConnectionError(ApidlyError):
    """The request never produced an HTTP answer (network down, timeout, DNS)."""


class ApiError(ApidlyError):
    """The API answered with an error status."""

    def __init__(
        self,
        status: int,
        code: str,
        message: str,
        request_id: Optional[str] = None,
        retry_after: Optional[float] = None,
        body: Any = None,
        fields: Optional[List[Dict[str, str]]] = None,
        docs_url: Optional[str] = None,
        alternatives: Optional[List[Dict[str, Any]]] = None,
        details: Optional[Dict[str, Any]] = None,
    ) -> None:
        # ``message`` stays the API's own sentence; ``str(e)`` adds the code, the status and the request id support asks for.
        super().__init__(
            f"{message} ({code}, HTTP {status}{f', request {request_id}' if request_id else ''})"
        )
        self.status = status
        self.code = code
        self.message = message
        self.request_id = request_id
        #: Seconds from the ``retry-after`` header, when present.
        self.retry_after = retry_after
        self.body = body
        #: One ``{"path", "message"}`` per invalid field on validation errors, else ``None``.
        self.fields = fields
        #: Where this error code is explained, when the API sent it.
        self.docs_url = docs_url
        #: 409 ``plan_unavailable`` from ``servers.create``: in-stock plans like the one asked for
        #: (``planId``, ``name``, ``hourlyPriceMicros``, ``withinAgreed``), cheapest first; else ``None``.
        self.alternatives = alternatives
        #: Every other member of the error object, for example ``unmet`` (the requirements a plan cannot meet) on 409
        #: ``constraint_unavailable``; else ``None``.
        self.details = details

    def __reduce__(self) -> Any:
        # The base ``Exception`` pickles ``self.args`` (the one formatted string), which cannot rebuild this class.
        return (
            type(self),
            (
                self.status,
                self.code,
                self.message,
                self.request_id,
                self.retry_after,
                self.body,
                self.fields,
                self.docs_url,
                self.alternatives,
                self.details,
            ),
        )

    @property
    def is_limit(self) -> bool:
        """True for a launch refused by a limit or the balance (``key_limit_reached``, ``member_limit_reached``,
        ``budget_reached``, ``hard_limit_reached``, ``child_limit_reached``, ``insufficient_balance``,
        ``owner_debt_elsewhere``). A person
        changes these outside the agent; never retry."""
        return self.code in LIMIT_ERROR_CODES

    @property
    def limit_kind(self) -> Optional[str]:
        """Which limit was reached: ``"key"``, ``"member"``, ``"budget"``, ``"spending"``, ``"child"`` (a
        sub-account's limit set by its parent) or ``"balance"``; ``None`` for any other error."""
        return LIMIT_ERROR_CODES.get(self.code)


def is_limit_error(err: object) -> bool:
    """True when ``err`` is an API answer that refused a launch because of a limit or the balance. Branch on it to stop
    and report instead of retrying."""
    return isinstance(err, ApiError) and err.is_limit


class ValidationError(ApiError):
    """400, and 422 ``idempotency_key_reused``."""


class AuthenticationError(ApiError):
    """401: missing, malformed, unknown, revoked or expired key."""


class InsufficientBalanceError(ApiError):
    """402: ``insufficient_balance``, or ``owner_debt_elsewhere`` (the organization's owner has an unpaid balance on another organization they own)."""


class PermissionDeniedError(ApiError):
    """403: ``forbidden``, ``insufficient_scope``, ``org_suspended``, ``instance_suspended`` (Apidly put the server on hold: only support can lift it, a start is refused), ``key_limit_reached`` (a key's monthly limit; it covers volumes as well as servers) ``member_limit_reached`` (a team member's monthly limit; it covers servers, reserved terms, sub-accounts, endpoints and volumes), ``child_limit_reached`` (a sub-account's monthly limit set by its parent), or ``interactive_sign_in_required`` (an API key may not grant admin-level access: a person does it in the console)."""


class NotFoundError(ApiError):
    """404."""


class ConflictError(ApiError):
    """409: the current state does not allow it (``ownership_debt``: ownership cannot move while the organization owes money; add credit first; ``server_limit_reached`` and ``gpu_limit_reached``: the organization is at its limit of active servers or of GPUs active at once, so stop or destroy a server, ask for fewer GPUs, or ask support to raise the limit)."""


class RateLimitError(ApiError):
    """429. See ``retry_after``."""


class ServerError(ApiError):
    """5xx (``no_capacity`` is a 503: no host has room right now; ``servers.create``, ``start``, ``restart`` and ``redeploy`` can answer it, so try again later)."""


def _class_for(status: int) -> Type[ApiError]:
    if status in (400, 422):
        return ValidationError
    return {
        401: AuthenticationError,
        402: InsufficientBalanceError,
        403: PermissionDeniedError,
        404: NotFoundError,
        409: ConflictError,
        429: RateLimitError,
    }.get(status, ServerError if status >= 500 else ApiError)


#: Deprecated error codes an older API may still send, mapped to the current code. ``code`` on a raised error is always
#: the current one, so code that checks for ``rental_ended`` also handles an answer that said ``contract_expired``.
LEGACY_ERROR_CODES: Dict[str, str] = {
    "contract_expired": "rental_ended",
}


def _current_code(code: str) -> str:
    return LEGACY_ERROR_CODES.get(code, code)


def retry_after_seconds(
    value: Optional[str], now: Optional[float] = None
) -> Optional[float]:
    """Seconds to wait from a ``retry-after`` header: delay-seconds (``"3"``) or an HTTP date; ``None`` when absent,
    unreadable or not in the future."""
    s = (value or "").strip()
    if not s:
        return None
    try:
        seconds = float(s)
    except ValueError:
        try:
            at = email.utils.parsedate_to_datetime(s)
        except (TypeError, ValueError, IndexError):
            return None
        if at.tzinfo is None:
            at = at.replace(tzinfo=datetime.timezone.utc)
        seconds = float(
            math.ceil(at.timestamp() - (time.time() if now is None else now))
        )
    return seconds if seconds > 0 and math.isfinite(seconds) else None


_NAMED_MEMBERS = frozenset(
    {"code", "message", "requestId", "docsUrl", "fields", "alternatives"}
)


def _details_of(err: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    rest = {k: v for k, v in err.items() if k not in _NAMED_MEMBERS}
    return rest or None


def fallback_message(status: int, reason: str = "") -> str:
    """The sentence for an error answer without our envelope (a proxy, an old server): what happened and what to do
    about it, by kind of status, so a 401 never tells the reader to "retry in a moment"."""
    head = f"The request failed with HTTP {status}{f' ({reason})' if reason else ''}."
    if status == 401:
        return f"{head} The API key is missing, wrong or revoked: check the api_key argument or APIDLY_API_KEY."
    if status == 403:
        return f"{head} The key or the member's role may not do this: check the key's scope."
    if status in (404, 405):
        return f"{head} The answer did not come from the Apidly API: check the base_url argument."
    if status == 429 or status >= 500:
        return f"{head} Retry in a moment, and contact support with the request id if it continues."
    return f"{head} Check the request, and contact support with the request id if it continues."


def error_from_response(
    status: int, body: Any, headers: Dict[str, str], reason: str = ""
) -> ApiError:
    """Build the typed error for an HTTP failure. ``reason`` (the status's phrase) goes in the fallback message."""
    found: Any = (
        cast(Dict[str, Any], body).get("error") if isinstance(body, dict) else None
    )
    err = cast(Dict[str, Any], found) if isinstance(found, dict) else {}
    retry = retry_after_seconds(headers.get("retry-after"))
    cls = _class_for(status)
    code = _current_code(str(err.get("code") or f"http_{status}"))
    said = str(err.get("message") or fallback_message(status, reason))
    kind = LIMIT_ERROR_CODES.get(code)
    if kind:
        # A limit refusal says which limit, who changes it and that a retry cannot help.
        said = (
            f"{said}{'' if said[-1:] in '.!?' else '.'} {_LIMIT_WHICH[kind]} It is set outside the agent and the key: "
            f"a person changes it in the console. Do not retry. See {LIMIT_DOCS_URL}"
        )
    return cls(
        status,
        code,
        said,
        headers.get("x-request-id")
        or (str(err["requestId"]) if err.get("requestId") else None),
        retry,
        body,
        err.get("fields") if isinstance(err.get("fields"), list) else None,
        str(err["docsUrl"])
        if err.get("docsUrl")
        else (LIMIT_DOCS_URL if kind else None),
        err.get("alternatives") if isinstance(err.get("alternatives"), list) else None,
        _details_of(err),
    )
