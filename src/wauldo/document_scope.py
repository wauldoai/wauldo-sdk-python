"""The documents a ``rag_query`` is asked of (``document_ids``)."""

from __future__ import annotations

from typing import Iterable, List

from .exceptions import ValidationError

MAX_DOCUMENT_IDS = 100


def check_document_ids(ids: Iterable[str]) -> List[str]:
    """Return ``ids`` as sent, or raise ``ValidationError``.

    An empty list is refused rather than read as "every document": leave
    ``document_ids`` out for that. A bare string is refused too, so that
    ``"doc-1"`` is not sent as five one-letter ids.
    """
    if isinstance(ids, (str, bytes)):
        raise ValidationError("document_ids must be a list of ids, not a string", field="document_ids")
    ids = list(ids)
    if not all(isinstance(i, str) for i in ids):
        raise ValidationError(
            "document_ids must hold document ids (str), such as upload.document_id",
            field="document_ids",
        )
    if not ids:
        raise ValidationError(
            "document_ids is empty: leave it out to ask every document", field="document_ids"
        )
    if len(ids) > MAX_DOCUMENT_IDS:
        raise ValidationError(
            f"document_ids names {len(ids)} documents, at most {MAX_DOCUMENT_IDS}",
            field="document_ids",
        )
    return ids
