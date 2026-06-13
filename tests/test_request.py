"""End-to-end tests for :class:`remote_upload.request.RemoteUploadRequest`."""

from __future__ import annotations

import hashlib
from datetime import timedelta
from pathlib import Path

import pytest

from remote_upload.content import UploadContent
from remote_upload.facade import RemoteUpload
from remote_upload.result import UploadResult


class FakeTarget:
    """A target that fully drains the body and echoes back content type.

    Captures the last :class:`UploadContent` it received so tests can assert on
    the length / metadata / filename the request computed.
    """

    def __init__(self) -> None:
        self.received: UploadContent | None = None
        self.read_bytes: bytes = b""

    def upload(self, content: UploadContent) -> UploadResult:
        self.received = content
        self.read_bytes = content.body.read()
        return UploadResult(key="k", location="loc", content_type=content.content_type)


def test_body_bytes_sets_exact_length() -> None:
    target = FakeTarget()
    data = b"hello bytes body"

    result = RemoteUpload.to(target).body(data).upload()

    assert target.received is not None
    assert target.received.content_length == len(data)
    assert target.read_bytes == data
    assert result.bytes_transferred == len(data)


def test_body_stream_with_explicit_length() -> None:
    import io

    target = FakeTarget()
    data = b"stream body content"

    result = RemoteUpload.to(target).body(io.BytesIO(data), length=len(data)).upload()

    assert target.received is not None
    assert target.received.content_length == len(data)
    assert result.bytes_transferred == len(data)


def test_body_file_infers_length_filename_and_content_type(tmp_path: Path) -> None:
    target = FakeTarget()
    data = b"<html><body>hi</body></html>"
    path = tmp_path / "page.html"
    path.write_bytes(data)

    result = RemoteUpload.to(target).body_file(path).upload()

    assert target.received is not None
    assert target.received.content_length == len(data)
    assert target.received.filename == "page.html"
    assert target.received.content_type == "text/html"
    assert result.content_type == "text/html"
    assert result.bytes_transferred == len(data)


def test_upload_without_body_raises_value_error() -> None:
    target = FakeTarget()

    with pytest.raises(ValueError):
        RemoteUpload.to(target).upload()


def test_metadata_replaces_and_add_metadata_appends() -> None:
    target = FakeTarget()

    (RemoteUpload.to(target).body(b"data").metadata({"a": "1", "b": "2"}).add_metadata("c", "3").upload())

    assert target.received is not None
    assert dict(target.received.metadata) == {"a": "1", "b": "2", "c": "3"}


def test_metadata_replace_overwrites_previous() -> None:
    target = FakeTarget()

    (RemoteUpload.to(target).body(b"data").add_metadata("old", "x").metadata({"new": "y"}).upload())

    assert target.received is not None
    assert dict(target.received.metadata) == {"new": "y"}


def test_checksum_populates_algorithm_and_hex() -> None:
    target = FakeTarget()
    data = b"checksum me please" * 32

    result = RemoteUpload.to(target).body(data).checksum("sha256").upload()

    assert result.checksum_algorithm == "sha256"
    assert result.checksum_hex == hashlib.sha256(data).hexdigest()


def test_result_duration_is_timedelta() -> None:
    target = FakeTarget()

    result = RemoteUpload.to(target).body(b"data").upload()

    assert isinstance(result.duration, timedelta)
    assert result.duration >= timedelta(0)


def test_on_progress_callback_fires() -> None:
    target = FakeTarget()
    data = b"progress payload"
    calls: list[tuple[int, int | None]] = []

    RemoteUpload.to(target).body(data).on_progress(
        lambda transferred, total: calls.append((transferred, total))
    ).upload()

    assert calls
    assert calls[-1][0] == len(data)
    assert calls[-1][1] == len(data)
