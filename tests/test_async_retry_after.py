"""AsyncHttpClient and a 429: a long ``Retry-After`` (a daily quota answers with hours) raises
``RateLimitError`` at once; a short one is waited for, then the request is sent again."""

from __future__ import annotations

import asyncio
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import List

import pytest

pytest.importorskip("aiohttp")

from wauldo.async_client import AsyncHttpClient  # noqa: E402
from wauldo.exceptions import RateLimitError  # noqa: E402

MODELS = b'{"object":"list","data":[]}'


class _Server(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, answers: List[str]) -> None:
        # Each request takes the next answer: a Retry-After value (429) or "ok" (200).
        self.answers = list(answers)
        self.requests = 0
        super().__init__(("127.0.0.1", 0), _Handler)


class _Handler(BaseHTTPRequestHandler):
    server: _Server

    def do_GET(self) -> None:  # noqa: N802 (http.server API)
        self.server.requests += 1
        answer = self.server.answers.pop(0)
        if answer == "ok":
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(MODELS)))
            self.end_headers()
            self.wfile.write(MODELS)
            return
        body = b'{"error":{"message":"daily quota","type":"quota_exceeded"}}'
        self.send_response(429)
        self.send_header("Retry-After", answer)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_args) -> None:
        pass


def _serve(answers: List[str]) -> _Server:
    server = _Server(answers)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def _list_models(server: _Server, sleeps: List[float], monkeypatch) -> None:
    real_sleep = asyncio.sleep

    async def no_wait(delay: float, *args, **kwargs):
        sleeps.append(delay)
        await real_sleep(0)

    monkeypatch.setattr("wauldo.async_transport.asyncio.sleep", no_wait)

    async def call() -> None:
        host, port = server.server_address[:2]
        client = AsyncHttpClient(base_url=f"http://{host}:{port}", max_retries=3)
        try:
            await client.list_models()
        finally:
            await client.close()

    try:
        asyncio.run(call())
    finally:
        server.shutdown()


def test_async_retry_after_beyond_30s_raises_the_429_at_once(monkeypatch) -> None:
    server = _serve(["3600"])
    sleeps: List[float] = []

    with pytest.raises(RateLimitError) as info:
        _list_models(server, sleeps, monkeypatch)

    assert info.value.retry_after == 3600
    assert server.requests == 1
    assert sleeps == []


def test_async_short_retry_after_is_waited_for_then_retried(monkeypatch) -> None:
    server = _serve(["2", "ok"])
    sleeps: List[float] = []

    _list_models(server, sleeps, monkeypatch)

    assert server.requests == 2
    assert sleeps == [2.0]
