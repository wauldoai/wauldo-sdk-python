"""Request bodies of the upload endpoints, sized as the server counts them:
``multipart/form-data`` for files, JSON for text (stdlib only)."""

from __future__ import annotations

import json
import os
import uuid
from typing import Any, Dict, List, Optional, Tuple

from .exceptions import ValidationError
from .pii import check_pii_policy
from .rag_access import check_access_groups
from .rag_filters import check_tags

#: Largest upload the server reads (10 MB). The limit counts the whole
#: request (the file, its name and the form fields), so the file itself must
#: be a few hundred bytes smaller: a larger file is refused before it is
#: read, a larger request before it is sent.
MAX_UPLOAD_FILE_SIZE = 10 * 1024 * 1024


def read_upload_file(file_path: str) -> bytes:
    """Read a file to upload; :class:`ValidationError` when it is missing,
    empty, or larger than :data:`MAX_UPLOAD_FILE_SIZE`."""
    if not os.path.isfile(file_path):
        raise ValidationError(f"File not found: {file_path}", field="file_path")
    size = os.path.getsize(file_path)
    if size == 0:
        raise ValidationError("The file is empty", field="file_path")
    if size > MAX_UPLOAD_FILE_SIZE:
        raise ValidationError(
            f"File exceeds the 10 MB limit ({size} > {MAX_UPLOAD_FILE_SIZE} bytes)",
            field="file_path",
        )
    with open(file_path, "rb") as f:
        return f.read()


def encode_upload_file(
    file_path: str,
    title: Optional[str] = None,
    pii_policy: Optional[str] = None,
    tags: Optional[List[str]] = None,
    access_groups: Optional[List[str]] = None,
) -> Tuple[bytes, str]:
    """The body and ``Content-Type`` of the upload of ``file_path``
    (``POST /v1/upload-file``), as the sync and the async client send it;
    :class:`ValidationError` when a field is refused by its check, the file
    by :func:`read_upload_file`, or when the encoded request is larger than
    :data:`MAX_UPLOAD_FILE_SIZE` (the server would refuse it unread)."""
    fields: Dict[str, str] = {}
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
    data = read_upload_file(file_path)
    body, content_type = encode_multipart(os.path.basename(file_path), data, fields)
    if len(body) > MAX_UPLOAD_FILE_SIZE:
        raise ValidationError(
            f"Upload exceeds the 10 MB limit ({len(body)} > {MAX_UPLOAD_FILE_SIZE} bytes, "
            "file name and form fields included)",
            field="file_path",
        )
    return body, content_type


def encode_text_upload(
    content: str,
    filename: Optional[str] = None,
    pii_policy: Optional[str] = None,
    tags: Optional[List[str]] = None,
    access_groups: Optional[List[str]] = None,
    source_url: Optional[str] = None,
) -> bytes:
    """The JSON body of a text upload (``POST /v1/upload``), exactly as the
    sync and the async client send it; :class:`ValidationError` when the
    text is empty, a field is refused by its check, or the body is larger
    than :data:`MAX_UPLOAD_FILE_SIZE`.

    The server's limit counts the bytes of the request, not the characters
    of the text. The body is UTF-8 JSON, as the TypeScript and Rust SDKs
    send it (2 to 4 bytes for a non-ASCII character; escaping them would
    take 6 to 12 and refuse texts the other SDKs accept), so a text of a
    few million characters can still be over the limit while its length
    looks well under it."""
    if not content.strip():
        raise ValidationError("Content cannot be empty", field="content")
    body: Dict[str, Any] = {"content": content}
    if filename:
        body["filename"] = filename
    if pii_policy is not None:
        body["pii_policy"] = check_pii_policy(pii_policy)
    metadata: Dict[str, Any] = {}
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
    data = json.dumps(body, ensure_ascii=False).encode("utf-8")
    if len(data) > MAX_UPLOAD_FILE_SIZE:
        raise ValidationError(
            f"Content exceeds the 10 MB limit once encoded ({len(data)} > "
            f"{MAX_UPLOAD_FILE_SIZE} bytes of UTF-8 JSON; non-ASCII characters take 2 to 4 bytes)",
            field="content",
        )
    return data


def encode_multipart(filename: str, data: bytes, fields: Dict[str, str]) -> Tuple[bytes, str]:
    """The body and the ``Content-Type`` header of a form holding the
    text fields, then the ``file`` part (the fields, access groups among
    them, are read before the file). The boundary never occurs in the
    file, and quotes or line breaks in the file name are replaced so the
    name cannot end its header early."""
    boundary = f"----WauldoBoundary{uuid.uuid4().hex}"
    while boundary.encode() in data:
        boundary = f"----WauldoBoundary{uuid.uuid4().hex}"
    safe_name = filename.replace('"', "_").replace("\r", "_").replace("\n", "_")
    parts = []
    for name, value in fields.items():
        header = f"--{boundary}\r\nContent-Disposition: form-data; name=\"{name}\"\r\n\r\n"
        parts.append(f"{header}{value}\r\n".encode())
    parts += [
        (
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; "
            f"filename=\"{safe_name}\"\r\nContent-Type: application/octet-stream\r\n\r\n"
        ).encode(),
        data,
        b"\r\n",
        f"--{boundary}--\r\n".encode(),
    ]
    return b"".join(parts), f"multipart/form-data; boundary={boundary}"
