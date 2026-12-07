import asyncio

import pytest

from wauldo import (
    AgentsClient,
    HistoryClient,
    HttpClient,
    MemoryClient,
    ServerError,
    UnsupportedOperationError,
    WorkflowsClient,
)
from wauldo.async_client import AsyncHttpClient


CLIENT_KEY = "wld_live_0123456789abcdef_" + "a" * 72


def test_bound_client_keys_never_send_tenant_override():
    clients = [
        AgentsClient("https://api.example", api_key=CLIENT_KEY, tenant="legacy-tenant"),
        HistoryClient("https://api.example", api_key=CLIENT_KEY, tenant="legacy-tenant"),
        MemoryClient("https://api.example", api_key=CLIENT_KEY, tenant="legacy-tenant"),
        WorkflowsClient("https://api.example", api_key=CLIENT_KEY, tenant="legacy-tenant"),
        HttpClient("https://api.example", api_key=CLIENT_KEY,
                   headers={"X-RapidAPI-User": "legacy-tenant"}),
    ]
    for client in clients:
        assert not any(name.lower() == "x-rapidapi-user" for name in client._headers())


def test_legacy_credentials_keep_tenant_override():
    client = AgentsClient("https://api.example", api_key="tig_live_legacy", tenant="tenant-a")
    assert client._headers()["x-rapidapi-user"] == "tenant-a"


def test_embeddings_fail_fast_for_managed_client_keys():
    client = HttpClient("https://api.example", api_key=CLIENT_KEY)
    with pytest.raises(UnsupportedOperationError, match="not available") as refused:
        client.embeddings("text", "model")
    # Same class of error as the TypeScript and Rust SDKs: a ServerError with code 403.
    assert isinstance(refused.value, ServerError)
    assert refused.value.code == 403

    async def call_async_embeddings():
        client = AsyncHttpClient("https://api.example", api_key=CLIENT_KEY)
        with pytest.raises(UnsupportedOperationError, match="not available"):
            await client.embeddings("text", "model")

    asyncio.run(call_async_embeddings())


USAGE = (
    '{"plan":"basic","period_start":"2026-12-01T00:00:00Z","period_end":"2027-01-01T00:00:00Z",'
    '"used":12,"limit":500,"remaining":488,"daily_used":3,"daily_limit":50,'
    '"daily_remaining":47,"daily_reset_at":"2026-12-05T00:00:00Z"}'
)


def test_get_usage_reads_the_account_report(monkeypatch):
    client = HttpClient("https://api.example", api_key=CLIENT_KEY)
    calls = []

    def fake_request(method, path, body=None, **_):
        calls.append((method, path))
        return USAGE

    monkeypatch.setattr(client, "_request", fake_request)
    usage = client.get_usage()
    assert calls == [("GET", "/v1/usage")]
    assert (usage.plan, usage.used, usage.remaining) == ("basic", 12, 488)
    assert (usage.daily_used, usage.daily_limit, usage.daily_remaining) == (3, 50, 47)

    async def call_async():
        aclient = AsyncHttpClient("https://api.example", api_key=CLIENT_KEY)

        async def fake_async_request(method, path, body=None, **_):
            calls.append((method, path))
            return USAGE

        monkeypatch.setattr(aclient, "_request", fake_async_request)
        return await aclient.get_usage()

    assert asyncio.run(call_async()) == usage
    assert calls[-1] == ("GET", "/v1/usage")


def test_get_usage_unmetered_plan_has_no_limits(monkeypatch):
    client = HttpClient("https://api.example", api_key=CLIENT_KEY)
    monkeypatch.setattr(
        client,
        "_request",
        lambda *a, **k: '{"plan":"mega","period_start":"a","period_end":"b","used":7,'
        '"limit":null,"remaining":null,"daily_used":0,"daily_limit":null,'
        '"daily_remaining":null,"daily_reset_at":"c"}',
    )
    usage = client.get_usage()
    assert usage.limit is None and usage.remaining is None and usage.daily_limit is None


ORG_USAGE = (
    '{"org_id":"acme","org_name":"Acme","tier":"pro",'
    '"period_start":"2026-12-01T00:00:00Z","period_end":"2027-01-01T00:00:00Z",'
    '"total_used":15,"accounts":[{"account_id":"acct-a","used":12},'
    '{"account_id":"acct-b","used":3}]}'
)


def test_get_org_usage_reads_the_member_org_without_org_id(monkeypatch):
    client = HttpClient("https://api.example", api_key=CLIENT_KEY)
    calls = []

    def fake_request(method, path, body=None, **_):
        calls.append((method, path))
        return ORG_USAGE

    monkeypatch.setattr(client, "_request", fake_request)
    usage = client.get_org_usage()
    assert calls == [("GET", "/v1/org/usage")]
    assert (usage.org_id, usage.total_used) == ("acme", 15)
    assert [(a.account_id, a.used) for a in usage.accounts] == [("acct-a", 12), ("acct-b", 3)]

    async def call_async():
        aclient = AsyncHttpClient("https://api.example", api_key=CLIENT_KEY)

        async def fake_async_request(method, path, body=None, **_):
            calls.append((method, path))
            return ORG_USAGE

        monkeypatch.setattr(aclient, "_request", fake_async_request)
        return await aclient.get_org_usage()

    assert asyncio.run(call_async()) == usage
    assert calls[-1] == ("GET", "/v1/org/usage")


def test_get_org_usage_encodes_the_admin_org_id(monkeypatch):
    client = HttpClient("https://api.example", api_key=CLIENT_KEY)
    calls = []
    monkeypatch.setattr(
        client, "_request", lambda method, path, *a, **k: calls.append(path) or ORG_USAGE
    )
    client.get_org_usage("acme corp&x=1")
    assert calls == ["/v1/org/usage?org_id=acme%20corp%26x%3D1"]

    async def call_async():
        aclient = AsyncHttpClient("https://api.example", api_key=CLIENT_KEY)

        async def fake_async_request(method, path, body=None, **_):
            calls.append(path)
            return ORG_USAGE

        monkeypatch.setattr(aclient, "_request", fake_async_request)
        return await aclient.get_org_usage("acme corp&x=1")

    asyncio.run(call_async())
    assert calls[-1] == "/v1/org/usage?org_id=acme%20corp%26x%3D1"
