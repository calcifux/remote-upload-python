"""Flask adapter: push a werkzeug ``FileStorage`` into an upload target.

Requires the ``[flask]`` extra. Use inside a view::

    from remote_upload import AzureBlobTarget
    from remote_upload.integrations.flask import upload

    @app.post("/uploads")
    def create():
        file = request.files["file"]
        target = AzureBlobTarget(container="c", blob=file.filename, connection_string=CONN)
        result = upload(target, file)
        return {"key": result.key, "bytes": result.bytes_transferred}
"""

from __future__ import annotations

from werkzeug.datastructures import FileStorage

from ..result import UploadResult
from ..target import UploadTarget
from ._base import upload as _upload


def upload(target: UploadTarget, file: FileStorage) -> UploadResult:
    """Stream a Flask/werkzeug ``FileStorage`` (``request.files[...]``) into ``target``."""
    return _upload(
        target,
        stream=file.stream,
        length=file.content_length or None,
        content_type=file.mimetype,
        filename=file.filename,
    )
