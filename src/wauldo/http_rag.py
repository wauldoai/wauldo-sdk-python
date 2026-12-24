"""The RAG methods of :class:`~wauldo.http_client.HttpClient`: uploads
(text and file), questions, and a document's access groups."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Dict, List, Optional
from urllib.parse import quote

from .document_scope import check_document_ids
from .exceptions import ValidationError
from .http_types import (
    DocumentAccessResponse,
    RagQueryResponse,
    RagUploadResponse,
    UploadFileResponse,
)
from .multipart import encode_text_upload, encode_upload_file
from .pii import check_pii_policy
from .rag_access import check_access, check_access_groups
from .rag_filters import check_filters, check_tags
from .rag_messages import check_messages

if TYPE_CHECKING:
    from .http_transport import HttpTransport


class RagMethods:
    """Mixed into :class:`~wauldo.http_client.HttpClient`, whose transport,
    base URL and ``_request`` these methods use."""

    base_url: str
    _transport: HttpTransport

    def _request(
        self, method: str, path: str, body: Optional[dict[str, Any]] = None, timeout_ms: Optional[int] = None,
    ) -> bytes:
        raise NotImplementedError

    def rag_upload(
        self,
        content: str,
        filename: Optional[str] = None,
        timeout_ms: Optional[int] = None,
        pii_policy: Optional[str] = None,
        tags: Optional[List[str]] = None,
        access_groups: Optional[List[str]] = None,
        source_url: Optional[str] = None,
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
            tags: Tags to find the document by (``filters`` of
                :meth:`rag_query`): at most 20, of 64 characters, without a
                comma. The server compares them in lower case with spaces
                collapsed, and stores them as given: keep personal data out.
            access_groups: Groups allowed to read the document (``access`` of
                :meth:`rag_query`): at most 20, of 128 characters, without a
                comma. ``None``: every question reads it.
            source_url: Where the text comes from (a URL or any reference).
                Answers cite the document's passages under it, in place of
                the file name. Blank or ``None``: not sent.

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
        metadata: dict[str, Any] = {}
        checked_tags = check_tags(tags) if tags is not None else []
        if checked_tags:
            metadata["tags"] = checked_tags
        checked_groups = check_access_groups(access_groups) if access_groups is not None else []
        if checked_groups:
            metadata["access_groups"] = checked_groups
        if source_url and source_url.strip():
            metadata["source_url"] = source_url
        if metadata:
            body["metadata"] = metadata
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
        tags: Optional[List[str]] = None,
        access_groups: Optional[List[str]] = None,
    ) -> UploadFileResponse:
        """POST /v1/upload-file -- Upload a file (PDF, DOCX, XLSX/XLS,
        PPTX, image, text) for RAG indexing; the server extracts its text.

        Args:
            file_path: The file to upload. The 10 MB limit counts the whole
                request (file, name and fields). Its name tells the server
                the file type.
            title: Optional document title stored with its passages.
            timeout_ms: Per-request timeout in milliseconds.
            pii_policy: ``"redact"`` (the server default) or ``"keep"``, as
                for :meth:`rag_upload`.
            tags: Tags to find the document by, as for :meth:`rag_upload`.
            access_groups: Groups allowed to read the document, as for
                :meth:`rag_upload`.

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
        checked_tags = check_tags(tags) if tags is not None else []
        if checked_tags:
            fields["tags"] = ",".join(checked_tags)
        checked_groups = check_access_groups(access_groups) if access_groups is not None else []
        if checked_groups:
            fields["access_groups"] = ",".join(checked_groups)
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
        messages: Optional[List[Dict[str, str]]] = None,
        filters: Optional[Dict[str, Any]] = None,
        access: Optional[List[str]] = None,
    ) -> RagQueryResponse:
        """POST /v1/query -- Query RAG knowledge base.

        Args:
            query: Search query for the RAG knowledge base.
            top_k: Upper limit on the sources an answer uses (1-100). The
                service caps it at 10: a larger value counts as 10. Often
                fewer are used; a question about several subjects, or a
                summary of a whole document, can use more.
            timeout_ms: Per-request timeout in milliseconds.
            debug: Ask the server for debug details. The hosted API ignores
                it, and this SDK does not read ``debug_info``; the retrieval
                funnel is in ``audit`` (``candidates_found``,
                ``candidates_after_tenant``, ``candidates_after_score``).
            quality_mode: "fast", "balanced", or "premium".
            document_ids: Ask only these documents (the ids ``rag_upload``
                and ``upload_file`` return, at most 100); ``None``: every
                document. ``audit.document_ids`` echoes them; a server that
                predates the filter echoes nothing and searched every document.
            messages: The conversation before ``query``, oldest first, as
                ``{"role": "user" | "assistant", "content": str}`` (at most 20,
                4,000 characters each), when ``query`` is a follow-up. The
                server rewrites it to stand alone, then searches and answers
                that rewrite; ``audit.standalone_query`` shows it.
            filters: Ask only the documents that match, as
                ``{"tags": [...], "indexed_from": ..., "indexed_before": ...}``:
                at least one of the tags, first indexed in ``[indexed_from,
                indexed_before)`` (dates, datetimes or ISO 8601 strings).
                With ``document_ids``, the documents named that also match.
                ``audit.documents_matched`` says how many were searched.
            access: The groups of the person asking: the question reads only
                the documents without ``access_groups`` and those allowing one
                of these (at most 100; ``[]``: a person in no group). ``None``:
                every document. ``audit.documents_matched`` says how many.

        Raises:
            ValidationError: If query is empty, top_k is out of range (1-100),
                document_ids is empty or names more than 100 documents,
                messages breaks the limits above, or filters is malformed.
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
        if messages is not None:
            checked = check_messages(messages)
            if checked:
                body["messages"] = checked
        if filters is not None:
            body["filters"] = check_filters(filters)
        if access is not None:
            body["access"] = check_access(access)
        data = self._request("POST", "/v1/query", body, timeout_ms=timeout_ms)
        return RagQueryResponse.model_validate_json(data)

    def set_document_access(
        self,
        document_id: str,
        groups: List[str],
        timeout_ms: Optional[int] = None,
    ) -> DocumentAccessResponse:
        """PUT /v1/documents/{document_id}/access -- Replace the groups
        allowed to read a document (live or in the trash).

        Args:
            document_id: The id an upload returned.
            groups: At most 20 groups, of 128 characters, without a comma;
                ``[]`` opens the document to every question. Compared in
                lower case with spaces collapsed.

        Raises:
            ValidationError: If ``document_id`` is empty or ``groups`` breaks
                the limits above (checked before anything is sent).
        """
        if not document_id.strip():
            raise ValidationError("document_id cannot be empty", field="document_id")
        body = {"groups": check_access_groups(groups)}
        path = f"/v1/documents/{quote(document_id, safe='')}/access"
        data = self._request("PUT", path, body, timeout_ms=timeout_ms)
        return DocumentAccessResponse.model_validate_json(data)
