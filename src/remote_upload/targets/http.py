"""Pure-stdlib HTTP/HTTPS upload target built on :mod:`http.client`."""

from __future__ import annotations

import http.client
import logging
from collections.abc import Mapping
from urllib.parse import urlsplit

from ..content import UploadContent
from ..exceptions import RetryableUploadError, TerminalUploadError
from ..result import UploadResult

logger = logging.getLogger(__name__)


class HttpTarget:
    """:class:`~remote_upload.target.UploadTarget` that PUTs (or POSTs) a body to a URL.

    Uses only the standard library (:mod:`http.client`) -- no third-party
    dependencies. The body is sent length-prefixed when
    :attr:`UploadContent.content_length` is known, otherwise with chunked
    transfer encoding. For retries / auth schemes / proxies use ``HttpxTarget``.

    Status mapping: 2xx -> success; 5xx and network I/O ->
    :class:`~remote_upload.exceptions.RetryableUploadError`; 3xx (redirects are
    not followed) and 4xx -> :class:`~remote_upload.exceptions.TerminalUploadError`.

    Note: :mod:`http.client` uses a single socket timeout, so ``connect_timeout``
    and ``request_timeout`` are both accepted (for symmetry with ``HttpxTarget``)
    but ``request_timeout`` is the operative bound applied to the connection.
    """

    def __init__(
        self,
        url: str,
        *,
        method: str = "PUT",
        headers: Mapping[str, str] | None = None,
        bearer: str | None = None,
        connect_timeout: float = 10.0,
        request_timeout: float = 60.0,
    ) -> None:
        if not url or not url.strip():
            raise ValueError("HttpTarget: url is required")
        self._url = url
        self._method = method
        self._headers = dict(headers) if headers else {}
        self._bearer = bearer
        self._connect_timeout = connect_timeout
        self._request_timeout = request_timeout

    def upload(self, content: UploadContent) -> UploadResult:
        """Stream ``content`` to the configured URL and return the outcome."""
        logger.debug("[HttpTarget] %s %s", self._method, self._url)

        parts = urlsplit(self._url)
        host = parts.hostname or ""
        path = parts.path or "/"
        if parts.query:
            path = f"{path}?{parts.query}"

        if parts.scheme == "https":
            conn: http.client.HTTPConnection = http.client.HTTPSConnection(
                host, parts.port, timeout=self._request_timeout
            )
        else:
            conn = http.client.HTTPConnection(host, parts.port, timeout=self._request_timeout)

        headers: dict[str, str] = {}
        if content.content_type is not None:
            headers["Content-Type"] = content.content_type
        if self._bearer is not None:
            headers["Authorization"] = f"Bearer {self._bearer}"
        headers.update(self._headers)

        try:
            if content.content_length is not None:
                headers["Content-Length"] = str(content.content_length)
                conn.request(self._method, path, body=content.body, headers=headers, encode_chunked=False)
            else:
                conn.request(self._method, path, body=content.body, headers=headers, encode_chunked=True)

            response = conn.getresponse()
            status = response.status
            etag = response.getheader("ETag")
            response.read()

            if 200 <= status < 300:
                return UploadResult(
                    key=self._url,
                    location=self._url,
                    etag=etag,
                    content_type=content.content_type,
                )
            if status >= 500:
                raise RetryableUploadError(f"HTTP {status} uploading to {self._url}")
            # 3xx (http.client does not follow redirects) and 4xx are permanent:
            # retrying the same PUT to the same URL will not change the outcome.
            raise TerminalUploadError(f"HTTP {status} uploading to {self._url}")
        except (OSError, http.client.HTTPException) as exc:
            raise RetryableUploadError(f"I/O error uploading to {self._url}") from exc
        finally:
            conn.close()
