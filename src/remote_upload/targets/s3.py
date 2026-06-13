"""An :class:`~remote_upload.target.UploadTarget` backed by Amazon S3 (boto3)."""

from __future__ import annotations

import logging
from typing import Any

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

from ..content import UploadContent
from ..exceptions import RetryableUploadError, TerminalUploadError
from ..result import UploadResult

logger = logging.getLogger(__name__)


class S3Target:
    """Writes a single object to Amazon S3 (or any S3-compatible service).

    Works against AWS S3 and S3-compatible backends (MinIO, Ceph, LocalStack,
    the GCS XML API) via the boto3 ``put_object`` call.

    Credentials resolve as follows:

    * static ``access_key`` / ``secret_key`` when both are supplied;
    * otherwise the default boto3 credential chain (env vars,
      ``~/.aws/credentials``, instance / container IAM roles).

    Set ``endpoint`` for S3-compatible services. Path-style addressing is then
    enabled automatically (virtual-host ``bucket.localhost`` resolution fails
    against most such services); override with ``path_style`` if needed.

    **Client lifecycle:** by default a fresh client is built per upload and
    closed afterwards. Inject a shared ``client`` for high throughput -- this
    target then reuses it and never closes it (the caller owns its lifecycle).

    **Buffering tradeoff:** the body is read fully into memory before the PUT.
    The S3 single-PUT API needs the exact length up front, and reading the body
    here is what drives the wrapping metering / checksum stream. This is fine
    for the small-to-medium payloads this library targets but is *not* suitable
    for arbitrarily large objects (no multipart upload).
    """

    def __init__(
        self,
        *,
        bucket: str,
        key: str,
        region: str = "us-east-1",
        endpoint: str | None = None,
        path_style: bool | None = None,
        access_key: str | None = None,
        secret_key: str | None = None,
        client: object | None = None,
    ) -> None:
        if not bucket or not bucket.strip():
            raise ValueError("S3Target: bucket is required")
        if not key or not key.strip():
            raise ValueError("S3Target: key is required")
        self._bucket = bucket
        self._key = key
        self._region = region
        self._endpoint = endpoint
        self._path_style = path_style if path_style is not None else (endpoint is not None)
        self._access_key = access_key
        self._secret_key = secret_key
        self._client = client

    def upload(self, content: UploadContent) -> UploadResult:
        """PUT ``content`` to ``s3://bucket/key`` and return the outcome."""
        logger.debug("[S3Target] PUT s3://%s/%s endpoint=%s", self._bucket, self._key, self._endpoint)

        owns_client = self._client is None
        s3: Any = self._client if self._client is not None else self._build_client()
        try:
            data = content.body.read()
            kwargs: dict[str, Any] = {"Bucket": self._bucket, "Key": self._key, "Body": data}
            if content.content_type:
                kwargs["ContentType"] = content.content_type
            if content.metadata:
                kwargs["Metadata"] = dict(content.metadata)

            resp = s3.put_object(**kwargs)

            etag = (resp.get("ETag") or "").strip('"') or None
            return UploadResult(
                key=self._key,
                location=self._location_of(),
                etag=etag,
                version_id=resp.get("VersionId"),
                content_type=content.content_type,
            )
        except ClientError as exc:
            status = exc.response.get("ResponseMetadata", {}).get("HTTPStatusCode")
            msg = f"S3 PUT {self._bucket}/{self._key} failed (HTTP {status})"
            if status and 400 <= status < 500:
                raise TerminalUploadError(msg) from exc
            raise RetryableUploadError(msg) from exc
        except BotoCoreError as exc:
            # Network / SDK-side failure (connection, DNS, timeout) -- worth retrying.
            raise RetryableUploadError(f"S3 PUT {self._bucket}/{self._key} network failure") from exc
        finally:
            if owns_client and hasattr(s3, "close"):
                s3.close()

    def _build_client(self) -> Any:
        kwargs: dict[str, Any] = {"region_name": self._region, "endpoint_url": self._endpoint}
        if self._access_key and self._secret_key:
            kwargs["aws_access_key_id"] = self._access_key
            kwargs["aws_secret_access_key"] = self._secret_key
        if self._path_style:
            kwargs["config"] = Config(s3={"addressing_style": "path"})
        return boto3.client("s3", **kwargs)

    def _location_of(self) -> str:
        if self._endpoint:
            return self._endpoint.rstrip("/") + "/" + self._bucket + "/" + self._key
        return "s3://" + self._bucket + "/" + self._key
