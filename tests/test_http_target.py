"""Tests for :class:`HttpTarget` against a real local ``http.server``.

Mirrors the Java ``HttpTargetTest``: a background ``HTTPServer`` with a custom
``do_PUT`` handler captures what the target sent and replies with status codes
that exercise the success / terminal / retryable mappings. No real network.
"""

from __future__ import annotations

import io
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any

import pytest

from remote_upload import UploadContent
from remote_upload.exceptions import RetryableUploadError, TerminalUploadError
from remote_upload.targets.http import HttpTarget

#: Shared structure the handler fills with the details of the last PUT request.
RECEIVED: dict[str, Any] = {}


class _Handler(BaseHTTPRequestHandler):
    """Routes PUTs by path to drive each error-mapping branch."""

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002 - stdlib signature
        # Silence the default stderr access log during tests.
        return

    def do_PUT(self) -> None:  # noqa: N802 - stdlib handler name
        length = int(self.headers.get("Content-Length", "0") or "0")
        body = self.rfile.read(length) if length else b""

        RECEIVED.clear()
        RECEIVED["path"] = self.path
        RECEIVED["body"] = body
        RECEIVED["headers"] = {k: v for k, v in self.headers.items()}

        if self.path.endswith("/forbidden"):
            self.send_response(403)
            self.end_headers()
            return
        if self.path.endswith("/unavailable"):
            self.send_response(503)
            self.end_headers()
            return

        self.send_response(200)
        self.send_header("ETag", '"abc123"')
        self.end_headers()


@pytest.fixture()
def server() -> Any:
    """Run a throwaway HTTP server on an ephemeral port for one test."""
    httpd = HTTPServer(("127.0.0.1", 0), _Handler)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    RECEIVED.clear()
    try:
        host, port = httpd.server_address[0], httpd.server_address[1]
        yield f"http://{host}:{port}"
    finally:
        httpd.shutdown()
        httpd.server_close()
        thread.join(timeout=5)


def _content(data: bytes = b"payload", content_type: str | None = None) -> UploadContent:
    return UploadContent(body=io.BytesIO(data), content_length=len(data), content_type=content_type)


def test_success_sets_etag_key_and_sends_content_type(server: str) -> None:
    url = f"{server}/bucket/report.pdf"
    target = HttpTarget(url)

    result = target.upload(_content(content_type="application/pdf"))

    assert result.etag is not None
    assert "abc123" in result.etag
    assert result.key.endswith("/bucket/report.pdf")
    assert RECEIVED["headers"]["Content-Type"] == "application/pdf"
    assert RECEIVED["body"] == b"payload"


def test_forbidden_maps_to_terminal(server: str) -> None:
    target = HttpTarget(f"{server}/forbidden")

    with pytest.raises(TerminalUploadError):
        target.upload(_content())


def test_unavailable_maps_to_retryable(server: str) -> None:
    target = HttpTarget(f"{server}/unavailable")

    with pytest.raises(RetryableUploadError):
        target.upload(_content())


def test_connection_refused_maps_to_retryable() -> None:
    # Port 1 is privileged and unbound: the connect attempt fails outright.
    target = HttpTarget("http://localhost:1/up")

    with pytest.raises(RetryableUploadError):
        target.upload(_content())


def test_bearer_and_custom_header_are_sent(server: str) -> None:
    target = HttpTarget(
        f"{server}/secure/object",
        bearer="tok",
        headers={"X-Foo": "bar"},
    )

    target.upload(_content())

    assert RECEIVED["headers"]["Authorization"] == "Bearer tok"
    assert RECEIVED["headers"]["X-Foo"] == "bar"


def test_blank_url_raises_value_error() -> None:
    with pytest.raises(ValueError):
        HttpTarget(" ")
