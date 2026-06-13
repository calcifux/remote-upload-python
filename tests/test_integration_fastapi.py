"""Tests for the FastAPI upload adapter (offline)."""

from __future__ import annotations

import io

from fastapi import UploadFile
from starlette.datastructures import Headers

from remote_upload.content import UploadContent
from remote_upload.integrations.fastapi import upload
from remote_upload.result import UploadResult


class _Target:
    def __init__(self) -> None:
        self.received: UploadContent | None = None
        self.read_bytes: bytes = b""

    def upload(self, content: UploadContent) -> UploadResult:
        self.received = content
        self.read_bytes = content.body.read()
        return UploadResult(key="k", content_type=content.content_type)


def test_uploadfile_streamed_with_type_and_filename() -> None:
    target = _Target()
    file = UploadFile(
        file=io.BytesIO(b"photo-bytes"),
        size=11,
        filename="photo.jpg",
        headers=Headers({"content-type": "image/jpeg"}),
    )

    result = upload(target, file)

    assert target.read_bytes == b"photo-bytes"
    assert target.received is not None
    assert target.received.filename == "photo.jpg"
    assert target.received.content_type == "image/jpeg"
    assert result.bytes_transferred == 11
