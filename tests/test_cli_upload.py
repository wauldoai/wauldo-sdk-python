"""`wauldo upload`: binary documents go as files, and the tags reach the
upload call."""

from unittest import mock

import pytest

from wauldo import cli
from wauldo.mock_client import MockHttpClient


def test_tags_of_splits_and_drops_blanks():
    assert cli._tags_of("hr, contracts ,,") == ["hr", "contracts"]
    assert cli._tags_of(" , ") is None
    assert cli._tags_of(None) is None


@pytest.mark.parametrize(
    "name, method",
    [
        ("notes.txt", "rag_upload"),
        ("report.pdf", "upload_file"),
        ("prices.xlsx", "upload_file"),
        ("deck.PPTX", "upload_file"),
    ],
)
def test_upload_sends_the_tags(tmp_path, name, method):
    path = tmp_path / name
    path.write_text("Remote work: three days a week.", encoding="utf-8")
    client = MockHttpClient()
    with mock.patch.object(cli, "_get_client", return_value=client), mock.patch.object(
        client, method, wraps=getattr(client, method)
    ) as call:
        cli.main(["--raw", "upload", str(path), "--tags", "hr,contracts"])
    assert call.call_args.kwargs["tags"] == ["hr", "contracts"]
