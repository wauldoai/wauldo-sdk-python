"""Access groups of the documents (``access_groups`` of the uploads,
``set_document_access``) and the ``access`` of ``rag_query``.

Your application decides who may read what: it gives each document the
groups allowed to read it, and each question the groups of the person asking.
A document without groups is read by every question; a question without
``access`` reads every document (your own view, as the key holder).
"""

from __future__ import annotations

import unicodedata
from typing import Dict, Iterable, List, Mapping

from .exceptions import ValidationError

MAX_DOCUMENT_GROUPS = 20
MAX_READER_GROUPS = 100
MAX_GROUP_CHARS = 128


def check_groups(groups: Iterable[str], field: str, limit: int) -> List[str]:
    """Return ``groups`` as sent, or raise ``ValidationError`` with the limits
    the server applies (it also folds case and spaces: ``"RH"`` and ``" rh "``
    are one group)."""
    if isinstance(groups, (str, bytes, Mapping)):
        raise ValidationError(f"{field} must be a list of groups", field=field)
    out: List[str] = []
    for i, group in enumerate(groups):
        if not isinstance(group, str) or not group.strip():
            raise ValidationError(f"{field}[{i}] is empty or not a string", field=field)
        if len(_folded(group)) > MAX_GROUP_CHARS:
            raise ValidationError(
                f"{field}[{i}] exceeds {MAX_GROUP_CHARS} characters", field=field
            )
        if "," in group:
            raise ValidationError(f"{field}[{i}] holds a comma", field=field)
        out.append(group)
    if len({_folded(g) for g in out}) > limit:
        raise ValidationError(f"{field} holds at most {limit} groups", field=field)
    return out


def check_access_groups(groups: Iterable[str]) -> List[str]:
    """The groups allowed to read a document (at most 20)."""
    return check_groups(groups, "access_groups", MAX_DOCUMENT_GROUPS)


def check_access(groups: Iterable[str]) -> Dict[str, List[str]]:
    """The ``access`` of a question: the groups of the person asking (at most
    100). An empty list is a person in no group, who reads only the documents
    without groups."""
    return {"groups": check_groups(groups, "access.groups", MAX_READER_GROUPS)}


def _folded(group: str) -> str:
    """The spelling the server compares: NFC, spaces collapsed, lower case."""
    return " ".join(unicodedata.normalize("NFC", group).split()).lower()
