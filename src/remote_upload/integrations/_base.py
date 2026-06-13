"""Framework-neutral helper that streams a received upload into a target.

No web framework is imported here. :func:`upload` takes the raw pieces every
framework's upload object exposes (a binary stream plus optional length /
content type / filename) and drives the core :class:`~remote_upload.facade.RemoteUpload`
request. The per-framework adapters just extract those pieces and call this.
"""

from __future__ import annotations

from typing import IO

from ..facade import RemoteUpload
from ..result import UploadResult
from ..target import UploadTarget


def upload(
    target: UploadTarget,
    *,
    stream: IO[bytes],
    length: int | None = None,
    content_type: str | None = None,
    filename: str | None = None,
) -> UploadResult:
    """Stream ``stream`` into ``target``, carrying the optional metadata.

    ``length`` is forwarded as the content length (cloud targets like S3 need
    it); pass ``None`` when unknown. ``content_type`` / ``filename`` are attached
    only when truthy.
    """
    request = RemoteUpload.to(target).body(stream, length=length)
    if content_type:
        request = request.content_type(content_type)
    if filename:
        request = request.filename(filename)
    return request.upload()
