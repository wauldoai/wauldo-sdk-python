"""SSE streaming helpers for the HTTP client."""

from __future__ import annotations

import codecs
import json
import logging
from collections.abc import Iterable, Iterator
from typing import Optional
from urllib.error import HTTPError
from urllib.request import Request

from .exceptions import AgentConnectionError, ServerError, http_error_from_response
from .http_pool import urlopen

logger = logging.getLogger("wauldo")


def stream_chat_sse(
    url: str,
    data: bytes,
    headers: dict[str, str],
    timeout: int,
) -> Iterator[str]:
    """Open an SSE connection and yield content chunks.

    Args:
        url: Full URL to POST /v1/chat/completions.
        data: JSON-encoded request body.
        headers: HTTP headers including auth.
        timeout: Socket timeout in seconds.

    Yields:
        Content strings from each SSE delta event.
    """
    http_req = Request(url, data=data, headers=headers, method="POST")
    try:
        resp = urlopen(http_req, timeout=timeout)
    except HTTPError as e:
        body = e.read().decode(errors="replace")
        raise http_error_from_response(e.url, e.code, e.reason, e.headers, body) from e
    except Exception as e:
        raise AgentConnectionError(f"Streaming request failed: {e}") from e

    try:
        yield from _parse_sse_stream(resp)
    finally:
        resp.close()


def _parse_sse_stream(resp: object) -> Iterator[str]:
    """Parse SSE lines from an HTTP response, yielding content deltas.

    Uses an incremental UTF-8 decoder to handle multi-byte characters
    split across network chunk boundaries.
    """
    decoder = codecs.getincrementaldecoder("utf-8")(errors="replace")
    buffer = ""
    for raw_chunk in iter(lambda: resp.read(4096), b""):  # type: ignore[attr-defined]
        buffer += decoder.decode(raw_chunk)
        while "\n" in buffer:
            line, buffer = buffer.split("\n", 1)
            line = line.strip()
            if not line.startswith("data: "):
                continue
            payload = line[6:]
            if payload == "[DONE]":
                return
            content = _extract_delta_content(payload)
            if content:
                yield content
    # Flush any remaining bytes in the decoder
    remaining = decoder.decode(b"", final=True)
    if remaining:
        buffer += remaining


def _iter_sse_payloads(resp: object) -> Iterator[str]:
    """Yield the payload of each ``data:`` line of an SSE response.

    Bytes are decoded incrementally, so a multi-byte character split across
    two reads comes out whole. Stops at ``[DONE]`` or at the end of the body.
    """
    decoder = codecs.getincrementaldecoder("utf-8")(errors="replace")
    buffer = ""
    # ``read1`` returns what has arrived; ``read(n)`` would wait for n bytes or
    # the end of the body, and hand over a short event only when the stream closes.
    read = getattr(resp, "read1", None) or resp.read  # type: ignore[attr-defined]
    for raw_chunk in iter(lambda: read(4096), b""):
        buffer += decoder.decode(raw_chunk)
        while "\n" in buffer:
            line, buffer = buffer.split("\n", 1)
            line = line.strip()
            if not line.startswith("data:"):
                continue
            payload = line[5:].lstrip()
            if payload == "[DONE]":
                return
            yield payload


def transition_result(payload: str) -> Optional[str]:
    """Read one state-transition event of an orchestrator stream.

    Returns the run's output when the event is the terminal ``Done``, ``None``
    for a progress event, and raises ``ServerError`` on the terminal ``Error``.
    """
    try:
        event = json.loads(payload)
    except json.JSONDecodeError:
        logger.warning("Malformed SSE event skipped: %s", payload[:100])
        return None
    if not isinstance(event, dict):
        return None
    state = event.get("state_name")
    if state == "Done":
        return str(event.get("raw_output") or "")
    if state == "Error":
        message = event.get("raw_output") or event.get("condition") or "The orchestrator run failed"
        raise ServerError(str(message), data=event)
    return None


def final_output_from_transitions(payloads: Iterable[str]) -> str:
    """The output carried by the ``Done`` event of an orchestrator stream.

    A stream that ends without ``Done`` or ``Error`` was cut: that is an error,
    not an empty result.
    """
    for payload in payloads:
        output = transition_result(payload)
        if output is not None:
            return output
    raise ServerError("The orchestrator stream ended before its result arrived")


def post_sse_final_output(
    url: str,
    data: bytes,
    headers: dict[str, str],
    timeout: int,
) -> str:
    """POST to an orchestrator SSE route and return its final output."""
    http_req = Request(url, data=data, headers=headers, method="POST")
    try:
        resp = urlopen(http_req, timeout=timeout)
    except HTTPError as e:
        body = e.read().decode(errors="replace")
        raise http_error_from_response(e.url, e.code, e.reason, e.headers, body) from e
    except Exception as e:
        raise AgentConnectionError(f"Streaming request failed: {e}") from e

    try:
        return final_output_from_transitions(_iter_sse_payloads(resp))
    finally:
        resp.close()


def raise_for_stream_error(parsed: object) -> None:
    """Raise ``ServerError`` if an SSE payload is an in-band error.

    OpenAI-compatible servers report a failure that happens after the stream
    started as ``data: {"error": {"message": ..., "type": ...}}``. Treating it
    as an ordinary chunk would end the stream as an empty success.
    """
    if not isinstance(parsed, dict) or not parsed.get("error"):
        return
    error = parsed["error"]
    message = error.get("message") if isinstance(error, dict) else None
    if not isinstance(message, str) or not message:
        message = "An error occurred during streaming"
    raise ServerError(message, data=error)


def _extract_delta_content(payload: str) -> Optional[str]:
    """Extract content string from a single SSE JSON payload."""
    try:
        parsed = json.loads(payload)
        raise_for_stream_error(parsed)
        choices = parsed.get("choices", [])
        if choices:
            content: str | None = choices[0].get("delta", {}).get("content")
            return content
    except json.JSONDecodeError:
        logger.warning("Malformed SSE chunk skipped: %s", payload[:100])
    return None
