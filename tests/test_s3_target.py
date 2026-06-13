"""Tests for :class:`remote_upload.targets.s3.S3Target` with an injected mock client."""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest
from botocore.exceptions import ClientError, EndpointConnectionError

from remote_upload.exceptions import RetryableUploadError, TerminalUploadError
from remote_upload.facade import RemoteUpload
from remote_upload.targets.s3 import S3Target


def _client() -> MagicMock:
    client = MagicMock()
    client.put_object.return_value = {"ETag": '"abc"', "VersionId": "v1"}
    return client


def test_put_object_called_with_built_kwargs() -> None:
    client = _client()
    target = S3Target(bucket="my-bucket", key="tenant/1/photo.jpg", client=client)

    result = (
        RemoteUpload.to(target).body(b"hello world").content_type("image/jpeg").add_metadata("owner", "alice").upload()
    )

    client.put_object.assert_called_once()
    kwargs = client.put_object.call_args.kwargs
    assert kwargs["Bucket"] == "my-bucket"
    assert kwargs["Key"] == "tenant/1/photo.jpg"
    assert kwargs["Body"] == b"hello world"
    assert kwargs["ContentType"] == "image/jpeg"
    assert kwargs["Metadata"] == {"owner": "alice"}

    assert result.key == "tenant/1/photo.jpg"
    assert result.bytes_transferred == len(b"hello world")


def test_etag_quotes_stripped_and_version_id() -> None:
    client = _client()
    target = S3Target(bucket="b", key="k", client=client)

    result = RemoteUpload.to(target).body(b"data").upload()

    assert result.etag == "abc"
    assert result.version_id == "v1"


def test_content_type_and_metadata_omitted_when_absent() -> None:
    client = _client()
    target = S3Target(bucket="b", key="k", client=client)

    RemoteUpload.to(target).body(b"data").upload()

    kwargs = client.put_object.call_args.kwargs
    assert "ContentType" not in kwargs
    assert "Metadata" not in kwargs


def test_location_uses_s3_scheme_without_endpoint() -> None:
    client = _client()
    target = S3Target(bucket="my-bucket", key="path/file.bin", client=client)

    result = RemoteUpload.to(target).body(b"x").upload()

    assert result.location == "s3://my-bucket/path/file.bin"
    assert result.location.startswith("s3://")


def test_location_uses_endpoint_url_when_set() -> None:
    client = _client()
    target = S3Target(
        bucket="my-bucket",
        key="path/file.bin",
        endpoint="http://localhost:9000/",
        client=client,
    )

    result = RemoteUpload.to(target).body(b"x").upload()

    assert result.location == "http://localhost:9000/my-bucket/path/file.bin"


def _client_error(code: str, status: int) -> ClientError:
    return ClientError(
        {"Error": {"Code": code, "Message": "m"}, "ResponseMetadata": {"HTTPStatusCode": status}},
        "PutObject",
    )


def test_client_error_4xx_maps_to_terminal() -> None:
    client = _client()
    client.put_object.side_effect = _client_error("AccessDenied", 403)
    target = S3Target(bucket="b", key="k", client=client)

    with pytest.raises(TerminalUploadError):
        RemoteUpload.to(target).body(b"x").upload()


def test_client_error_5xx_maps_to_retryable() -> None:
    client = _client()
    client.put_object.side_effect = _client_error("InternalError", 500)
    target = S3Target(bucket="b", key="k", client=client)

    with pytest.raises(RetryableUploadError):
        RemoteUpload.to(target).body(b"x").upload()


def test_botocore_error_maps_to_retryable() -> None:
    client = _client()
    client.put_object.side_effect = EndpointConnectionError(endpoint_url="http://localhost:9000")
    target = S3Target(bucket="b", key="k", client=client)

    with pytest.raises(RetryableUploadError):
        RemoteUpload.to(target).body(b"x").upload()


def test_missing_bucket_raises_value_error() -> None:
    with pytest.raises(ValueError):
        S3Target(bucket="", key="k")


def test_missing_key_raises_value_error() -> None:
    with pytest.raises(ValueError):
        S3Target(bucket="b", key="   ")
