"""Django adapter: push an ``UploadedFile`` into an upload target.

Requires the ``[django]`` extra. Use inside a view::

    from remote_upload import AzureBlobTarget
    from remote_upload.integrations.django import upload

    def create(request):
        file = request.FILES["file"]
        target = AzureBlobTarget(container="c", blob=file.name, connection_string=CONN)
        result = upload(target, file)
        return JsonResponse({"key": result.key, "bytes": result.bytes_transferred})
"""

from __future__ import annotations

from django.core.files.uploadedfile import UploadedFile

from ..result import UploadResult
from ..target import UploadTarget
from ._base import upload as _upload


def upload(target: UploadTarget, file: UploadedFile) -> UploadResult:
    """Stream a Django ``UploadedFile`` (``request.FILES[...]``) into ``target``."""
    return _upload(
        target,
        stream=file.file,
        length=file.size,
        content_type=file.content_type,
        filename=file.name,
    )
