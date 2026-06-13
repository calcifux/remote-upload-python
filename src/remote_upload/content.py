"""The payload handed to an :class:`~remote_upload.target.UploadTarget`."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import IO


@dataclass(frozen=True, slots=True)
class UploadContent:
    """The body stream plus the metadata a destination may persist.

    Built by :class:`~remote_upload.request.RemoteUploadRequest` and handed to a
    target's ``upload``. The ``body`` is owned by the caller (the request), which
    wraps it for metering / checksum and closes it after the upload -- targets
    read it but must **not** close it.
    """

    #: Live body to stream into the destination. Read by the target, closed by
    #: the caller.
    body: IO[bytes]

    #: Content length in bytes, or ``None`` when unknown. Some targets (S3 single
    #: PUT) need it; others (chunked HTTP) can stream without it.
    content_length: int | None = None

    #: MIME type to store with the object, or ``None``.
    content_type: str | None = None

    #: Suggested filename / object key tail, or ``None``.
    filename: str | None = None

    #: Arbitrary user metadata to attach to the object. Never ``None`` -- an
    #: empty mapping when none was supplied.
    metadata: Mapping[str, str] = field(default_factory=dict)
