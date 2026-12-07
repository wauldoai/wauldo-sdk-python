"""`orchestrate_parallel` reads the SSE stream of /v1/orchestrator/parallel."""

from __future__ import annotations

import io
import json
from unittest.mock import patch

import pytest

from wauldo import HttpClient
from wauldo.exceptions import ServerError
from wauldo.http_streaming import (
    _iter_sse_payloads,
    final_output_from_transitions,
    transition_result,
)


def _event(state: str, condition: str = "", raw_output: str = "", success: bool = True) -> str:
    """The shape the server serialises for one state transition."""
    return json.dumps({
        "state_name": state, "to_state": None, "condition": condition,
        "raw_output": raw_output, "validation_notes": [], "timestamp": 1,
        "success": success, "retry_count": 0,
    }, ensure_ascii=False)


def _sse(*events: str) -> bytes:
    return "".join(f"data: {event}\n\n" for event in events).encode()


def test_orchestrate_parallel_done_event_carries_the_output() -> None:
    events = [_event("CacheCheck", "checking"), _event("Done", "complete", "the combined answer")]
    assert final_output_from_transitions(events) == "the combined answer"


def test_orchestrate_parallel_error_event_raises() -> None:
    with pytest.raises(ServerError, match="all providers failed"):
        final_output_from_transitions([_event("Error", "failed", "all providers failed", False)])


def test_orchestrate_parallel_stream_cut_before_done_raises() -> None:
    with pytest.raises(ServerError, match="ended before"):
        final_output_from_transitions([_event("CacheCheck", "checking")])


def test_orchestrate_parallel_progress_and_malformed_events_are_not_results() -> None:
    assert transition_result(_event("IntentRouting", "routing")) is None
    assert transition_result("not json") is None
    assert transition_result("[1, 2]") is None


def test_orchestrate_parallel_sse_reader_keeps_split_multibyte_chars() -> None:
    body = _sse(_event("Done", "ok", "café 😀")) + b": keep-alive\n\n"

    class OneByteAtATime(io.BytesIO):
        def read1(self, _size: int = -1) -> bytes:  # type: ignore[override]
            return super().read(1)

    payloads = list(_iter_sse_payloads(OneByteAtATime(body)))
    assert final_output_from_transitions(payloads) == "café 😀"


def test_orchestrate_parallel_client_posts_the_prompt_and_returns_final_output() -> None:
    client = HttpClient(base_url="http://localhost:3000", api_key="tig_live_test")
    resp = io.BytesIO(_sse(_event("ParallelDispatch", "running"), _event("Done", "ok", "answer")))
    with patch("wauldo.http_streaming.urlopen", return_value=resp) as urlopen:
        result = client.orchestrate_parallel("Review this")
    assert result.final_output == "answer"
    request = urlopen.call_args.args[0]
    assert request.full_url == "http://localhost:3000/v1/orchestrator/parallel"
    assert json.loads(request.data) == {"prompt": "Review this"}
