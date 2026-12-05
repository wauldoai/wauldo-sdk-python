"""``AsyncHttpClient.get_insights`` / ``get_analytics`` / ``get_analytics_traffic``
return the decoded JSON of their route (they used to import models that never
existed and always raised ImportError)."""

from __future__ import annotations

import asyncio
import json
from typing import Any

import pytest

import wauldo.async_transport as async_transport
from wauldo.async_client import AsyncHttpClient

BODY = {"total_requests": 3, "tokens": {"real_total": 6000}}


class _Recorder:
    def __init__(self) -> None:
        self.urls: list[str] = []

    async def execute(
        self, method: str, url: str, data: bytes | None = None, **_kw: object
    ) -> bytes:
        assert method == "GET" and data is None
        self.urls.append(url)
        return json.dumps(BODY).encode()


def _client(monkeypatch: pytest.MonkeyPatch) -> tuple[AsyncHttpClient, _Recorder]:
    monkeypatch.setattr(async_transport, "_import_aiohttp", lambda: object())
    client = AsyncHttpClient(base_url="http://api.test")
    rec = _Recorder()
    client._transport.execute = rec.execute  # type: ignore[method-assign]
    return client, rec


def test_async_usage_methods_return_the_decoded_json(monkeypatch: pytest.MonkeyPatch) -> None:
    client, rec = _client(monkeypatch)

    async def run() -> list[dict[str, Any]]:
        return [
            await client.get_insights(),
            await client.get_analytics(minutes=15),
            await client.get_analytics_traffic(),
        ]

    results = asyncio.run(run())

    assert results == [BODY, BODY, BODY]
    assert rec.urls == [
        "http://api.test/v1/insights",
        "http://api.test/v1/analytics?minutes=15",
        "http://api.test/v1/analytics/traffic",
    ]
