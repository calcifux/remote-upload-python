"""Stream decorator that instruments the body as the target reads it."""

from __future__ import annotations

import hashlib
import io
from typing import IO

from .progress import ProgressListener


def _new_digest(algorithm: str) -> hashlib._Hash:
    """Build a hashlib digest, tolerating Java-style names like ``"SHA-256"``.

    Tries the name verbatim first, then a normalized form (lower-cased, dashes
    removed) so both ``"sha256"`` and ``"SHA-256"`` work.

    :raises ValueError: if the algorithm is not supported by hashlib.
    """
    try:
        return hashlib.new(algorithm)
    except ValueError:
        normalized = algorithm.lower().replace("-", "")
        try:
            return hashlib.new(normalized)
        except ValueError as exc:
            raise ValueError(f"Unsupported digest algorithm: {algorithm!r}") from exc


class MeteredReader(io.RawIOBase):
    """A read-only stream wrapper that instruments the body as it is consumed.

    Counts bytes, optionally computes a digest, and fires a
    :data:`~remote_upload.progress.ProgressListener` -- all driven by the target
    SDK pulling bytes (uploads are reader-driven, so we instrument the stream the
    SDK reads rather than running our own copy loop).

    Closing this reader closes the wrapped stream (the request opens it inside a
    ``with`` block). Targets read but must not close it.
    """

    def __init__(
        self,
        raw: IO[bytes],
        total: int | None = None,
        listener: ProgressListener | None = None,
        digest_algorithm: str | None = None,
    ) -> None:
        super().__init__()
        self._raw = raw
        self._total = total
        self._listener = listener
        self._digest = _new_digest(digest_algorithm) if digest_algorithm else None
        self._count = 0

    def readable(self) -> bool:
        return True

    def readinto(self, b: bytearray | memoryview) -> int:  # type: ignore[override]
        view = memoryview(b)
        chunk = self._raw.read(len(view))
        if not chunk:
            return 0
        n = len(chunk)
        view[:n] = chunk
        self._count += n
        if self._digest is not None:
            self._digest.update(chunk)
        # Mirror the Java contract: fire progress on bulk reads only, never on
        # single-byte reads (a 1-byte buffer) -- those would be far too chatty.
        if self._listener is not None and len(view) > 1:
            self._listener(self._count, self._total)
        return n

    @property
    def bytes_transferred(self) -> int:
        """Total bytes read through this stream so far."""
        return self._count

    @property
    def checksum_hex(self) -> str | None:
        """Lower-case hex digest, or ``None`` if no algorithm was set."""
        return self._digest.hexdigest() if self._digest is not None else None

    def close(self) -> None:
        if self.closed:
            return
        try:
            self._raw.close()
        finally:
            super().close()
