"""Enterprise HTTP :class:`UploadTarget` backed by ``httpx`` (retries/auth/proxy)."""

from __future__ import annotations

import logging
from collections.abc import Iterator, Mapping

import httpx

from ..content import UploadContent
from ..exceptions import RetryableUploadError, TerminalUploadError
from ..result import UploadResult

logger = logging.getLogger(__name__)

_CHUNK_SIZE = 65536


class HttpxTarget:
    """Streaming HTTP(S) upload target backed by ``httpx``.

    The richer twin of the stdlib ``HttpTarget``: on top of a plain ``PUT`` it
    adds transport-level retries, ``Bearer`` / ``Basic`` auth, granular connect
    and response timeouts and an optional forward proxy.

    Status mapping: ``2xx`` -> success; ``5xx`` plus timeouts, transport and
    body-read errors -> :class:`~remote_upload.exceptions.RetryableUploadError`;
    ``3xx`` (redirects are not followed) and ``4xx`` ->
    :class:`~remote_upload.exceptions.TerminalUploadError`.

    Pass an existing :class:`httpx.Client` to reuse a pool / share configuration;
    otherwise one is built per upload from the timeout, retry and proxy settings
    and closed afterwards.
    """

    def __init__(
        self,
        url: str,
        *,
        method: str = "PUT",
        headers: Mapping[str, str] | None = None,
        bearer: str | None = None,
        basic_auth: tuple[str, str] | None = None,
        retries: int = 3,
        connect_timeout: float = 30.0,
        response_timeout: float = 300.0,
        proxy: str | None = None,
        client: httpx.Client | None = None,
    ) -> None:
        self._url = url
        self._method = method
        self._headers = dict(headers) if headers else {}
        self._bearer = bearer
        self._basic_auth = basic_auth
        self._retries = retries
        self._connect_timeout = connect_timeout
        self._response_timeout = response_timeout
        self._proxy = proxy
        self._client = client

    def upload(self, content: UploadContent) -> UploadResult:
        """Stream ``content`` to the configured URL and return the outcome."""
        logger.debug("[HttpxTarget] %s %s", self._method, self._url)

        owns_client = self._client is None
        client = self._client or httpx.Client(
            transport=httpx.HTTPTransport(retries=self._retries),
            timeout=httpx.Timeout(self._response_timeout, connect=self._connect_timeout),
            proxy=self._proxy,
            auth=self._basic_auth,
        )

        headers = dict(self._headers)
        if self._bearer:
            headers["Authorization"] = f"Bearer {self._bearer}"
        if content.content_length is not None:
            headers["Content-Length"] = str(content.content_length)
        if content.content_type is not None:
            headers["Content-Type"] = content.content_type

        def gen() -> Iterator[bytes]:
            while True:
                chunk = content.body.read(_CHUNK_SIZE)
                if not chunk:
                    break
                yield chunk

        try:
            response = client.request(self._method, self._url, headers=headers, content=gen())
            status = response.status_code
            if 200 <= status < 300:
                return UploadResult(
                    key=self._url,
                    location=self._url,
                    etag=response.headers.get("ETag"),
                    content_type=content.content_type,
                )
            if status >= 500:
                raise RetryableUploadError(f"HTTP {status} uploading to {self._url}")
            # 3xx (redirects are not followed) and 4xx are permanent.
            raise TerminalUploadError(f"HTTP {status} uploading to {self._url}")
        except (httpx.TimeoutException, httpx.TransportError) as exc:
            raise RetryableUploadError(f"I/O error uploading to {self._url}") from exc
        except OSError as exc:
            # A read error from the body stream inside gen() escapes httpx
            # unwrapped; map it to retryable to match HttpTarget's semantics.
            raise RetryableUploadError(f"I/O error reading body for {self._url}") from exc
        except httpx.HTTPError as exc:
            raise RetryableUploadError(f"HTTP error uploading to {self._url}") from exc
        finally:
            if owns_client:
                client.close()
