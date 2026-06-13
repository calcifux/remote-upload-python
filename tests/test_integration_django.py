"""Tests for the Django upload adapter (settings configured in-process, offline)."""

from __future__ import annotations

import django
from django.conf import settings

if not settings.configured:
    settings.configure(DEBUG=True)
    django.setup()

from django.core.files.uploadedfile import SimpleUploadedFile  # noqa: E402 -- after settings.configure()

from remote_upload.content import UploadContent  # noqa: E402
from remote_upload.integrations.django import upload  # noqa: E402
from remote_upload.result import UploadResult  # noqa: E402


class _Target:
    def __init__(self) -> None:
        self.received: UploadContent | None = None
        self.read_bytes: bytes = b""

    def upload(self, content: UploadContent) -> UploadResult:
        self.received = content
        self.read_bytes = content.body.read()
        return UploadResult(key="k", content_type=content.content_type)


def test_uploadedfile_streamed_with_type_and_filename() -> None:
    target = _Target()
    file = SimpleUploadedFile("img.png", b"png-bytes", content_type="image/png")

    result = upload(target, file)

    assert target.read_bytes == b"png-bytes"
    assert target.received is not None
    assert target.received.filename == "img.png"
    assert target.received.content_type == "image/png"
    assert result.bytes_transferred == len(b"png-bytes")
