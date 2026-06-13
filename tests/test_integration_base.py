"""Tests for the framework-neutral upload integration helper (no framework needed)."""

from __future__ import annotations

import io

from remote_upload.content import UploadContent
from remote_upload.integrations._base import upload
from remote_upload.result import UploadResult


class _Target:
    """Fake :class:`UploadTarget` that drains the body and captures the content."""

    def __init__(self) -> None:
        self.received: UploadContent | None = None
        self.read_bytes: bytes = b""

    def upload(self, content: UploadContent) -> UploadResult:
        self.received = content
        self.read_bytes = content.body.read()
        return UploadResult(key="k", content_type=content.content_type)


def test_base_forwards_stream_and_metadata() -> None:
    target = _Target()

    result = upload(target, stream=io.BytesIO(b"abc"), length=3, content_type="text/plain", filename="a.txt")

    assert target.read_bytes == b"abc"
    assert target.received is not None
    assert target.received.content_length == 3
    assert target.received.content_type == "text/plain"
    assert target.received.filename == "a.txt"
    assert result.bytes_transferred == 3


def test_base_omits_absent_metadata() -> None:
    target = _Target()

    upload(target, stream=io.BytesIO(b"x"))

    assert target.received is not None
    assert target.received.content_type is None
    assert target.received.filename is None
