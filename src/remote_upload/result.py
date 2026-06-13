"""Outcome of an upload."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta


@dataclass(frozen=True, slots=True)
class UploadResult:
    """Outcome of a :meth:`~remote_upload.request.RemoteUploadRequest.upload` call.

    Couples the numeric transfer stats (bytes, duration, optional checksum)
    computed by the library with the provider-specific identifiers (key,
    location, ETag, version id) returned by the target.

    The target builds it with what it knows; the request enriches a copy (via
    :func:`dataclasses.replace`) with the metered byte count, duration and
    checksum.
    """

    #: Object key / remote path the bytes were written to.
    key: str

    #: Fully-qualified location (URL / URI) when the provider exposes one.
    location: str | None = None

    #: Provider ETag (S3 / Azure) when available.
    etag: str | None = None

    #: Provider version id when versioning is enabled.
    version_id: str | None = None

    #: Total number of bytes streamed to the destination.
    bytes_transferred: int = 0

    #: Wall-clock time spent on the upload.
    duration: timedelta | None = None

    #: Content type stored with the object.
    content_type: str | None = None

    #: Checksum algorithm computed over the body, or ``None`` if none requested.
    checksum_algorithm: str | None = None

    #: Lower-case hex checksum digest, or ``None`` if none requested.
    checksum_hex: str | None = None

    @property
    def bytes_per_second(self) -> int:
        """Effective throughput in bytes/second; ``0`` if duration is zero/None."""
        if self.duration is None:
            return 0
        millis = self.duration / timedelta(milliseconds=1)
        if millis <= 0:
            return 0
        return int(self.bytes_transferred * 1000 / millis)
