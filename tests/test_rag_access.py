"""Access groups: sent at upload (JSON and form), with a question, and on a
change of a document's groups; refused before sending when malformed."""

import json
from unittest import mock
from unittest.mock import MagicMock, patch

import pytest

from wauldo import HttpClient, cli
from wauldo.async_client import AsyncHttpClient
from wauldo.exceptions import ValidationError
from wauldo.mock_client import MockHttpClient


def _response(payload: dict) -> MagicMock:
    resp = MagicMock()
    resp.read.return_value = json.dumps(payload).encode()
    resp.status = 200
    resp.__enter__ = lambda s: s
    resp.__exit__ = MagicMock(return_value=False)
    return resp


def _sent(mock_urlopen: MagicMock) -> dict:
    return json.loads(mock_urlopen.call_args[0][0].data)


@patch("wauldo.http_pool.ConnectionPool.urlopen")
def test_rag_upload_sends_access_groups_beside_the_tags(mock_urlopen: MagicMock) -> None:
    mock_urlopen.return_value = _response({"document_id": "d", "chunks_count": 1})
    client = HttpClient(base_url="http://fake:3000", max_retries=1)
    client.rag_upload("text", tags=["rh"], access_groups=["RH", "finance"])
    assert _sent(mock_urlopen)["metadata"] == {"tags": ["rh"], "access_groups": ["RH", "finance"]}
    client.rag_upload("text", access_groups=[])
    assert "metadata" not in _sent(mock_urlopen)


@patch("wauldo.http_pool.ConnectionPool.urlopen")
def test_rag_upload_sends_the_source_of_the_text(mock_urlopen: MagicMock) -> None:
    mock_urlopen.return_value = _response({"document_id": "d", "chunks_count": 1})
    client = HttpClient(base_url="http://fake:3000", max_retries=1)
    client.rag_upload("text", source_url="https://example.com/refunds")
    assert _sent(mock_urlopen)["metadata"] == {"source_url": "https://example.com/refunds"}
    client.rag_upload("text", source_url="  ")
    assert "metadata" not in _sent(mock_urlopen)
    MockHttpClient().rag_upload("text", source_url="https://example.com/refunds")


@patch("wauldo.http_pool.ConnectionPool.urlopen")
def test_rag_query_sends_the_groups_of_the_person_asking(mock_urlopen: MagicMock) -> None:
    mock_urlopen.return_value = _response({"answer": "a", "sources": []})
    client = HttpClient(base_url="http://fake:3000", max_retries=1)
    client.rag_query("q", access=["rh"])
    assert _sent(mock_urlopen)["access"] == {"groups": ["rh"]}
    # A person in no group is sent as such, not left out (that would read
    # every document).
    client.rag_query("q", access=[])
    assert _sent(mock_urlopen)["access"] == {"groups": []}
    client.rag_query("q")
    assert "access" not in _sent(mock_urlopen)


@patch("wauldo.http_pool.ConnectionPool.urlopen")
def test_set_document_access_puts_the_groups(mock_urlopen: MagicMock) -> None:
    mock_urlopen.return_value = _response(
        {"document_id": "acme::d1", "access_groups": ["rh"], "trace_id": "t"}
    )
    resp = HttpClient(base_url="http://fake:3000", max_retries=1).set_document_access(
        "acme::d1", ["RH"]
    )
    request = mock_urlopen.call_args[0][0]
    assert request.get_method() == "PUT"
    assert request.full_url.endswith("/v1/documents/acme%3A%3Ad1/access")
    assert _sent(mock_urlopen) == {"groups": ["RH"]}
    assert resp.access_groups == ["rh"]


@pytest.mark.parametrize(
    "groups", ["rh", ["a,b"], [" "], ["x" * 129], [f"g{i}" for i in range(21)]]
)
def test_bad_document_groups_are_refused_before_sending(groups: object) -> None:
    client = HttpClient(base_url="http://127.0.0.1:9", max_retries=1)
    for call in (
        lambda c: c.rag_upload("text", access_groups=groups),
        lambda c: c.set_document_access("acme::d1", groups),
    ):
        with pytest.raises(ValidationError):
            call(client)
        with pytest.raises(ValidationError):
            call(MockHttpClient())


def test_reader_groups_allow_100_and_refuse_101() -> None:
    hundred = [f"g{i}" for i in range(100)]
    MockHttpClient().rag_query("q", access=hundred)
    with pytest.raises(ValidationError):
        MockHttpClient().rag_query("q", access=hundred + ["g100"])
    with pytest.raises(ValidationError):
        HttpClient(base_url="http://127.0.0.1:9", max_retries=1).rag_query("q", access="rh")


def test_async_client_has_the_same_parameters() -> None:
    import inspect

    for name in ("rag_upload", "upload_file", "rag_query", "set_document_access"):
        sync = inspect.signature(getattr(HttpClient, name)).parameters
        asyn = inspect.signature(getattr(AsyncHttpClient, name)).parameters
        assert list(sync) == list(asyn), name
        mocked = inspect.signature(getattr(MockHttpClient, name)).parameters
        assert list(sync) == list(mocked), name


def test_mock_set_document_access_folds_like_the_server() -> None:
    resp = MockHttpClient().set_document_access("d", [" RH ", "rh", "Finance"])
    assert resp.access_groups == ["finance", "rh"]


def test_cli_passes_the_groups(tmp_path) -> None:
    path = tmp_path / "notes.txt"
    path.write_text("Payroll on the 28th.", encoding="utf-8")
    client = MockHttpClient()
    with mock.patch.object(cli, "_get_client", return_value=client), mock.patch.object(
        client, "rag_upload", wraps=client.rag_upload
    ) as upload, mock.patch.object(client, "rag_query", wraps=client.rag_query) as query:
        cli.main(["--raw", "upload", str(path), "--access-groups", "rh, finance"])
        cli.main(["--raw", "query", "When is payroll?", "--groups", "rh"])
    assert upload.call_args.kwargs["access_groups"] == ["rh", "finance"]
    assert query.call_args.kwargs["access"] == ["rh"]


def test_cli_refuses_upload_groups_that_name_no_group(tmp_path) -> None:
    path = tmp_path / "notes.txt"
    path.write_text("Payroll on the 28th.", encoding="utf-8")
    client = MockHttpClient()
    with mock.patch.object(cli, "_get_client", return_value=client), mock.patch.object(
        client, "rag_upload", wraps=client.rag_upload
    ) as upload, pytest.raises(SystemExit) as exit_info:
        cli.main(["--raw", "upload", str(path), "--access-groups", " , "])
    assert exit_info.value.code == 2
    upload.assert_not_called()


def test_cli_empty_reader_groups_read_only_open_documents() -> None:
    client = MockHttpClient()
    with mock.patch.object(cli, "_get_client", return_value=client), mock.patch.object(
        client, "rag_query", wraps=client.rag_query
    ) as query:
        cli.main(["--raw", "query", "When is payroll?", "--groups", ""])
        cli.main(["--raw", "query", "When is payroll?"])
    assert query.call_args_list[0].kwargs["access"] == []
    assert query.call_args_list[1].kwargs["access"] is None


def test_form_sends_the_fields_before_the_file() -> None:
    from wauldo import multipart

    body, _ = multipart.encode_multipart("a.pdf", b"%PDF", {"access_groups": "rh"})
    assert body.index(b'name="access_groups"') < body.index(b'name="file"')
