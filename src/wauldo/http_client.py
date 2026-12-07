"""HTTP client for Wauldo REST API (OpenAI-compatible)."""

from __future__ import annotations

import json
import logging
from collections.abc import Iterator
from typing import TYPE_CHECKING, Any, Callable, List, Optional, Union
from urllib.parse import quote

from ._auth import is_client_key
from .exceptions import UnsupportedOperationError, ValidationError
from .http_streaming import post_sse_final_output, stream_chat_sse
from .http_transport import HttpTransport
from .http_types import (
    ChatRequest,
    ChatResponse,
    EmbeddingResponse,
    FactCheckResponse,
    ModelList,
    OrgUsageResponse,
    UsageResponse,
    OrchestratorResponse,
    RagQueryResponse,
    RagUploadResponse,
    UploadFileResponse,
    VerifyCitationResponse,
)
from .multipart import MAX_UPLOAD_FILE_SIZE, encode_text_upload, encode_upload_file
from .document_scope import check_document_ids
from .pii import check_pii_policy

if TYPE_CHECKING:
    from .conversation import Conversation

logger = logging.getLogger("wauldo")

#: Verification modes accepted by ``/v1/fact-check``.
FACT_CHECK_MODES = ("lexical", "hybrid", "semantic")


class HttpClient:
    """Synchronous HTTP client for the Wauldo REST API.

    Covers all OpenAI-compatible endpoints plus RAG and orchestrator.
    Uses only stdlib (no external HTTP dependency).
    """

    def __init__(
        self,
        base_url: str = "http://localhost:3000",
        api_key: Optional[str] = None,
        timeout: int = 120,
        max_retries: int = 3,
        retry_backoff: float = 1.0,
        headers: Optional[dict[str, str]] = None,
        on_request: Optional[Callable[[str, str], None]] = None,
        on_response: Optional[Callable[[int, float], None]] = None,
        on_error: Optional[Callable[[Exception], None]] = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.timeout = timeout
        self._extra_headers: dict[str, str] = headers or {}
        self._transport = HttpTransport(
            timeout=timeout,
            max_retries=max_retries,
            retry_backoff=retry_backoff,
            headers_fn=self._headers,
            on_request=on_request,
            on_response=on_response,
            on_error=on_error,
        )

    def close(self) -> None:
        """Close the connections kept open between calls. The client stays
        usable: later calls open, and keep, connections again.

        Without it, they close when the garbage collector frees the client:
        the transport calls back the client for its headers, a cycle that
        reference counting alone does not free.
        """
        self._transport._pool.close()

    def __enter__(self) -> HttpClient:
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()

    def _headers(self) -> dict[str, str]:
        h: dict[str, str] = {"Content-Type": "application/json"}
        if self.api_key:
            h["Authorization"] = f"Bearer {self.api_key}"
        h.update(self._extra_headers)
        if is_client_key(self.api_key):
            h = {name: value for name, value in h.items() if name.lower() != "x-rapidapi-user"}
        return h

    def _request(
        self, method: str, path: str, body: Optional[dict[str, Any]] = None, timeout_ms: Optional[int] = None,
    ) -> bytes:
        url = f"{self.base_url}{path}"
        data = json.dumps(body).encode() if body else None
        return self._transport.execute(method, url, data=data, timeout_ms=timeout_ms)

    # ── OpenAI-compatible endpoints ──────────────────────────────────────

    def list_models(self) -> ModelList:
        """GET /v1/models -- List available LLM models."""
        data = self._request("GET", "/v1/models")
        return ModelList.model_validate_json(data)

    def get_usage(self) -> UsageResponse:
        """GET /v1/usage -- The calling account's requests this month (and today on a
        no-cost plan). Needs a Wauldo Studio API key (``wld_live_``)."""
        data = self._request("GET", "/v1/usage")
        return UsageResponse.model_validate_json(data)

    def get_org_usage(self, org_id: Optional[str] = None) -> OrgUsageResponse:
        """GET /v1/org/usage -- This month's requests of each account of an organization.

        With a member account's Wauldo Studio API key (``wld_live_``), leave
        ``org_id`` unset: the server reads that account's organization. The API
        operator's admin credential passes ``org_id`` (HTTP 400 without it). Any
        other credential, or another organization's ``org_id``, gets HTTP 403."""
        path = "/v1/org/usage"
        if org_id is not None:
            path += "?org_id=" + quote(org_id, safe="")
        data = self._request("GET", path)
        return OrgUsageResponse.model_validate_json(data)

    def chat(
        self, request: ChatRequest, timeout_ms: Optional[int] = None,
    ) -> ChatResponse:
        """POST /v1/chat/completions -- Chat completion (non-streaming).

        Args:
            request: The chat request containing model, messages, and options.
            timeout_ms: Per-request timeout in milliseconds. Overrides the
                client-level ``timeout`` for this single call.

        Returns:
            Validated ``ChatResponse`` with choices and usage stats.
        """
        if not request.messages:
            raise ValueError("messages cannot be empty")
        req = request.model_copy(update={"stream": False})
        data = self._request(
            "POST", "/v1/chat/completions", req.model_dump(exclude_none=True), timeout_ms=timeout_ms,
        )
        return ChatResponse.model_validate_json(data)

    def chat_simple(
        self, model: str, message: str, timeout_ms: Optional[int] = None, **kwargs: object,
    ) -> str:
        """Convenience: single message chat, returns content string.

        Args:
            model: LLM model identifier.
            message: The user message.
            timeout_ms: Per-request timeout in milliseconds.
            **kwargs: Extra fields forwarded to ``ChatRequest``.

        Returns:
            The assistant reply as a plain string.
        """
        req = ChatRequest.quick(model, message)
        if kwargs:
            req = req.model_copy(update=kwargs)
        resp = self.chat(req, timeout_ms=timeout_ms)
        return resp.choices[0].message.content or ""

    def chat_stream(self, request: ChatRequest) -> Iterator[str]:
        """POST /v1/chat/completions -- SSE streaming, yields content chunks."""
        req = request.model_copy(update={"stream": True})
        url = f"{self.base_url}/v1/chat/completions"
        data = json.dumps(req.model_dump(exclude_none=True)).encode()
        yield from stream_chat_sse(url, data, self._headers(), self.timeout)

    def embeddings(self, input: Union[str, List[str]], model: str) -> EmbeddingResponse:
        """POST /v1/embeddings -- Generate text embeddings with legacy credentials."""
        if is_client_key(self.api_key):
            raise UnsupportedOperationError(
                "POST /v1/embeddings is not available to managed client keys"
            )
        body = {"input": input, "model": model}
        data = self._request("POST", "/v1/embeddings", body)
        return EmbeddingResponse.model_validate_json(data)

    # ── RAG endpoints ────────────────────────────────────────────────────

    _MAX_UPLOAD_SIZE = MAX_UPLOAD_FILE_SIZE  # 10 MB, the whole request body

    def rag_upload(
        self,
        content: str,
        filename: Optional[str] = None,
        timeout_ms: Optional[int] = None,
        pii_policy: Optional[str] = None,
    ) -> RagUploadResponse:
        """POST /v1/upload -- Upload document for RAG indexing.

        Args:
            content: The document text to index. The 10 MB limit counts the
                request as sent, in UTF-8 (2 to 4 bytes for a non-ASCII
                character).
            filename: Optional source filename for metadata.
            timeout_ms: Per-request timeout in milliseconds.
            pii_policy: ``"redact"`` replaces emails, phone numbers... with
                placeholders; ``"keep"`` stores your text as sent (e.g. a
                support address you want answers to quote). Default: the
                server's, ``"redact"``.

        Returns:
            ``RagUploadResponse`` with document_id and chunks_count.

        Raises:
            ValidationError: If content is empty, or the encoded request
                exceeds 10 MB (checked before anything is sent).
        """
        if not content.strip():
            raise ValidationError("Content cannot be empty", field="content")
        body: dict[str, Any] = {"content": content}
        if filename:
            body["filename"] = filename
        if pii_policy is not None:
            body["pii_policy"] = check_pii_policy(pii_policy)
        raw = self._transport.execute(
            "POST", f"{self.base_url}/v1/upload", data=encode_text_upload(body),
            timeout_ms=timeout_ms,
        )
        return RagUploadResponse.model_validate_json(raw)

    def upload_file(
        self,
        file_path: str,
        title: Optional[str] = None,
        *,
        timeout_ms: Optional[int] = None,
        pii_policy: Optional[str] = None,
    ) -> UploadFileResponse:
        """POST /v1/upload-file -- Upload a file (PDF, DOCX, image, text) for
        RAG indexing; the server extracts its text.

        Args:
            file_path: The file to upload. The 10 MB limit counts the whole
                request (file, name and fields). Its name tells the server
                the file type.
            title: Optional document title stored with its passages.
            timeout_ms: Per-request timeout in milliseconds.
            pii_policy: ``"redact"`` (the server default) or ``"keep"``, as
                for :meth:`rag_upload`.

        Returns:
            ``UploadFileResponse`` with document_id, chunks_count,
            content_type and the extraction quality.

        Raises:
            ValidationError: If the file is missing or empty, the request
                would exceed 10 MB, or ``pii_policy`` is unknown.
        """
        fields: dict[str, str] = {}
        if title:
            fields["title"] = title
        if pii_policy is not None:
            fields["pii_policy"] = check_pii_policy(pii_policy)
        body, content_type = encode_upload_file(file_path, fields)
        raw = self._transport.execute(
            "POST", f"{self.base_url}/v1/upload-file", data=body,
            timeout_ms=timeout_ms, content_type=content_type,
        )
        return UploadFileResponse.model_validate_json(raw)

    def rag_query(
        self,
        query: str,
        top_k: int = 5,
        timeout_ms: Optional[int] = None,
        debug: bool = False,
        quality_mode: Optional[str] = None,
        document_ids: Optional[List[str]] = None,
    ) -> RagQueryResponse:
        """POST /v1/query -- Query RAG knowledge base.

        Args:
            query: Search query for the RAG knowledge base.
            top_k: Number of sources to retrieve (1-100).
            timeout_ms: Per-request timeout in milliseconds.
            debug: Enable debug mode — returns retrieval funnel details.
            quality_mode: "fast", "balanced", or "premium".
            document_ids: Ask only these documents (the ids ``rag_upload``
                and ``upload_file`` return, at most 100); ``None``: every
                document. ``audit.document_ids`` echoes them; a server that
                predates the filter echoes nothing and searched every document.

        Raises:
            ValidationError: If query is empty, top_k is out of range (1-100),
                or document_ids is empty or names more than 100 documents.
        """
        if not query.strip():
            raise ValidationError("Query cannot be empty", field="query")
        if not 1 <= top_k <= 100:
            raise ValidationError("top_k must be between 1 and 100", field="top_k")
        body: dict[str, Any] = {"query": query, "top_k": top_k}
        if debug:
            body["debug"] = True
        if quality_mode:
            body["quality_mode"] = quality_mode
        if document_ids is not None:
            body["document_ids"] = check_document_ids(document_ids)
        data = self._request("POST", "/v1/query", body, timeout_ms=timeout_ms)
        return RagQueryResponse.model_validate_json(data)

    # ── Orchestrator endpoints ───────────────────────────────────────────

    def orchestrate(self, prompt: str) -> OrchestratorResponse:
        """POST /v1/orchestrator/execute -- Route to best specialist agent."""
        data = self._request("POST", "/v1/orchestrator/execute", {"prompt": prompt})
        return OrchestratorResponse.model_validate_json(data)

    # ── Fact-checking / Guard ────────────────────────────────────────────

    def fact_check(
        self,
        text: str,
        source_context: str,
        mode: str = "lexical",
        query: Optional[str] = None,
        relevance_mode: Optional[str] = None,
    ) -> FactCheckResponse:
        """POST /v1/fact-check -- Standalone hallucination guard.

        Verifies ``text`` against ``source_context`` and returns a typed
        verdict (``verified`` / ``weak`` / ``rejected``) plus a recommended
        ``action`` (``allow`` / ``review`` / ``block``) and per-claim detail.

        Args:
            text: The response/text to verify. Must be non-empty.
            source_context: Ground-truth context to check claims against.
                Required -- the server rejects a missing context with 400.
            mode: ``"lexical"`` (fast), ``"hybrid"`` or ``"semantic"``.
            query: Original user question. When provided, the response
                includes a ``relevance`` block scoring how well ``text``
                addresses it -- decoupled from the factual verdict
                (verified + off_topic is a valid combination).
            relevance_mode: Relevance scoring mode. Only ``"fast"``
                (embedding cosine) is currently supported server-side.
                Requires ``query``.
        """
        if not text:
            raise ValueError("text cannot be empty")
        if not source_context:
            raise ValueError("source_context is required for verification")
        if mode not in FACT_CHECK_MODES:
            raise ValueError(f"mode must be one of {FACT_CHECK_MODES}, got {mode!r}")
        if relevance_mode is not None and query is None:
            raise ValueError("relevance_mode requires query to be provided")
        body: dict[str, Any] = {"text": text, "source_context": source_context, "mode": mode}
        if query is not None:
            body["query"] = query
        if relevance_mode is not None:
            body["relevance_mode"] = relevance_mode
        data = self._request("POST", "/v1/fact-check", body)
        return FactCheckResponse.model_validate_json(data)

    def guard(
        self,
        text: str,
        source_context: str,
        mode: str = "lexical",
        query: Optional[str] = None,
        relevance_mode: Optional[str] = None,
    ) -> FactCheckResponse:
        """Alias for :meth:`fact_check`, kept for parity with the async / TS /
        Rust SDKs (all of which expose ``guard``)."""
        return self.fact_check(text, source_context, mode, query, relevance_mode)

    def verify_citation(
        self,
        text: str,
        sources: Optional[List[dict]] = None,
        threshold: Optional[float] = None,
    ) -> VerifyCitationResponse:
        """POST /v1/verify -- Validate inline citations against sources."""
        body: dict[str, Any] = {"text": text}
        if sources is not None:
            body["sources"] = sources
        if threshold is not None:
            body["threshold"] = threshold
        data = self._request("POST", "/v1/verify", body)
        return VerifyCitationResponse.model_validate_json(data)

    def orchestrate_parallel(self, prompt: str) -> OrchestratorResponse:
        """POST /v1/orchestrator/parallel -- Run all 4 specialists in parallel.

        The route answers a stream of state transitions (SSE); this reads it to
        its terminal event and returns the run's output. Raises ``ServerError``
        when the run fails or the stream is cut before its result.
        """
        url = f"{self.base_url}/v1/orchestrator/parallel"
        data = json.dumps({"prompt": prompt}).encode()
        output = post_sse_final_output(url, data, self._headers(), self.timeout)
        return OrchestratorResponse(final_output=output)

    # ── Convenience helpers ──────────────────────────────────────────────

    def conversation(
        self, system: Optional[str] = None, model: str = "default",
    ) -> Conversation:
        """Create a stateful ``Conversation`` with automatic history management.

        Args:
            system: Optional system prompt prepended to every request.
            model: LLM model identifier used for all turns.

        Returns:
            A ``Conversation`` instance bound to this client.
        """
        from .conversation import Conversation as Conv
        return Conv(self, system=system, model=model)

    def rag_ask(self, question: str, text: str, source: str = "document") -> str:
        """Upload text and query in one call. Returns answer string.

        Args:
            question: The question to ask about the document.
            text: The document content to upload and index.
            source: Filename label for the uploaded document.

        Returns:
            The answer string from the RAG pipeline.
        """
        self.rag_upload(content=text, filename=source)
        result = self.rag_query(question)
        return result.answer
