"""Mock HTTP tests for HttpClient — validates real HTTP behavior via urllib patches."""

import json
from io import BytesIO
from unittest.mock import MagicMock, patch

import pytest

from wauldo.exceptions import ServerError, ValidationError, WauldoError
from wauldo.http_client import HttpClient
from wauldo.http_types import ChatRequest


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _mock_urlopen_response(body: dict, status: int = 200) -> MagicMock:
    """Create a mock urllib response context-manager with JSON body."""
    raw = json.dumps(body).encode()
    resp = MagicMock()
    resp.read.return_value = raw
    resp.status = status
    resp.__enter__ = lambda s: s
    resp.__exit__ = MagicMock(return_value=False)
    return resp


_CHAT_BODY = {
    "id": "chatcmpl-mock",
    "object": "chat.completion",
    "created": 1700000000,
    "model": "test-model",
    "choices": [
        {
            "index": 0,
            "message": {"role": "assistant", "content": "Hello from mock!"},
            "finish_reason": "stop",
        }
    ],
    "usage": {"prompt_tokens": 8, "completion_tokens": 4, "total_tokens": 12},
}


# ---------------------------------------------------------------------------
# 1. test_chat_returns_response
# ---------------------------------------------------------------------------


@patch("wauldo.http_pool.ConnectionPool.urlopen")
def test_chat_returns_response(mock_urlopen: MagicMock) -> None:
    mock_urlopen.return_value = _mock_urlopen_response(_CHAT_BODY)

    client = HttpClient(base_url="http://fake:3000", max_retries=1)
    req = ChatRequest.quick("test-model", "Hi")
    resp = client.chat(req)

    assert resp.id == "chatcmpl-mock"
    assert resp.choices[0].message.content == "Hello from mock!"
    assert resp.usage.total_tokens == 12
    mock_urlopen.assert_called_once()


# ---------------------------------------------------------------------------
# 2. test_chat_simple_shortcut
# ---------------------------------------------------------------------------


@patch("wauldo.http_pool.ConnectionPool.urlopen")
def test_chat_simple_shortcut(mock_urlopen: MagicMock) -> None:
    mock_urlopen.return_value = _mock_urlopen_response(_CHAT_BODY)

    client = HttpClient(base_url="http://fake:3000", max_retries=1)
    content = client.chat_simple("test-model", "Hi")

    assert content == "Hello from mock!"


# ---------------------------------------------------------------------------
# 3. test_chat_stream_yields_content
# ---------------------------------------------------------------------------


@patch("wauldo.http_streaming.urlopen")
def test_chat_stream_yields_content(mock_urlopen: MagicMock) -> None:
    sse_payload = (
        b'data: {"choices":[{"delta":{"content":"hello"}}]}\n'
        b"\n"
        b'data: {"choices":[{"delta":{"content":" world"}}]}\n'
        b"\n"
        b"data: [DONE]\n"
    )
    mock_resp = BytesIO(sse_payload)
    mock_urlopen.return_value = mock_resp

    client = HttpClient(base_url="http://fake:3000", max_retries=1)
    req = ChatRequest.quick("test-model", "Hi")
    chunks = list(client.chat_stream(req))

    assert chunks == ["hello", " world"]


# ---------------------------------------------------------------------------
# 4. test_chat_stream_skips_malformed_json
# ---------------------------------------------------------------------------


@patch("wauldo.http_streaming.urlopen")
def test_chat_stream_skips_malformed_json(mock_urlopen: MagicMock) -> None:
    sse_payload = (
        b'data: {"choices":[{"delta":{"content":"ok"}}]}\n'
        b"\n"
        b"data: {INVALID JSON}\n"
        b"\n"
        b'data: {"choices":[{"delta":{"content":"!"}}]}\n'
        b"\n"
        b"data: [DONE]\n"
    )
    mock_resp = BytesIO(sse_payload)
    mock_urlopen.return_value = mock_resp

    client = HttpClient(base_url="http://fake:3000", max_retries=1)
    req = ChatRequest.quick("test-model", "Hi")
    chunks = list(client.chat_stream(req))

    assert chunks == ["ok", "!"]


# ---------------------------------------------------------------------------
# 4b. test_chat_stream_raises_on_in_band_error
# ---------------------------------------------------------------------------


@patch("wauldo.http_streaming.urlopen")
def test_chat_stream_raises_on_in_band_error(mock_urlopen: MagicMock) -> None:
    """A failure after the stream started must raise, not end as empty success."""
    sse_payload = (
        b'data: {"choices":[{"delta":{"role":"assistant"}}]}\n'
        b"\n"
        b'data: {"error":{"message":"Internal processing error (trace: t1)",'
        b'"type":"server_error"}}\n'
        b"\n"
    )
    mock_urlopen.return_value = BytesIO(sse_payload)

    client = HttpClient(base_url="http://fake:3000", max_retries=1)
    req = ChatRequest.quick("test-model", "Hi")
    with pytest.raises(ServerError) as exc:
        list(client.chat_stream(req))

    assert exc.value.message == "Internal processing error (trace: t1)"
    assert exc.value.data == {
        "message": "Internal processing error (trace: t1)",
        "type": "server_error",
    }


# ---------------------------------------------------------------------------
# 5. test_embeddings
# ---------------------------------------------------------------------------


@patch("wauldo.http_pool.ConnectionPool.urlopen")
def test_embeddings(mock_urlopen: MagicMock) -> None:
    body = {
        "data": [{"embedding": [0.1, 0.2, 0.3], "index": 0}],
        "model": "bge-small-en",
        "usage": {"prompt_tokens": 5, "total_tokens": 5},
    }
    mock_urlopen.return_value = _mock_urlopen_response(body)

    client = HttpClient(base_url="http://fake:3000", max_retries=1)
    resp = client.embeddings("Hello world", model="bge-small-en")

    assert len(resp.data[0].embedding) == 3
    assert resp.model == "bge-small-en"


# ---------------------------------------------------------------------------
# 6. test_rag_upload
# ---------------------------------------------------------------------------


@patch("wauldo.http_pool.ConnectionPool.urlopen")
def test_rag_upload(mock_urlopen: MagicMock) -> None:
    body = {"document_id": "doc-abc", "chunks_count": 7}
    mock_urlopen.return_value = _mock_urlopen_response(body)

    client = HttpClient(base_url="http://fake:3000", max_retries=1)
    resp = client.rag_upload(content="Some document text", filename="doc.txt")

    assert resp.document_id == "doc-abc"
    assert resp.chunks_count == 7


@patch("wauldo.http_pool.ConnectionPool.urlopen")
def test_rag_upload_sends_pii_policy(mock_urlopen: MagicMock) -> None:
    mock_urlopen.return_value = _mock_urlopen_response({"document_id": "d", "chunks_count": 1})
    client = HttpClient(base_url="http://fake:3000", max_retries=1)

    client.rag_upload(content="Write to help@acme.example", pii_policy="keep")
    sent = json.loads(mock_urlopen.call_args[0][0].data)
    assert sent["pii_policy"] == "keep"

    client.rag_upload(content="No choice made")
    sent = json.loads(mock_urlopen.call_args[0][0].data)
    assert "pii_policy" not in sent

    with pytest.raises(ValidationError):
        client.rag_upload(content="x", pii_policy="tag")


# ---------------------------------------------------------------------------
# 7. test_rag_query
# ---------------------------------------------------------------------------


@patch("wauldo.http_pool.ConnectionPool.urlopen")
def test_rag_query(mock_urlopen: MagicMock) -> None:
    body = {
        "answer": "Rust is a systems language",
        "sources": [
            {"document_id": "doc-1", "content": "Rust...", "score": 0.95}
        ],
    }
    mock_urlopen.return_value = _mock_urlopen_response(body)

    client = HttpClient(base_url="http://fake:3000", max_retries=1)
    resp = client.rag_query("What is Rust?", top_k=3)

    assert resp.answer == "Rust is a systems language"
    assert len(resp.sources) == 1
    assert abs(resp.sources[0].score - 0.95) < 0.001
    sent = json.loads(mock_urlopen.call_args[0][0].data)
    assert "document_ids" not in sent


@patch("wauldo.http_pool.ConnectionPool.urlopen")
def test_rag_query_sends_document_ids_and_reads_the_echo(mock_urlopen: MagicMock) -> None:
    audit = {
        "confidence": 0.9, "retrieval_path": "hybrid", "sources_evaluated": 1,
        "sources_used": 1, "best_score": 0.9, "grounded": True,
        "confidence_label": "high", "model": "m", "latency_ms": 5,
        "document_ids": ["t::a"],
    }
    mock_urlopen.return_value = _mock_urlopen_response(
        {"answer": "a", "sources": [], "audit": audit}
    )
    client = HttpClient(base_url="http://fake:3000", max_retries=1)
    resp = client.rag_query("q", document_ids=["t::a"])
    sent = json.loads(mock_urlopen.call_args[0][0].data)
    assert sent["document_ids"] == ["t::a"]
    assert resp.audit is not None and resp.audit.document_ids == ["t::a"]
    # A server that predates the reading fields says nothing about it.
    assert resp.audit.degraded is None and resp.audit.reading_method is None


@patch("wauldo.http_pool.ConnectionPool.urlopen")
def test_rag_query_reads_a_degraded_reading_even_with_an_unknown_reason(
    mock_urlopen: MagicMock,
) -> None:
    audit = {
        "confidence": 0.4, "retrieval_path": "hybrid", "sources_evaluated": 1,
        "sources_used": 1, "best_score": 0.4, "grounded": True,
        "confidence_label": "low", "model": "m", "latency_ms": 5,
        "reading_method": "passage_score", "degraded": True,
        "degradation_reason": "a_reason_from_a_newer_server",
        "sources_conflicts": [{"statement": "s", "evidence": "e", "conflicting_evidence": "c"}],
    }
    mock_urlopen.return_value = _mock_urlopen_response(
        {"answer": "a", "sources": [], "audit": audit}
    )
    resp = HttpClient(base_url="http://fake:3000", max_retries=1).rag_query("q")
    assert resp.audit is not None
    assert resp.audit.reading_method == "passage_score"
    assert resp.audit.degraded is True
    assert resp.audit.degradation_reason == "a_reason_from_a_newer_server"
    assert resp.audit.sources_conflicts is not None
    assert resp.audit.sources_conflicts[0].conflicting_evidence == "c"


@pytest.mark.parametrize("ids", [[], "t::a", [object()], [f"t::{i}" for i in range(101)]])
def test_rag_query_bad_document_ids_are_refused_before_sending(ids: object) -> None:
    client = HttpClient(base_url="http://127.0.0.1:9", max_retries=1)
    with pytest.raises(ValidationError):
        client.rag_query("q", document_ids=ids)  # type: ignore[arg-type]


def test_mock_rag_query_checks_document_ids_as_the_client_does() -> None:
    from wauldo.mock_client import MockHttpClient

    with pytest.raises(ValidationError):
        MockHttpClient().rag_query("q", document_ids=[])
    assert MockHttpClient().rag_query("q", document_ids=["t::a"]).answer


def test_async_rag_query_bad_document_ids_are_refused_before_sending() -> None:
    import asyncio

    from wauldo.async_client import AsyncHttpClient

    client = AsyncHttpClient(base_url="http://127.0.0.1:9")
    with pytest.raises(ValidationError):
        asyncio.run(client.rag_query("q", document_ids=[]))


@patch("wauldo.http_pool.ConnectionPool.urlopen")
def test_rag_query_sends_messages_and_reads_the_rewrite(mock_urlopen: MagicMock) -> None:
    audit = {
        "confidence": 0.9, "retrieval_path": "hybrid", "sources_evaluated": 1,
        "sources_used": 1, "best_score": 0.9, "grounded": True,
        "confidence_label": "high", "model": "m", "latency_ms": 5,
        "standalone_query": "How much is the Pro plan?",
    }
    mock_urlopen.return_value = _mock_urlopen_response(
        {"answer": "a", "sources": [], "audit": audit}
    )
    client = HttpClient(base_url="http://fake:3000", max_retries=1)
    history = [
        {"role": "user", "content": "How much is Starter?"},
        {"role": "assistant", "content": "9 euros."},
    ]
    resp = client.rag_query("And Pro?", messages=history)
    sent = json.loads(mock_urlopen.call_args[0][0].data)
    assert sent["messages"] == history
    assert resp.audit is not None and resp.audit.standalone_query == "How much is the Pro plan?"


@patch("wauldo.http_pool.ConnectionPool.urlopen")
def test_rag_query_sends_filters_and_reads_the_match_count(mock_urlopen: MagicMock) -> None:
    import datetime as dt

    audit = {
        "confidence": 0.9, "retrieval_path": "hybrid", "sources_evaluated": 1,
        "sources_used": 1, "best_score": 0.9, "grounded": True,
        "confidence_label": "high", "model": "m", "latency_ms": 5,
        "documents_matched": 2,
    }
    mock_urlopen.return_value = _mock_urlopen_response(
        {"answer": "a", "sources": [], "audit": audit}
    )
    client = HttpClient(base_url="http://fake:3000", max_retries=1)
    resp = client.rag_query(
        "q",
        filters={"tags": ["RH"], "indexed_from": dt.date(2026, 12, 1),
                 "indexed_before": dt.datetime(2026, 12, 20, 10, 0)},
    )
    sent = json.loads(mock_urlopen.call_args[0][0].data)
    assert sent["filters"] == {
        "tags": ["RH"],
        "indexed_from": "2026-12-01",
        "indexed_before": "2026-12-20T10:00:00+00:00",
    }
    assert resp.audit is not None and resp.audit.documents_matched == 2


@pytest.mark.parametrize(
    "filters",
    [["rh"], {}, {"tag": ["rh"]}, {"tags": []}, {"tags": ["a,b"]}, {"indexed_from": 3}],
)
def test_rag_query_bad_filters_are_refused_before_sending(filters: object) -> None:
    from wauldo.mock_client import MockHttpClient

    with pytest.raises(ValidationError):
        HttpClient(base_url="http://127.0.0.1:9", max_retries=1).rag_query(
            "q", filters=filters  # type: ignore[arg-type]
        )
    with pytest.raises(ValidationError):
        MockHttpClient().rag_query("q", filters=filters)  # type: ignore[arg-type]


def test_check_tags_counts_a_tag_after_nfc() -> None:
    from wauldo.rag_filters import check_tags

    # 40 accented letters, decomposed: 80 code points, 40 once composed.
    decomposed = "e\u0301" * 40
    assert check_tags([decomposed]) == [decomposed]
    with pytest.raises(ValidationError):
        check_tags(["é" * 65])


@patch("wauldo.http_pool.ConnectionPool.urlopen")
def test_rag_upload_sends_tags_in_metadata(mock_urlopen: MagicMock) -> None:
    mock_urlopen.return_value = _mock_urlopen_response({"document_id": "d", "chunks_count": 1})
    client = HttpClient(base_url="http://fake:3000", max_retries=1)
    client.rag_upload("text", tags=["rh"])
    assert json.loads(mock_urlopen.call_args[0][0].data)["metadata"] == {"tags": ["rh"]}
    client.rag_upload("text", tags=[])
    assert "metadata" not in json.loads(mock_urlopen.call_args[0][0].data)


@patch("wauldo.http_pool.ConnectionPool.urlopen")
def test_rag_query_leaves_an_empty_conversation_out(mock_urlopen: MagicMock) -> None:
    mock_urlopen.return_value = _mock_urlopen_response({"answer": "a", "sources": []})
    HttpClient(base_url="http://fake:3000", max_retries=1).rag_query("q", messages=[])
    assert "messages" not in json.loads(mock_urlopen.call_args[0][0].data)


@pytest.mark.parametrize(
    "messages",
    [
        "hi",
        {"role": "user", "content": "hi"},
        [{"role": "system", "content": "hi"}],
        [{"role": "user"}],
        [{"role": "user", "content": "x" * 4_001}],
        [{"role": "user", "content": "hi"}] * 21,
    ],
)
def test_rag_query_bad_messages_are_refused_before_sending(messages: object) -> None:
    client = HttpClient(base_url="http://127.0.0.1:9", max_retries=1)
    with pytest.raises(ValidationError):
        client.rag_query("q", messages=messages)  # type: ignore[arg-type]


def test_mock_and_async_rag_query_check_messages_as_the_client_does() -> None:
    import asyncio

    from wauldo.async_client import AsyncHttpClient
    from wauldo.mock_client import MockHttpClient

    bad = [{"role": "bot", "content": "hi"}]
    with pytest.raises(ValidationError):
        MockHttpClient().rag_query("q", messages=bad)
    with pytest.raises(ValidationError):
        asyncio.run(AsyncHttpClient(base_url="http://127.0.0.1:9").rag_query("q", messages=bad))


# ---------------------------------------------------------------------------
# 8. test_http_error_raises
# ---------------------------------------------------------------------------


@patch("wauldo.http_pool.ConnectionPool.urlopen")
def test_http_error_raises(mock_urlopen: MagicMock) -> None:
    from urllib.error import HTTPError

    err_resp = BytesIO(b"Internal Server Error")
    exc = HTTPError(
        url="http://fake:3000/v1/models",
        code=500,
        msg="Internal Server Error",
        hdrs=None,  # type: ignore[arg-type]
        fp=err_resp,
    )
    mock_urlopen.side_effect = exc

    client = HttpClient(base_url="http://fake:3000", max_retries=1)

    with pytest.raises(WauldoError, match="HTTP 500"):
        client.list_models()


# ---------------------------------------------------------------------------
# 9. test_models_list
# ---------------------------------------------------------------------------


@patch("wauldo.http_pool.ConnectionPool.urlopen")
def test_models_list(mock_urlopen: MagicMock) -> None:
    body = {
        "object": "list",
        "data": [
            {
                "id": "qwen2.5:7b",
                "object": "model",
                "created": 1709000000,
                "owned_by": "ollama",
            },
            {
                "id": "llama3:8b",
                "object": "model",
                "created": 1709000001,
                "owned_by": "ollama",
            },
        ],
    }
    mock_urlopen.return_value = _mock_urlopen_response(body)

    client = HttpClient(base_url="http://fake:3000", max_retries=1)
    models = client.list_models()

    assert len(models.data) == 2
    assert models.data[0].id == "qwen2.5:7b"
    assert models.data[1].id == "llama3:8b"


def test_raise_for_stream_error_ignores_falsy_error_field() -> None:
    from wauldo.http_streaming import raise_for_stream_error

    for parsed in ({"error": None}, {"error": False}, {"error": {}}, {"error": ""}, {"error": 0}):
        raise_for_stream_error(parsed)  # must not raise


# ---------------------------------------------------------------------------
# Retry-After: a quota window is raised at once, a short pause is waited for
# ---------------------------------------------------------------------------


def _rate_limited(retry_after: str):
    from email.message import Message
    from urllib.error import HTTPError

    headers = Message()
    headers["Retry-After"] = retry_after
    return HTTPError(
        url="http://fake:3000/v1/models",
        code=429,
        msg="Too Many Requests",
        hdrs=headers,
        fp=BytesIO(b'{"error":{"message":"daily quota"}}'),
    )


@patch("wauldo.http_transport.time.sleep")
@patch("wauldo.http_pool.ConnectionPool.urlopen")
def test_retry_after_beyond_30s_raises_the_429_at_once(
    mock_urlopen: MagicMock, mock_sleep: MagicMock
) -> None:
    from wauldo.exceptions import RateLimitError

    mock_urlopen.side_effect = _rate_limited("3600")
    client = HttpClient(base_url="http://fake:3000", max_retries=3)

    with pytest.raises(RateLimitError) as info:
        client.list_models()

    assert info.value.retry_after == 3600
    assert mock_urlopen.call_count == 1
    mock_sleep.assert_not_called()


@patch("wauldo.http_transport.time.sleep")
@patch("wauldo.http_pool.ConnectionPool.urlopen")
def test_short_retry_after_is_waited_for_then_retried(
    mock_urlopen: MagicMock, mock_sleep: MagicMock
) -> None:
    mock_urlopen.side_effect = [
        _rate_limited("2"),
        _mock_urlopen_response({"object": "list", "data": []}),
    ]
    client = HttpClient(base_url="http://fake:3000", max_retries=3)

    client.list_models()

    assert mock_urlopen.call_count == 2
    mock_sleep.assert_called_once_with(2.0)
