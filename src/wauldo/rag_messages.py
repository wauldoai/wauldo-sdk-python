"""The conversation a follow-up ``rag_query`` belongs to (``messages``)."""

from __future__ import annotations

from typing import Any, Dict, Iterable, List, Mapping

from .exceptions import ValidationError

MAX_MESSAGES = 20
MAX_MESSAGE_CHARS = 4_000
ROLES = ("user", "assistant")


def check_messages(messages: Iterable[Mapping[str, Any]]) -> List[Dict[str, str]]:
    """Return ``messages`` as sent (``{"role", "content"}``, oldest first), or
    raise ``ValidationError`` with the limits the server applies."""
    if isinstance(messages, (str, bytes, Mapping)):
        raise ValidationError("messages must be a list of {role, content}", field="messages")
    out: List[Dict[str, str]] = []
    for i, m in enumerate(messages):
        role = m.get("role") if isinstance(m, Mapping) else None
        content = m.get("content") if isinstance(m, Mapping) else None
        if role not in ROLES or not isinstance(content, str):
            raise ValidationError(
                f"messages[{i}] must be {{'role': 'user' or 'assistant', 'content': str}}",
                field="messages",
            )
        if len(content) > MAX_MESSAGE_CHARS:
            raise ValidationError(
                f"messages[{i}] exceeds {MAX_MESSAGE_CHARS} characters", field="messages"
            )
        out.append({"role": role, "content": content})
    if len(out) > MAX_MESSAGES:
        raise ValidationError(f"messages holds at most {MAX_MESSAGES} messages", field="messages")
    return out
