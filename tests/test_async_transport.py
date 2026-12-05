"""Tests for AsyncStdioTransport's request lock."""

import asyncio
import json
from typing import Any, Dict, List

from wauldo.transport import AsyncStdioTransport


class _FakeStdin:
    def __init__(self) -> None:
        self.written = b""

    def write(self, data: bytes) -> None:
        self.written += data

    async def drain(self) -> None:
        return None


class _FakeStdout:
    def __init__(self, lines: List[bytes]) -> None:
        self._lines = lines

    async def readline(self) -> bytes:
        return self._lines.pop(0)


class _FakeProcess:
    def __init__(self, lines: List[bytes]) -> None:
        self.stdin = _FakeStdin()
        self.stdout = _FakeStdout(lines)


def _response(request_id: int) -> bytes:
    body = {"jsonrpc": "2.0", "id": request_id, "result": {"ok": request_id}}
    return (json.dumps(body) + "\n").encode()


def test_async_transport_builds_without_current_event_loop() -> None:
    # Python 3.9: asyncio.Lock() created in __init__ looked up the current
    # loop and raised once asyncio.run() had returned and unset it.
    asyncio.run(asyncio.sleep(0))
    asyncio.set_event_loop(None)
    transport = AsyncStdioTransport(server_path="unused")
    assert transport._process is None


def test_async_transport_requests_in_two_event_loops() -> None:
    transport = AsyncStdioTransport(server_path="unused")

    async def call(request_id: int) -> Dict[str, Any]:
        transport._process = _FakeProcess([_response(request_id)])
        return await transport.request("tools/list")

    assert asyncio.run(call(1)) == {"ok": 1}
    assert asyncio.run(call(2)) == {"ok": 2}
