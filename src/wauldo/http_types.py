"""HTTP API types for OpenAI-compatible endpoints."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict, Field, field_serializer, field_validator

from .rag_access import check_access

# ── Chat Completions ─────────────────────────────────────────────────────


class ChatMessage(BaseModel):
    """A single message in a chat conversation."""

    role: str
    content: Optional[str] = None
    name: Optional[str] = None

    @classmethod
    def user(cls, content: str) -> ChatMessage:
        return cls(role="user", content=content)

    @classmethod
    def system(cls, content: str) -> ChatMessage:
        return cls(role="system", content=content)

    @classmethod
    def assistant(cls, content: str) -> ChatMessage:
        return cls(role="assistant", content=content)


class ChatRequest(BaseModel):
    """Request body for POST /v1/chat/completions."""

    model: str
    messages: List[ChatMessage]
    temperature: Optional[float] = None
    max_tokens: Optional[int] = None
    max_completion_tokens: Optional[int] = None
    """OpenAI's newer name for ``max_tokens``: send one or the other."""
    stream: Optional[bool] = None
    top_p: Optional[float] = None
    stop: Optional[List[str]] = None
    access: Optional[List[str]] = None
    """The groups of the person asking (at most 100), as ``access`` of
    ``rag_query``: the documents the answer draws on are those without access
    groups and those allowing one of these. ``[]`` is a person in no group.
    Left out: every document of the key. Sent as ``{"groups": [...]}``."""

    @field_validator("access", mode="before")
    @classmethod
    def _check_access(cls, groups: Any) -> Optional[List[str]]:
        # Before pydantic's own parsing: a malformed list raises this SDK's
        # ValidationError, as on ``rag_query``.
        return None if groups is None else check_access(groups)["groups"]

    @field_serializer("access")
    def _wire_access(self, groups: Optional[List[str]]) -> Optional[Dict[str, List[str]]]:
        return None if groups is None else {"groups": groups}

    @classmethod
    def quick(cls, model: str, message: str) -> ChatRequest:
        return cls(model=model, messages=[ChatMessage.user(message)])

    def checked(self) -> ChatRequest:
        """This request with ``access`` checked again: ``model_copy(update=)``
        and attribute assignment skip the validator, and a lost or malformed
        list must never reach the server as "every document"."""
        if self.access is None:
            return self
        return self.model_copy(update={"access": check_access(self.access)["groups"]})


class Usage(BaseModel):
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int


class ChatChoice(BaseModel):
    index: int
    message: ChatMessage
    finish_reason: Optional[str] = None


class ChatResponse(BaseModel):
    """Response from POST /v1/chat/completions."""

    id: str
    object: str
    created: int
    model: str
    choices: List[ChatChoice]
    usage: Usage

    def content(self) -> str:
        """Get the text content of the first choice, or empty string."""
        if self.choices and self.choices[0].message.content:
            return self.choices[0].message.content
        return ""


# ── Models ───────────────────────────────────────────────────────────────


class Model(BaseModel):
    id: str
    object: str
    created: int
    owned_by: str


class ModelList(BaseModel):
    """Response from GET /v1/models."""

    object: str
    data: List[Model]


# ── Usage ────────────────────────────────────────────────────────────────


class UsageResponse(BaseModel):
    """Response from GET /v1/usage: the calling account's usage, for a Wauldo Studio API key
    (``wld_live_``) only.

    ``limit`` and ``remaining`` are ``None`` on an unmetered plan; the ``daily_*`` fields
    are set on the no-cost plans, whose requests are also capped per UTC day.
    """

    plan: str
    period_start: str
    period_end: str
    used: int
    limit: Optional[int] = None
    remaining: Optional[int] = None
    daily_used: int = 0
    daily_limit: Optional[int] = None
    daily_remaining: Optional[int] = None
    daily_reset_at: Optional[str] = None


class OrgAccountUsage(BaseModel):
    """One member account's requests this month (the counter its quota is enforced on)."""

    account_id: str
    used: int


class OrgUsageResponse(BaseModel):
    """Response from GET /v1/org/usage: this month's requests of each account of an
    organization. ``tier`` is the organization's label, not its accounts' plans."""

    org_id: str
    org_name: str
    tier: str
    period_start: str
    period_end: str
    total_used: int
    accounts: List[OrgAccountUsage]


# ── Embeddings ───────────────────────────────────────────────────────────


class EmbeddingData(BaseModel):
    embedding: List[float]
    index: int


class EmbeddingUsage(BaseModel):
    prompt_tokens: int
    total_tokens: int


class EmbeddingResponse(BaseModel):
    """Response from POST /v1/embeddings."""

    data: List[EmbeddingData]
    model: str
    usage: EmbeddingUsage


# ── RAG ──────────────────────────────────────────────────────────────────


class RagUploadResponse(BaseModel):
    """Response from POST /v1/upload (a text sent as JSON). Only the two
    core fields are required: an older server sends no other."""

    document_id: str
    chunks_count: int
    indexed_at: Optional[str] = None
    content_type: Optional[str] = None
    trace_id: Optional[str] = None
    #: Never set for a text upload: nothing was extracted from a file.
    quality: Optional[dict[str, Any]] = None


class DocumentAccessResponse(BaseModel):
    """Response from PUT /v1/documents/{id}/access: the groups now allowed
    to read the document, sorted and normalised (empty: every question)."""

    document_id: str
    access_groups: List[str] = []
    trace_id: Optional[str] = None


class UploadFileResponse(BaseModel):
    """Response from POST /v1/upload-file (multipart document upload).

    Mirrors the server's upload response. Only the two
    core fields are required; the richer fields are optional so the SDK
    stays forward/backward compatible across server versions.
    """

    document_id: str
    chunks_count: int
    indexed_at: Optional[str] = None
    content_type: Optional[str] = None
    trace_id: Optional[str] = None
    quality: Optional[dict[str, Any]] = None


class RagSource(BaseModel):
    document_id: str
    content: str
    score: float
    chunk_id: Optional[str] = None
    metadata: Optional[dict[str, Any]] = None


class ProviderFallback(BaseModel):
    """The answer was written by another provider than the one routed to."""

    model_config = ConfigDict(populate_by_name=True)

    from_: str = Field(alias="from")  # ``from`` is a Python keyword
    to: str
    circuit_open: bool  # ``from`` was not called at all


class RoutingInfo(BaseModel):
    """How the answer was routed."""

    strategy: str
    grounding_risk: float
    llm_calls: int
    fallback_used: bool  # retried with a stronger model
    provider_fallback: Optional[ProviderFallback] = None


class EntityCoverage(BaseModel):
    """Entities a comparison question asked about, and those covered."""

    expected: int
    covered: int
    recovered: int
    missing: List[str]


class SourcesConflict(BaseModel):
    """Two passages that contradict each other on what the answer states.

    Two sentences to read, not a ruling: the two values may hold for two
    periods, two dates or two sections. Only an answer sentence that repeats
    a passage nearly word for word, or that gives both values, is compared.
    """

    statement: str
    evidence: str
    conflicting_evidence: str


class RagAuditInfo(BaseModel):
    """Audit trail for RAG responses — verification and accountability."""

    confidence: float
    retrieval_path: str
    sources_evaluated: int
    sources_used: int
    best_score: float
    grounded: bool
    confidence_label: str
    model: str
    latency_ms: int
    # Retrieval funnel diagnostics (v1.6.5+)
    candidates_found: Optional[int] = None
    candidates_after_tenant: Optional[int] = None
    candidates_after_score: Optional[int] = None
    query_type: Optional[str] = None
    # The documents the question was asked of (``document_ids``); ``None``
    # when every document was, or when the server predates the filter.
    document_ids: Optional[List[str]] = None
    # The question as searched and answered, when ``messages`` made it a
    # follow-up and the server rewrote it to stand alone.
    standalone_query: Optional[str] = None
    # How many documents ``filters`` left the question; ``0``: none matched
    # and nothing was searched. ``None`` without filters.
    documents_matched: Optional[int] = None
    hierarchical: Optional[bool] = None  # parent passages were added
    compression_ratio: Optional[float] = None  # tokens after / before
    parent_fallback: Optional[bool] = None
    routing: Optional[RoutingInfo] = None
    entity_coverage: Optional[EntityCoverage] = None
    fast_path: Optional[bool] = None  # always ``False`` on current servers
    # ``False``: no model wrote ``answer`` (e.g. the not-enough-evidence message).
    answer_generated: Optional[bool] = None
    # How ``confidence`` was read (``cross_encoder_judge``, ``cross_encoder``,
    # ``passage_score``, ``no_passage``; other values may come). ``degraded``
    # is true when a configured reader did not answer, ``degradation_reason``
    # says which. ``None`` on a greeting, where nothing is read, and on servers
    # that predate them.
    reading_method: Optional[str] = None
    degraded: Optional[bool] = None
    degradation_reason: Optional[str] = None
    # Passages that contradict each other on what the answer states, one entry
    # per answer sentence: another figure for the same thing, or a yes against
    # a no when the answer only says that two passages differ. Two sentences to
    # read, not a ruling: the two values may hold for two periods, two dates or
    # two sections. Only a sentence that repeats a passage nearly word for word,
    # or that gives both values, is compared. ``None``: none was found (or an
    # older server), not that the passages agree.
    sources_conflicts: Optional[list[SourcesConflict]] = None


class RagQueryResponse(BaseModel):
    """Response from POST /v1/query with full audit trail."""

    answer: str
    sources: List[RagSource]
    audit: Optional[RagAuditInfo] = None
    retrieval_mode: Optional[str] = None  # text | vision | fusion | fallback
    trace_id: Optional[str] = None
    # Legacy flat fields (servers < v1.6.5)
    confidence: Optional[float] = None
    grounded: Optional[bool] = None

    def get_confidence(self) -> Optional[float]:
        """Get confidence from audit (preferred) or legacy flat field."""
        if self.audit:
            return self.audit.confidence
        return self.confidence

    def get_grounded(self) -> Optional[bool]:
        """Get grounded from audit (preferred) or legacy flat field."""
        if self.audit:
            return self.audit.grounded
        return self.grounded


# ── Orchestrator ─────────────────────────────────────────────────────────


class OrchestratorResponse(BaseModel):
    """Response from POST /v1/orchestrator/execute. Everything but
    ``final_output`` is ``None`` from an older server, and from
    ``orchestrate_parallel``, which reads the output alone from its stream."""

    final_output: str
    #: The run's record, an open object: its steps in order
    #: (``state_transitions``) and how it ended.
    journal: Optional[dict[str, Any]] = None
    #: The answer was already stored for this exact prompt.
    result_reuse_hit: Optional[bool] = None
    #: The answer was already stored for a prompt close to this one.
    semantic_cache_hit: Optional[bool] = None
    #: The tier of model the run used, as the server labels it.
    model_tier: Optional[str] = None
    prompt_tokens: Optional[int] = None


# ── Fact-checking / Guard ────────────────────────────────────────────────
# Mirrors the server-side fact-check DTOs. Keep field names in lockstep
# with the `FactCheckResponse` / `ClaimResult` the API returns — this
# is the honesty-critical surface every integration (NeMo, LangChain…)
# builds on, so it must reflect the real `/v1/fact-check` shape exactly.


class ClaimResult(BaseModel):
    """A single claim extracted from the verified text."""

    text: str
    claim_type: str
    # ``verified``, or ``weak`` once every claim was fully checked (no
    # ``support_check_warning``); never with ``conflicting_sources``.
    supported: bool
    confidence: float
    confidence_label: str
    verdict: str  # verified | weak | rejected
    action: str  # allow | review | block
    reason: Optional[str] = None
    evidence: Optional[str] = None
    # Another source statement giving a different value
    # (``reason == "conflicting_sources"``).
    conflicting_evidence: Optional[str] = None
    # A condition the source puts on a verified claim: show it alongside.
    caveat: Optional[str] = None


class RelevanceResult(BaseModel):
    """Relevance of the answer to the user query — decoupled from factuality.

    A response can be fully verified against sources AND off-topic for the
    question asked. This block never influences ``verdict`` / ``confidence``.
    """

    score: float  # raw cosine similarity (0.0-1.0), model-specific scale
    verdict: str  # relevant | partial | off_topic
    rationale: Optional[str] = None  # only populated by future judge modes


class FactCheckResponse(BaseModel):
    """Response from POST /v1/fact-check (the standalone guard endpoint)."""

    verdict: str  # verified | weak | rejected
    action: str  # allow | review | block
    hallucination_rate: float
    mode: str
    total_claims: int
    supported_claims: int
    confidence: float
    claims: List[ClaimResult]
    mode_warning: Optional[str] = None
    # Only present when `query` was provided AND computable. Decoupled
    # from the factual verdict above.
    relevance: Optional[RelevanceResult] = None
    # Why relevance could not be computed (query provided but embeddings
    # unavailable). Never set when `relevance` is present.
    relevance_warning: Optional[str] = None
    # Why the check that the source states each accepted claim did not cover
    # every claim; ``None`` when it ran in full.
    support_check_warning: Optional[str] = None
    processing_time_ms: int


class CitationDetail(BaseModel):
    """One citation validation result."""

    citation: str
    source_name: str
    is_valid: bool


class VerifyCitationResponse(BaseModel):
    """Response from POST /v1/verify (citation validation)."""

    citation_ratio: float
    has_sufficient_citations: bool
    sentence_count: int
    citation_count: int
    uncited_sentences: List[str]
    citations: Optional[List[CitationDetail]] = None
    phantom_count: Optional[int] = None
    processing_time_ms: int
