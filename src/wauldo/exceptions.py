"""
Custom exceptions for Wauldo SDK.
"""

import json
import urllib.error
from typing import Any, Optional


class WauldoError(Exception):
    """Base exception for all Wauldo errors."""

    def __init__(self, message: str, code: Optional[int] = None, data: Optional[Any] = None):
        super().__init__(message)
        self.message = message
        self.code = code
        self.data = data

    def __str__(self) -> str:
        if self.code:
            return f"[{self.code}] {self.message}"
        return self.message


class AgentConnectionError(WauldoError):
    """Raised when connection to MCP server fails."""

    def __init__(self, message: str = "Failed to connect to MCP server"):
        super().__init__(message, code=-32000)


class ServerError(WauldoError):
    """Raised when server returns an error response."""

    pass


class HttpError(ServerError, urllib.error.HTTPError):
    """An HTTP error status (4xx/5xx) from the Wauldo HTTP API clients.

    A :class:`ServerError`, so ``except WauldoError`` catches it with the
    SDK's other errors, and a ``urllib.error.HTTPError`` (what these clients
    raised before), so existing ``except HTTPError`` code keeps working and
    the message reads as before.

    Attributes:
        code: the HTTP status (also ``status``).
        body: the response body, as text (the server's JSON error, usually).
        headers: the response headers (``Retry-After`` on a 429, for one).
    """

    def __init__(self, url: str, status: int, reason: str, headers: Any, body: str):
        message = f"{reason}: {body}"
        urllib.error.HTTPError.__init__(self, url, status, message, headers, None)
        # Set directly: WauldoError.__init__ would chain into HTTPError.__init__.
        self.message = message
        self.data = None
        self.body = body

    def __str__(self) -> str:
        return urllib.error.HTTPError.__str__(self)


class RateLimitError(HttpError):
    """An HTTP 429 with retry and quota metadata from the server.

    ``retry_after`` is seconds, ``limit`` and ``remaining`` are request
    counts, and ``reset_at`` is a Unix timestamp when the server provides it.
    Any field is ``None`` when that response did not include the information.
    """

    def __init__(self, url: str, reason: str, headers: Any, body: str):
        super().__init__(url, 429, reason, headers, body)
        details = _rate_limit_details(body)
        self.retry_after = _header_number(headers, "Retry-After")
        if self.retry_after is None:
            self.retry_after = details.get("retry_after_seconds", details.get("retry_after"))
        if self.retry_after is None:
            self.retry_after = _header_number(headers, "RateLimit-Reset")
        self.limit = _header_number(headers, "RateLimit-Limit")
        if self.limit is None:
            self.limit = _header_number(headers, "X-RateLimit-Limit")
        if self.limit is None:
            self.limit = details.get("limit")
        self.remaining = _header_number(headers, "RateLimit-Remaining")
        if self.remaining is None:
            self.remaining = _header_number(headers, "X-RateLimit-Remaining")
        if self.remaining is None:
            self.remaining = details.get("remaining")
        if self.remaining is None and self.limit is not None and details.get("current") is not None:
            self.remaining = max(0, self.limit - details["current"])
        self.reset_at = _header_number(headers, "X-RateLimit-Reset")
        if self.reset_at is None:
            self.reset_at = details.get("reset_at_unix", details.get("reset_at"))


def _header_number(headers: Any, name: str) -> Optional[float]:
    if headers is None:
        return None
    value = headers.get(name)
    try:
        parsed = float(value)
    except (TypeError, ValueError):
        return None
    return parsed if parsed >= 0 else None


def _rate_limit_details(body: str) -> dict[str, float]:
    import json

    try:
        error = json.loads(body).get("error", {})
    except (TypeError, ValueError, AttributeError):
        return {}
    nested = error.get("details", {}) if isinstance(error, dict) else {}
    if not isinstance(nested, dict):
        nested = {}
    values = {
        "limit": nested.get("limit"),
        "remaining": nested.get("remaining"),
        "current": nested.get("current"),
        "reset_at": nested.get("reset_at"),
        "reset_at_unix": nested.get("reset_at_unix"),
        "retry_after": error.get("retry_after") if isinstance(error, dict) else None,
        "retry_after_seconds": nested.get("retry_after_seconds"),
    }
    return {
        key: float(value)
        for key, value in values.items()
        if isinstance(value, (int, float)) and not isinstance(value, bool) and value >= 0
    }


def http_error_from_response(url: str, status: int, reason: str, headers: Any, body: str) -> HttpError:
    """Return a typed 429 while keeping other HTTP error behavior unchanged."""
    if status == 429:
        return RateLimitError(url, reason, headers, body)
    return HttpError(url, status, reason, headers, body)


def http_client_error_from_response(
    url: str, status: int, reason: str, headers: Any, body: str
) -> ServerError:
    """Keep HttpClient's legacy ServerError message, with typed 429 metadata."""
    if status == 429:
        return http_error_from_response(url, status, reason, headers, body)
    try:
        payload = json.loads(body)
        details = payload.get("error", {}) if isinstance(payload, dict) else {}
        message = details.get("message", body) if isinstance(details, dict) else body
    except (TypeError, ValueError):
        message = body
    return ServerError(f"HTTP {status}: {message}", code=status)


class ValidationError(WauldoError):
    """Raised when input validation fails."""

    def __init__(self, message: str, field: Optional[str] = None):
        super().__init__(message, code=-32602)
        self.field = field


class UnsupportedOperationError(ServerError):
    """Raised when an operation is outside the authenticated plan's API surface.

    A ``ServerError`` with code 403, as the TypeScript and Rust SDKs raise for the same
    refusal: ``except ServerError`` catches it in all three.
    """

    def __init__(self, message: str):
        super().__init__(message, code=403)


class AgentTimeoutError(WauldoError):
    """Raised when operation times out."""

    def __init__(self, message: str = "Operation timed out", timeout: Optional[float] = None):
        super().__init__(message, code=-32001)
        self.timeout = timeout


class TaskTimeoutError(AgentTimeoutError, TimeoutError):
    """Raised when a task has not settled within the time a wait allowed.

    Raised by ``AgentsClient.wait_for_task``, ``run_and_wait`` and the
    fallback of ``stream_task``. The task itself is not affected: it keeps
    running on the server, and ``get_task(task_id)`` reads it later.

    Also an :class:`AgentTimeoutError` and a builtin :class:`TimeoutError`,
    so ``except TimeoutError`` (what these methods raised before) still
    catches it.

    Attributes:
        task_id: the task waited for.
        last_status: its status at the last read (``"queued"``, ``"running"``…).
        timeout: the wait, in seconds.
    """

    def __init__(self, message: str, *, task_id: str, last_status: str, timeout: float):
        super().__init__(message, timeout=timeout)
        self.task_id = task_id
        self.last_status = last_status

    def __str__(self) -> str:
        # The message alone, as the builtin TimeoutError raised before printed it.
        return self.message


class ToolNotFoundError(WauldoError):
    """Raised when requested tool is not available."""

    def __init__(self, tool_name: str):
        super().__init__(f"Tool not found: {tool_name}", code=-32601)
        self.tool_name = tool_name
