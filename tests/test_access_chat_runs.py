"""Access groups of the person asking on a chat completion and on an agent
run: sent as ``{"groups": [...]}``, left out when not given, refused before
sending when malformed."""

import json
from typing import Any, Dict, List, Optional, Tuple
from unittest.mock import MagicMock, patch

import pytest

from wauldo import HttpClient
from wauldo.agents import AgentsClient
from wauldo.exceptions import ValidationError
from wauldo.http_types import ChatMessage, ChatRequest

CHAT_REPLY = {
    "id": "c",
    "object": "chat.completion",
    "created": 0,
    "model": "m",
    "choices": [{"index": 0, "message": {"role": "assistant", "content": "ok"}}],
    "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
}


def _response(payload: dict) -> MagicMock:
    resp = MagicMock()
    resp.read.return_value = json.dumps(payload).encode()
    resp.status = 200
    resp.__enter__ = lambda s: s
    resp.__exit__ = MagicMock(return_value=False)
    return resp


@patch("wauldo.http_pool.ConnectionPool.urlopen")
def test_chat_sends_the_groups_of_the_person_asking(mock_urlopen: MagicMock) -> None:
    mock_urlopen.return_value = _response(CHAT_REPLY)
    client = HttpClient(base_url="http://fake:3000", max_retries=1)
    messages = [ChatMessage.user("Combien de jours de télétravail ?")]
    client.chat(ChatRequest(model="m", messages=messages, access=["RH"]))
    assert json.loads(mock_urlopen.call_args[0][0].data)["access"] == {"groups": ["RH"]}
    client.chat(ChatRequest(model="m", messages=messages, access=[]))
    assert json.loads(mock_urlopen.call_args[0][0].data)["access"] == {"groups": []}
    client.chat(ChatRequest(model="m", messages=messages))
    assert "access" not in json.loads(mock_urlopen.call_args[0][0].data)


@pytest.mark.parametrize("groups", ["rh", [""], ["a,b"], [1]])
def test_chat_refuses_malformed_groups_before_sending(groups: Any) -> None:
    with pytest.raises(ValidationError):
        ChatRequest(model="m", messages=[ChatMessage.user("q")], access=groups)


Call = Tuple[str, str, Optional[Dict[str, Any]]]


class _Stub(AgentsClient):
    """AgentsClient whose HTTP layer records the calls and answers ``reply``."""

    def __init__(self, reply: Any) -> None:
        super().__init__(base_url="http://stub")
        self.reply = reply
        self.calls: List[Call] = []

    def _request(self, method, path, body=None, extra_headers=None):  # type: ignore[override]
        self.calls.append((method, path, body))
        return self.reply


QUEUED = {"task_id": "t1", "agent_id": "a1", "status": "queued", "created_at": 0}


def test_run_sends_the_groups_of_the_person_asking() -> None:
    client = _Stub(QUEUED)
    client.run("a1", "hi", access=["RH", "Sales"])
    client.run("a1", "hi")
    assert client.calls[0][2]["access"] == {"groups": ["RH", "Sales"]}
    assert "access" not in client.calls[1][2]


def test_run_refuses_malformed_groups_before_sending() -> None:
    client = _Stub(QUEUED)
    with pytest.raises(ValidationError):
        client.run("a1", "hi", access="rh")  # type: ignore[arg-type]
    assert client.calls == []


@patch("wauldo.http_pool.ConnectionPool.urlopen")
def test_chat_checks_groups_set_past_the_validator(mock_urlopen: MagicMock) -> None:
    # ``chat_simple(**kwargs)`` and attribute assignment skip pydantic's
    # validator: the list is checked again before sending, never sent raw.
    mock_urlopen.return_value = _response(CHAT_REPLY)
    client = HttpClient(base_url="http://fake:3000", max_retries=1)
    with pytest.raises(ValidationError):
        client.chat_simple("m", "Bonjour", access="rh")
    request = ChatRequest.quick("m", "Bonjour")
    request.access = [""]
    with pytest.raises(ValidationError):
        client.chat(request)
    mock_urlopen.assert_not_called()

    client.chat_simple("m", "Bonjour", access=["RH"])
    body = json.loads(mock_urlopen.call_args[0][0].data)
    assert body["access"] == {"groups": ["RH"]}
