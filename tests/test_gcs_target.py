"""Tests for :class:`remote_upload.targets.gcs.GcsTarget` with an injected mock client."""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest
from google.api_core import exceptions as gcs_exceptions

from remote_upload.exceptions import RetryableUploadError, TerminalUploadError
from remote_upload.facade import RemoteUpload
from remote_upload.targets.gcs import GcsTarget


def _client(blob: MagicMock | None = None) -> MagicMock:
    """Build a mock storage client whose ``bucket(b).blob(o)`` yields ``blob``."""
    if blob is None:
        blob = MagicMock()
        blob.etag = "etag1"
        blob.generation = 7
    client = MagicMock()
    client.bucket.return_value.blob.return_value = blob
    return client


def test_upload_from_file_called_and_result_fields() -> None:
    client = _client()
    blob = client.bucket.return_value.blob.return_value

    # The body stream is closed once upload() returns, so drain it inside the
    # SDK call (while still open) to assert the exact bytes streamed.
    read_bytes: list[bytes] = []
    blob.upload_from_file.side_effect = lambda body, **kw: read_bytes.append(body.read())

    target = GcsTarget(bucket="my-bucket", object_name="tenant/1/photo.jpg", client=client)

    result = RemoteUpload.to(target).body(b"hello world").content_type("image/jpeg").upload()

    client.bucket.assert_called_once_with("my-bucket")
    client.bucket.return_value.blob.assert_called_once_with("tenant/1/photo.jpg")

    blob.upload_from_file.assert_called_once()
    assert read_bytes == [b"hello world"]
    assert blob.upload_from_file.call_args.kwargs["size"] == len(b"hello world")

    assert result.etag == "etag1"
    assert result.version_id == "7"
    assert result.location == "gs://my-bucket/tenant/1/photo.jpg"
    assert result.key == "tenant/1/photo.jpg"
    assert result.content_type == "image/jpeg"
    assert result.bytes_transferred == len(b"hello world")


def test_content_type_and_metadata_set_on_blob() -> None:
    client = _client()
    blob = client.bucket.return_value.blob.return_value
    target = GcsTarget(bucket="b", object_name="k", client=client)

    RemoteUpload.to(target).body(b"data").content_type("text/plain").add_metadata("owner", "alice").upload()

    assert blob.content_type == "text/plain"
    assert blob.metadata == {"owner": "alice"}
    assert blob.upload_from_file.call_args.kwargs["content_type"] == "text/plain"


def test_forbidden_maps_to_terminal() -> None:
    client = _client()
    blob = client.bucket.return_value.blob.return_value
    blob.upload_from_file.side_effect = gcs_exceptions.Forbidden("f")
    target = GcsTarget(bucket="b", object_name="k", client=client)

    with pytest.raises(TerminalUploadError):
        RemoteUpload.to(target).body(b"x").upload()


def test_internal_server_error_maps_to_retryable() -> None:
    client = _client()
    blob = client.bucket.return_value.blob.return_value
    blob.upload_from_file.side_effect = gcs_exceptions.InternalServerError("e")
    target = GcsTarget(bucket="b", object_name="k", client=client)

    with pytest.raises(RetryableUploadError):
        RemoteUpload.to(target).body(b"x").upload()


def test_too_many_requests_maps_to_retryable() -> None:
    client = _client()
    blob = client.bucket.return_value.blob.return_value
    blob.upload_from_file.side_effect = gcs_exceptions.TooManyRequests("t")
    target = GcsTarget(bucket="b", object_name="k", client=client)

    with pytest.raises(RetryableUploadError):
        RemoteUpload.to(target).body(b"x").upload()


def test_missing_bucket_raises_value_error() -> None:
    with pytest.raises(ValueError):
        GcsTarget(bucket="", object_name="k")


def test_missing_object_name_raises_value_error() -> None:
    with pytest.raises(ValueError):
        GcsTarget(bucket="b", object_name="")
