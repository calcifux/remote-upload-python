"""Tests for the public :class:`RemoteUpload` facade and its ``to`` routing."""

from __future__ import annotations

import io

from remote_upload import RemoteUpload, RemoteUploadRequest, UploadContent, UploadResult
from remote_upload.targets.http import HttpTarget


class _FakeTarget:
    """A bare-bones :class:`UploadTarget` used to check pass-through routing."""

    def __init__(self) -> None:
        self.received: bytes | None = None

    def upload(self, content: UploadContent) -> UploadResult:
        self.received = content.body.read()
        return UploadResult(key="fake")


def test_to_url_wraps_in_http_target() -> None:
    request = RemoteUpload.to("http://x/y")

    assert isinstance(request, RemoteUploadRequest)
    assert isinstance(request._target, HttpTarget)


def test_to_https_url_wraps_in_http_target() -> None:
    request = RemoteUpload.to("https://api.example.com/files/report.pdf")

    assert isinstance(request, RemoteUploadRequest)
    assert isinstance(request._target, HttpTarget)


def test_to_target_passes_through() -> None:
    target = _FakeTarget()

    request = RemoteUpload.to(target)

    assert isinstance(request, RemoteUploadRequest)
    assert request._target is target


def test_to_target_pass_through_uploads_via_that_target() -> None:
    target = _FakeTarget()

    result = RemoteUpload.to(target).body(io.BytesIO(b"hello"), length=5).upload()

    assert result.key == "fake"
    assert target.received == b"hello"
    assert result.bytes_transferred == 5
