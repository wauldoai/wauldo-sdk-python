"""Low-level HTTP transport with retry and exponential backoff."""

from __future__ import annotations

import logging
import socket
import time
from typing import Callable, Optional
from urllib.error import HTTPError, URLError
from urllib.request import Request

from .exceptions import (
    AgentConnectionError,
    AgentTimeoutError,
    ServerError,
    WauldoError,
    http_client_error_from_response,
)
from .http_pool import ConnectionPool, drain

logger = logging.getLogger("wauldo")

#: Longest ``Retry-After`` worth waiting for inside one call. Beyond it the
#: server is naming a quota window (a daily quota answers with the time left
#: until it resets), not a pause: the error is raised at once, and its
#: ``retry_after`` says when to come back.
MAX_RETRY_AFTER_SEC: float = 30.0


def retry_after_too_long(headers) -> bool:
    """True when ``Retry-After`` (seconds) asks for more than :data:`MAX_RETRY_AFTER_SEC`."""
    value = headers.get("Retry-After") if headers else None
    if not value:
        return False
    try:
        return float(value) > MAX_RETRY_AFTER_SEC
    except ValueError:
        return False


class HttpTransport:
    """Handles HTTP requests with retry, backoff, and event hooks."""

    def __init__(
        self,
        timeout: int,
        max_retries: int,
        retry_backoff: float,
        headers_fn: Callable[[], dict[str, str]],
        on_request: Optional[Callable[[str, str], None]] = None,
        on_response: Optional[Callable[[int, float], None]] = None,
        on_error: Optional[Callable[[Exception], None]] = None,
    ) -> None:
        self.timeout = timeout
        # Counts attempts, not retries: 1 sends the request once. Below 1 it
        # used to send nothing and fail every call.
        self.max_retries = max(1, max_retries)
        self.retry_backoff = retry_backoff
        self._headers_fn = headers_fn
        self._on_request = on_request
        self._on_response = on_response
        self._on_error = on_error
        self._pool = ConnectionPool()

    def execute(
        self,
        method: str,
        url: str,
        data: Optional[bytes] = None,
        timeout_ms: Optional[int] = None,
        content_type: Optional[str] = None,
    ) -> bytes:
        """Execute HTTP request with exponential backoff on retryable errors.

        ``content_type`` replaces the default ``Content-Type`` (JSON), e.g.
        for a multipart upload.
        """
        effective_timeout = timeout_ms / 1000.0 if timeout_ms else self.timeout
        # The message only: an exception held in this frame would be a cycle
        # (its traceback holds the frame) keeping the transport and its pool
        # alive after a retry that succeeded.
        last_error: Optional[str] = None
        for attempt in range(self.max_retries):
            if self._on_request:
                self._on_request(method, url)
            logger.debug("Request: %s %s", method, url)
            start = time.monotonic()
            headers = self._headers_fn()
            if content_type:
                headers["Content-Type"] = content_type
            req = Request(url, data=data, headers=headers, method=method)
            try:
                with self._pool.urlopen(req, effective_timeout) as resp:
                    body = resp.read()
                    elapsed = (time.monotonic() - start) * 1000
                    logger.debug("Response: %s in %.0fms", resp.status, elapsed)
                    if self._on_response:
                        self._on_response(resp.status, elapsed)
                    return bytes(body)
            except HTTPError as e:
                last_error = str(e)
                if (
                    e.code in (429, 500, 502, 503, 504)
                    and attempt < self.max_retries - 1
                    and not retry_after_too_long(e.headers)
                ):
                    delay = self._backoff_delay(attempt, e)
                    logger.warning(
                        "Retry %d/%d: HTTP %d — backoff %.1fs",
                        attempt + 1, self.max_retries, e.code, delay,
                    )
                    drain(e)  # its connection serves the retry
                    time.sleep(delay)
                    continue
                body_text = e.read().decode() if e.fp else ""
                error = http_client_error_from_response(
                    e.url, e.code, e.reason, e.headers, body_text
                )
                if self._on_error:
                    self._on_error(error)
                raise error from e
            except socket.timeout as e:
                if self._on_error:
                    self._on_error(e)
                raise AgentTimeoutError(f"Request timed out: {e}") from e
            except URLError as e:
                last_error = str(e)
                if attempt < self.max_retries - 1:
                    delay = self._backoff_delay(attempt)
                    logger.warning(
                        "Retry %d/%d: connection error — backoff %.1fs",
                        attempt + 1, self.max_retries, delay,
                    )
                    time.sleep(delay)
                    continue
                if self._on_error:
                    self._on_error(e)
                if isinstance(e.reason, socket.timeout):
                    raise AgentTimeoutError(f"Request timed out: {e}") from e
                raise AgentConnectionError(f"Request failed: {e}") from e
            except Exception as e:
                if self._on_error:
                    self._on_error(e)
                raise WauldoError(f"Request failed: {e}") from e
        raise AgentConnectionError(
            f"Request failed after {self.max_retries} attempts: {last_error}"
        )

    def _backoff_delay(self, attempt: int, error: Optional[HTTPError] = None) -> float:
        """Calculate backoff delay, respecting Retry-After header on 429."""
        if error and error.code == 429:
            retry_after = error.headers.get("Retry-After") if error.headers else None
            if retry_after:
                try:
                    return float(retry_after)
                except ValueError:
                    pass
        return float(self.retry_backoff * (2 ** attempt))
