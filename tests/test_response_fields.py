"""Fields the server sends that the typed responses must hand to the caller."""

import argparse
import json
from unittest.mock import patch

import pytest

from wauldo import (
    Agent,
    FactCheckResponse,
    HistoryClient,
    OrchestratorResponse,
    RagQueryResponse,
    RagUploadResponse,
    StateTransition,
    cli,
)

_AUDIT = {
    "confidence": 0.2, "retrieval_path": "bm25", "sources_evaluated": 3, "sources_used": 1,
    "best_score": 0.4, "grounded": False, "confidence_label": "low", "model": "m", "latency_ms": 10,
}
_CLAIM = {
    "text": "You can cancel at any time", "claim_type": "Fact", "supported": True,
    "confidence": 0.9, "confidence_label": "strong", "verdict": "verified", "action": "allow",
}
_FACT_CHECK = {
    "verdict": "verified", "action": "allow", "hallucination_rate": 0.0, "mode": "lexical",
    "total_claims": 1, "supported_claims": 1, "confidence": 0.9, "processing_time_ms": 12,
}


def test_fact_check_keeps_the_warnings() -> None:
    claim = {**_CLAIM, "conflicting_evidence": "It costs 39.", "caveat": "At period end."}
    response = FactCheckResponse.model_validate(
        {**_FACT_CHECK, "claims": [claim], "support_check_warning": "model not loaded"}
    )
    assert response.support_check_warning == "model not loaded"
    assert response.claims[0].conflicting_evidence == "It costs 39."
    assert response.claims[0].caveat == "At period end."


_ROUTING = {
    "strategy": "s", "grounding_risk": 0.1, "llm_calls": 1, "fallback_used": False,
    "provider_fallback": {"from": "a", "to": "b", "circuit_open": True},
}


def test_query_keeps_the_audit_fields() -> None:
    audit = {
        **_AUDIT,
        "answer_generated": False,
        "routing": _ROUTING,
        "entity_coverage": {"expected": 2, "covered": 1, "recovered": 0, "missing": ["x"]},
    }
    response = RagQueryResponse.model_validate(
        {"answer": "a", "sources": [], "audit": audit, "trace_id": "t-1"}
    )
    assert response.trace_id == "t-1"
    assert response.audit is not None
    assert response.audit.answer_generated is False
    assert response.audit.routing is not None
    assert response.audit.routing.provider_fallback is not None
    assert response.audit.routing.provider_fallback.from_ == "a"
    assert response.audit.entity_coverage is not None
    assert response.audit.entity_coverage.missing == ["x"]


def test_fields_an_older_server_omits_are_none() -> None:
    fact_check = FactCheckResponse.model_validate({**_FACT_CHECK, "claims": [_CLAIM]})
    assert fact_check.support_check_warning is None
    assert fact_check.claims[0].caveat is None
    query = RagQueryResponse.model_validate({"answer": "a", "sources": [], "audit": _AUDIT})
    assert query.audit is not None and query.audit.answer_generated is None


def test_cli_guard_prints_the_warnings(capsys: pytest.CaptureFixture[str]) -> None:
    claim = {**_CLAIM, "conflicting_evidence": "It costs 39.", "caveat": "At period end."}
    response = FactCheckResponse.model_validate(
        {**_FACT_CHECK, "claims": [claim], "support_check_warning": "model not loaded"}
    )
    args = argparse.Namespace(claim="c", source="s", mode="lexical", json=False, raw=False)
    with patch.object(cli, "_get_client") as client:
        client.return_value.guard.return_value = response
        cli.cmd_guard(args)
    printed = capsys.readouterr().out
    assert "model not loaded" in printed
    assert "It costs 39." in printed
    assert "At period end." in printed


def test_cli_query_json_uses_the_api_names(capsys: pytest.CaptureFixture[str]) -> None:
    response = RagQueryResponse.model_validate(
        {"answer": "a", "sources": [], "audit": {**_AUDIT, "routing": _ROUTING}}
    )
    args = argparse.Namespace(question="q", top_k=5, groups=None, json=True, raw=False)
    with patch.object(cli, "_get_client") as client:
        client.return_value.rag_query.return_value = response
        cli.cmd_query(args)
    printed = json.loads(capsys.readouterr().out)
    assert printed["audit"]["routing"]["provider_fallback"] == _ROUTING["provider_fallback"]


def test_history_entry_says_whether_its_cost_is_known() -> None:
    page = {"items": [{"task_id": "t", "cost_micro_usd": 0, "cost_known": False}],
            "next_cursor": None, "enabled": True}
    with patch.object(HistoryClient, "_request_raw", return_value=json.dumps(page).encode()):
        (item,) = HistoryClient("https://api.example").list()["items"]
    assert (item["cost_micro_usd"], item["cost_known"]) == (0, False)


_UPLOAD = {"document_id": "d", "chunks_count": 2}
_AGENT = {"id": "a", "tenant_id": "t", "name": "n", "wauldo_toml": "[agent]"}
_TRANSITION = {
    "state_name": "Draft", "condition": "ok", "raw_output": "x", "timestamp": 1, "success": True,
}


def test_text_upload_keeps_when_and_how_it_was_indexed() -> None:
    indexed = {"indexed_at": "2026-12-23T10:00:00Z", "content_type": "text", "trace_id": "t-1"}
    sent = {**_UPLOAD, **indexed}
    response = RagUploadResponse.model_validate(sent)
    assert (response.indexed_at, response.content_type, response.trace_id) == (
        "2026-12-23T10:00:00Z", "text", "t-1",
    )
    older = RagUploadResponse.model_validate(_UPLOAD)
    assert (older.indexed_at, older.content_type, older.trace_id, older.quality) == (None,) * 4


def test_orchestrator_keeps_the_record_of_the_run() -> None:
    response = OrchestratorResponse.model_validate({
        "final_output": "o", "journal": {"state_transitions": []}, "result_reuse_hit": True,
        "semantic_cache_hit": False, "model_tier": "standard", "prompt_tokens": 7,
    })
    assert response.journal == {"state_transitions": []}
    assert (response.result_reuse_hit, response.semantic_cache_hit) == (True, False)
    assert (response.model_tier, response.prompt_tokens) == ("standard", 7)
    older = OrchestratorResponse.model_validate({"final_output": "o"})
    assert (older.journal, older.result_reuse_hit, older.model_tier) == (None,) * 3
    assert older.prompt_tokens is None


def test_agent_keeps_its_revisions_and_inline_workflow() -> None:
    agent = Agent.from_dict({**_AGENT, "custom_preset_json": "{}", "head_rev": 3, "active_rev": 2})
    assert (agent.custom_preset_json, agent.head_rev, agent.active_rev) == ("{}", 3, 2)
    older = Agent.from_dict(_AGENT)
    assert (older.custom_preset_json, older.head_rev, older.active_rev) == (None, 0, 0)


def test_transition_keeps_the_model_call_and_the_tool_calls() -> None:
    call = {"tool": "calculator", "args": {"expression": "1+1"}, "success": True, "duration_ms": 3}
    sent = {**_TRANSITION, "model": "m", "temperature": 0.2, "seed": 7, "tool_calls": [call]}
    event = StateTransition.from_dict(sent)
    assert (event.model, event.temperature, event.seed, event.tool_calls) == ("m", 0.2, 7, [call])
    older = StateTransition.from_dict(_TRANSITION)
    assert (older.model, older.temperature, older.seed, older.tool_calls) == (None, None, None, [])
