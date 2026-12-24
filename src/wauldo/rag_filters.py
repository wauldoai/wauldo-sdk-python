"""Document tags (``tags`` of the uploads) and the ``filters`` of ``rag_query``."""

from __future__ import annotations

import datetime as _dt
import unicodedata
from typing import Any, Dict, Iterable, List, Mapping, Union

from .exceptions import ValidationError

MAX_TAGS = 20
MAX_TAG_CHARS = 64
FILTER_KEYS = ("tags", "indexed_from", "indexed_before")

Instant = Union[str, _dt.date, _dt.datetime]


def check_tags(tags: Iterable[str], field: str = "tags") -> List[str]:
    """Return ``tags`` as sent, or raise ``ValidationError`` with the limits
    the server applies (it also folds case and spaces: ``"RH"`` and ``" rh "``
    are one tag)."""
    if isinstance(tags, (str, bytes, Mapping)):
        raise ValidationError(f"{field} must be a list of tags", field=field)
    out: List[str] = []
    for i, tag in enumerate(tags):
        if not isinstance(tag, str) or not tag.strip():
            raise ValidationError(f"{field}[{i}] is empty or not a string", field=field)
        if len(_folded(tag)) > MAX_TAG_CHARS:
            raise ValidationError(f"{field}[{i}] exceeds {MAX_TAG_CHARS} characters", field=field)
        if "," in tag:
            raise ValidationError(f"{field}[{i}] holds a comma", field=field)
        out.append(tag)
    if len({_folded(t) for t in out}) > MAX_TAGS:
        raise ValidationError(f"{field} holds at most {MAX_TAGS} tags", field=field)
    return out


def _folded(tag: str) -> str:
    """The spelling the server compares: NFC, spaces collapsed, lower case."""
    return " ".join(unicodedata.normalize("NFC", tag).split()).lower()


def check_filters(filters: Mapping[str, Any]) -> Dict[str, Any]:
    """Return ``filters`` as the server reads it, or raise ``ValidationError``.

    ``{"tags": [...], "indexed_from": ..., "indexed_before": ...}``: documents
    carrying at least one of the tags, first indexed in ``[indexed_from,
    indexed_before)``. A date or datetime is sent as ISO 8601 (a naive
    datetime is taken as UTC).
    """
    if not isinstance(filters, Mapping):
        raise ValidationError(
            'filters is a dict: {"tags": [...], "indexed_from": ..., "indexed_before": ...}',
            field="filters",
        )
    unknown = sorted(set(filters) - set(FILTER_KEYS))
    if unknown:
        raise ValidationError(f"filters: unknown key {unknown[0]!r}", field="filters")
    out: Dict[str, Any] = {}
    if filters.get("tags") is not None:
        tags = check_tags(filters["tags"], "filters.tags")
        if not tags:
            raise ValidationError("filters.tags is empty: leave it out", field="filters")
        out["tags"] = tags
    for key in ("indexed_from", "indexed_before"):
        if filters.get(key) is not None:
            out[key] = _instant(filters[key], f"filters.{key}")
    if not out:
        raise ValidationError(
            "filters is empty: leave it out to ask every document", field="filters"
        )
    return out


def _instant(value: Instant, field: str) -> str:
    if isinstance(value, _dt.datetime):
        if value.tzinfo is None:
            value = value.replace(tzinfo=_dt.timezone.utc)
        return value.isoformat()
    if isinstance(value, _dt.date):
        return value.isoformat()
    if isinstance(value, str) and value.strip():
        return value.strip()
    raise ValidationError(f"{field} must be a date, a datetime or an ISO 8601 string", field=field)
