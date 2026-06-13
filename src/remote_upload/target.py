"""The upload port: a destination that can receive a stream of bytes."""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from .content import UploadContent
from .result import UploadResult


@runtime_checkable
class UploadTarget(Protocol):
    """Universal abstraction for any remote destination that receives bytes.

    Each backend (HTTP, S3, Azure, GCS, SFTP) supplies its own
    implementation; consumers push bytes through the same API regardless of
    where they land. Custom destinations only need a single ``upload`` method.

    Implementations consume :attr:`UploadContent.body` but do **not** own its
    lifecycle -- the caller (the request) opens and closes the body stream.

    Implementations should translate provider failures into
    :class:`~remote_upload.exceptions.RetryableUploadError` (transient) or
    :class:`~remote_upload.exceptions.TerminalUploadError` (permanent) so callers
    can decide whether to retry.
    """

    def upload(self, content: UploadContent) -> UploadResult:
        """Stream ``content`` into the destination and return the outcome."""
        ...
