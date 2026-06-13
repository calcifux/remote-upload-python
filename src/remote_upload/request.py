"""Fluent request that wraps a target and pushes a body into it."""

from __future__ import annotations

import io
import mimetypes
import os
import time
from collections.abc import Mapping
from dataclasses import replace
from datetime import timedelta
from typing import IO, cast

from .content import UploadContent
from .metered import MeteredReader
from .progress import ProgressListener
from .result import UploadResult
from .target import UploadTarget


class RemoteUploadRequest:
    """Fluent request that wraps an :class:`UploadTarget` and pushes a body into it.

    Supply the body with :meth:`body` / :meth:`body_file`, decorate it with
    content type / filename / metadata / progress / checksum, then call
    :meth:`upload`.

    :meth:`upload` consumes and **closes** the body stream. Build a new request
    per upload -- instances are not reusable.
    """

    def __init__(self, target: UploadTarget) -> None:
        self._target = target
        self._body: IO[bytes] | None = None
        self._content_length: int | None = None
        self._content_type: str | None = None
        self._filename: str | None = None
        self._metadata: dict[str, str] = {}
        self._progress_listener: ProgressListener | None = None
        self._checksum_algorithm: str | None = None

    def body(
        self,
        data: bytes | bytearray | memoryview | IO[bytes],
        length: int | None = None,
    ) -> RemoteUploadRequest:
        """Set the body from raw bytes or an open binary stream.

        * ``bytes`` / ``bytearray`` / ``memoryview`` -- the content length is
          exact and ``length`` is ignored.
        * a binary stream (anything with ``.read``) -- pass ``length`` when the
          size is known (preferred: cloud targets like S3 need it); omit it for
          chunked / unknown-length uploads.
        """
        if isinstance(data, (bytes, bytearray, memoryview)):
            raw = bytes(data)
            self._body = io.BytesIO(raw)
            self._content_length = len(raw)
        elif hasattr(data, "read"):
            self._body = data
            self._content_length = length
        else:
            raise TypeError(
                f"body() expects bytes or a binary stream; got {type(data).__name__}. For a file path use body_file()."
            )
        return self

    def body_file(self, path: str | os.PathLike[str]) -> RemoteUploadRequest:
        """Set the body from a file on disk.

        Infers the content length, and (unless already set) the filename and
        content type.
        """
        self._body = open(path, "rb")  # noqa: SIM115 -- closed by upload()
        self._content_length = os.path.getsize(path)
        if self._filename is None:
            self._filename = os.path.basename(os.fspath(path))
        if self._content_type is None:
            self._content_type = mimetypes.guess_type(os.fspath(path))[0]
        return self

    def content_type(self, content_type: str | None) -> RemoteUploadRequest:
        """Set the MIME type stored with the object."""
        self._content_type = content_type
        return self

    def filename(self, filename: str | None) -> RemoteUploadRequest:
        """Set the suggested filename / object key tail."""
        self._filename = filename
        return self

    def metadata(self, metadata: Mapping[str, str] | None) -> RemoteUploadRequest:
        """Replace the user metadata with a copy of ``metadata`` (``None`` clears)."""
        self._metadata = dict(metadata) if metadata else {}
        return self

    def add_metadata(self, key: str, value: str) -> RemoteUploadRequest:
        """Add a single metadata entry."""
        self._metadata[key] = value
        return self

    def on_progress(self, listener: ProgressListener | None) -> RemoteUploadRequest:
        """Register a progress callback fired as the destination reads the body."""
        self._progress_listener = listener
        return self

    def checksum(self, algorithm: str | None) -> RemoteUploadRequest:
        """Compute a checksum of the streamed bytes, exposed in the result.

        Common values: ``"md5"``, ``"sha256"`` (Java-style ``"SHA-256"`` also
        works). Pass ``None`` to disable.
        """
        self._checksum_algorithm = algorithm
        return self

    def upload(self) -> UploadResult:
        """Stream the body into the target and return the enriched result.

        :raises ValueError: if no body was supplied.
        """
        if self._body is None:
            raise ValueError("body is required; call body(...) before upload()")

        start = time.perf_counter()
        with MeteredReader(
            self._body,
            self._content_length,
            self._progress_listener,
            self._checksum_algorithm,
        ) as metered:
            content = UploadContent(
                # MeteredReader is a readable binary stream; cast to the IO[bytes]
                # contract (io.RawIOBase is not nominally IO[bytes] for mypy).
                body=cast("IO[bytes]", metered),
                content_length=self._content_length,
                content_type=self._content_type,
                filename=self._filename,
                metadata=dict(self._metadata),
            )
            provider_result = self._target.upload(content)
            elapsed = timedelta(seconds=time.perf_counter() - start)
            return replace(
                provider_result,
                bytes_transferred=metered.bytes_transferred,
                duration=elapsed,
                checksum_algorithm=self._checksum_algorithm,
                checksum_hex=metered.checksum_hex,
            )
