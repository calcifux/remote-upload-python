"""FastAPI / Starlette adapter: push an ``UploadFile`` into an upload target.

Requires the ``[fastapi]`` extra. Use inside a path operation::

    from remote_upload import AzureBlobTarget
    from remote_upload.integrations.fastapi import upload

    @app.post("/uploads")
    def create(file: UploadFile):
        target = AzureBlobTarget(container="c", blob=f"{uuid4()}-{file.filename}", connection_string=CONN)
        result = upload(target, file)
        return {"key": result.key, "bytes": result.bytes_transferred, "etag": result.etag}

Use a synchronous ``def`` path operation so the blocking transfer runs in the
threadpool instead of the event loop.
"""

from __future__ import annotations

from fastapi import UploadFile

from ..result import UploadResult
from ..target import UploadTarget
from ._base import upload as _upload


def upload(target: UploadTarget, file: UploadFile) -> UploadResult:
    """Stream a FastAPI ``UploadFile`` into ``target`` (carries type + filename)."""
    return _upload(
        target,
        stream=file.file,
        length=file.size,
        content_type=file.content_type,
        filename=file.filename,
    )
