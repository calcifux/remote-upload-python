"""Tests for :class:`AzureBlobTarget` with an injected mock ``BlobClient``.

The Azure SDK is never contacted: a :class:`~unittest.mock.MagicMock` stands in
for the ``BlobClient`` so ``upload_blob`` returns a canned dict and ``url``
exposes the blob endpoint. Error mapping: a 4xx ``HttpResponseError`` ->
terminal, a 5xx (or transport ``ServiceRequestError``) -> retryable.
"""

from __future__ import annotations

import io
from unittest.mock import MagicMock

import pytest
from azure.core.exceptions import HttpResponseError, ServiceRequestError
from azure.storage.blob import BlobClient

from remote_upload import UploadContent
from remote_upload.exceptions import RetryableUploadError, TerminalUploadError
from remote_upload.targets.azure import AzureBlobTarget

_BLOB_URL = "https://acct.blob.core.windows.net/c/b"


def _content(
    data: bytes = b"payload",
    *,
    content_length: int | None = None,
    content_type: str | None = None,
    metadata: dict[str, str] | None = None,
) -> UploadContent:
    return UploadContent(
        body=io.BytesIO(data),
        content_length=content_length,
        content_type=content_type,
        metadata=metadata or {},
    )


def _client() -> MagicMock:
    client = MagicMock(spec=BlobClient)
    client.url = _BLOB_URL
    client.upload_blob.return_value = {"etag": "0xabc", "version_id": "2026"}
    return client


def test_success_uploads_overwrite_and_builds_result() -> None:
    client = _client()
    content = _content()
    target = AzureBlobTarget(container="c", blob="b", client=client)

    result = target.upload(content)

    client.upload_blob.assert_called_once()
    kwargs = client.upload_blob.call_args.kwargs
    assert kwargs["data"] is content.body
    assert kwargs["overwrite"] is True
    # No content_length supplied -> no length kwarg.
    assert "length" not in kwargs

    assert result.key == "b"
    assert result.location == _BLOB_URL
    assert result.etag == "0xabc"
    assert result.version_id == "2026"


def test_content_length_forwarded_as_length_kwarg() -> None:
    client = _client()
    target = AzureBlobTarget(container="c", blob="b", client=client)

    target.upload(_content(content_length=7))

    kwargs = client.upload_blob.call_args.kwargs
    assert kwargs["length"] == 7
    assert kwargs["overwrite"] is True


def test_metadata_and_content_type_forwarded() -> None:
    client = _client()
    content = _content(content_type="application/pdf", metadata={"k": "v"})
    target = AzureBlobTarget(container="c", blob="b", client=client)

    result = target.upload(content)

    kwargs = client.upload_blob.call_args.kwargs
    assert kwargs["metadata"] == {"k": "v"}
    assert kwargs["content_settings"].content_type == "application/pdf"
    assert result.content_type == "application/pdf"


def test_http_403_maps_to_terminal() -> None:
    client = _client()
    exc = HttpResponseError()
    exc.status_code = 403
    client.upload_blob.side_effect = exc
    target = AzureBlobTarget(container="c", blob="b", client=client)

    with pytest.raises(TerminalUploadError):
        target.upload(_content())


def test_http_500_maps_to_retryable() -> None:
    client = _client()
    exc = HttpResponseError()
    exc.status_code = 500
    client.upload_blob.side_effect = exc
    target = AzureBlobTarget(container="c", blob="b", client=client)

    with pytest.raises(RetryableUploadError):
        target.upload(_content())


def test_service_request_error_maps_to_retryable() -> None:
    client = _client()
    client.upload_blob.side_effect = ServiceRequestError("x")
    target = AzureBlobTarget(container="c", blob="b", client=client)

    with pytest.raises(RetryableUploadError):
        target.upload(_content())


def test_missing_container_raises_value_error() -> None:
    with pytest.raises(ValueError):
        AzureBlobTarget(container="", blob="b", client=_client())


def test_missing_blob_raises_value_error() -> None:
    with pytest.raises(ValueError):
        AzureBlobTarget(container="c", blob="", client=_client())


def test_no_auth_source_raises_value_error() -> None:
    with pytest.raises(ValueError):
        AzureBlobTarget(container="c", blob="b")
