"""Public, framework-agnostic entry point of the library."""

from __future__ import annotations

from .request import RemoteUploadRequest
from .target import UploadTarget


class RemoteUpload:
    """Entry point: start a fluent upload request.

    ::

        # 1. Plain HTTP PUT to a URL
        RemoteUpload.to("https://api.example.com/files/report.pdf") \\
            .body(data).content_type("application/pdf").upload()

        # 2. Cloud storage target (S3 / MinIO, Azure, GCS, ...)
        target = S3Target(bucket="my-bucket", key="tenant/123/photo.jpg",
                          endpoint="http://localhost:9000",
                          access_key=ak, secret_key=sk)
        result = RemoteUpload.to(target).body(data).content_type("image/jpeg").upload()
    """

    @staticmethod
    def to(target: UploadTarget | str) -> RemoteUploadRequest:
        """Start a request against a target, or a URL for a plain HTTP PUT.

        A ``str`` is treated as an absolute HTTP/HTTPS URL and wrapped in a
        default :class:`~remote_upload.targets.http.HttpTarget` (PUT, no auth).
        Any other object is used directly as the :class:`UploadTarget`.
        """
        if isinstance(target, str):
            from .targets.http import HttpTarget

            return RemoteUploadRequest(HttpTarget(target))
        return RemoteUploadRequest(target)
