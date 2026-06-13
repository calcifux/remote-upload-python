"""Progress callback type."""

from __future__ import annotations

from collections.abc import Callable

#: Callback invoked as the body is streamed into the destination.
#:
#: Receives ``(bytes_transferred, total_bytes)`` where ``total_bytes`` is
#: ``None`` when the caller did not supply a content length (chunked uploads,
#: unknown-length streams)::
#:
#:     def on_progress(sent: int, total: int | None) -> None:
#:         pct = (sent * 100 // total) if total else -1
#:         print(f"uploaded {sent} / {total} bytes ({pct}%)")
#:
#:     RemoteUpload.to(target).body(data).on_progress(on_progress).upload()
ProgressListener = Callable[[int, "int | None"], None]
