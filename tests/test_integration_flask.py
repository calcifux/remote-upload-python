"""Tests for the Flask upload adapter (offline)."""

from __future__ import annotations

import io

from werkzeug.datastructures import FileStorage

from remote_upload.content import UploadContent
from remote_upload.integrations.flask import upload
from remote_upload.result import UploadResult


class _Target:
    def __init__(self) -> None:
        self.received: UploadContent | None = None
        self.read_bytes: bytes = b""

    def upload(self, content: UploadContent) -> UploadResult:
        self.received = content
        self.read_bytes = content.body.read()
        return UploadResult(key="k", content_type=content.content_type)


def test_filestorage_streamed_with_type_and_filename() -> None:
    target = _Target()
    storage = FileStorage(stream=io.BytesIO(b"doc-bytes"), filename="doc.pdf", content_type="application/pdf")

    result = upload(target, storage)

    assert target.read_bytes == b"doc-bytes"
    assert target.received is not None
    assert target.received.filename == "doc.pdf"
    assert target.received.content_type == "application/pdf"
    assert result.bytes_transferred == len(b"doc-bytes")
