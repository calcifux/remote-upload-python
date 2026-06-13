"""remote-upload: stream local content INTO remote storage through one tiny API.

Write-side twin of ``remote-download``: push bytes from your process into S3 /
MinIO, Azure Blob, GCS, SFTP or an authenticated HTTP endpoint via a single
framework-agnostic facade.

    from remote_upload import RemoteUpload

    result = (
        RemoteUpload.to("https://api.example.com/files/report.pdf")
        .body(data)
        .content_type("application/pdf")
        .upload()
    )

The ``HttpTarget`` backend is pure stdlib and always available. The cloud / SSH
backends need an extra:

    S3Target       -> pip install "remote-upload[s3]"      (boto3)
    AzureBlobTarget-> pip install "remote-upload[azure]"   (azure-storage-blob)
    GcsTarget      -> pip install "remote-upload[gcs]"     (google-cloud-storage)
    SftpTarget     -> pip install "remote-upload[sftp]"    (paramiko)
    HttpxTarget    -> pip install "remote-upload[httpx]"   (httpx; retries/auth/proxy)

They are importable from the package root lazily (``from remote_upload import
S3Target``) or directly (``from remote_upload.targets.s3 import S3Target``).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from .content import UploadContent
from .exceptions import RemoteUploadError, RetryableUploadError, TerminalUploadError
from .facade import RemoteUpload
from .progress import ProgressListener
from .request import RemoteUploadRequest
from .result import UploadResult
from .target import UploadTarget
from .targets.http import HttpTarget

__version__ = "0.1.0"

if TYPE_CHECKING:
    from .targets.azure import AzureBlobTarget
    from .targets.gcs import GcsTarget
    from .targets.httpx_target import HttpxTarget
    from .targets.s3 import S3Target
    from .targets.sftp import SftpTarget

# Optional, extra-gated targets: module path + the extra that ships their dep.
_LAZY: dict[str, tuple[str, str]] = {
    "S3Target": (".targets.s3", "s3"),
    "AzureBlobTarget": (".targets.azure", "azure"),
    "GcsTarget": (".targets.gcs", "gcs"),
    "SftpTarget": (".targets.sftp", "sftp"),
    "HttpxTarget": (".targets.httpx_target", "httpx"),
}

__all__ = [
    "RemoteUpload",
    "RemoteUploadRequest",
    "UploadTarget",
    "UploadContent",
    "UploadResult",
    "ProgressListener",
    "RemoteUploadError",
    "RetryableUploadError",
    "TerminalUploadError",
    "HttpTarget",
    "S3Target",
    "AzureBlobTarget",
    "GcsTarget",
    "SftpTarget",
    "HttpxTarget",
    "__version__",
]


def __getattr__(name: str) -> object:
    """Lazily import the extra-gated targets, with a helpful error if missing."""
    if name in _LAZY:
        import importlib

        module_path, extra = _LAZY[name]
        try:
            module = importlib.import_module(module_path, __name__)
        except ImportError as exc:
            raise ImportError(
                f'{name} requires an optional dependency. Install it with: pip install "remote-upload[{extra}]"'
            ) from exc
        return getattr(module, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
