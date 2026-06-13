"""Tests for :class:`remote_upload.targets.httpx_target.HttpxTarget`."""

from __future__ import annotations

import io

import httpx
import pytest

from remote_upload.content import UploadContent
from remote_upload.exceptions import RetryableUploadError, TerminalUploadError
from remote_upload.targets.httpx_target import HttpxTarget

URL = "https://api.example.com/files/report.bin"


def _client(handler) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(handler))


def _content(data: bytes, **kwargs) -> UploadContent:
    return UploadContent(body=io.BytesIO(data), **kwargs)


def test_success_sets_etag_and_key_and_sends_body() -> None:
    captured: dict[str, bytes] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["body"] = request.content
        return httpx.Response(200, headers={"ETag": "abc123"})

    target = HttpxTarget(URL, client=_client(handler))
    result = target.upload(_content(b"the-uploaded-bytes"))

    assert result.etag == "abc123"
    assert result.key == URL
    assert result.location == URL
    assert captured["body"] == b"the-uploaded-bytes"


def test_404_is_terminal() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(404)

    target = HttpxTarget(URL, client=_client(handler))
    with pytest.raises(TerminalUploadError):
        target.upload(_content(b"x"))


def test_502_is_retryable() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(502)

    target = HttpxTarget(URL, client=_client(handler))
    with pytest.raises(RetryableUploadError):
        target.upload(_content(b"x"))


def test_bearer_token_forwarded_as_authorization_header() -> None:
    captured: dict[str, str | None] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["auth"] = request.headers.get("Authorization")
        return httpx.Response(200)

    target = HttpxTarget(URL, bearer="tok", client=_client(handler))
    target.upload(_content(b"x"))

    assert captured["auth"] == "Bearer tok"
