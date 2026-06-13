"""Upload target that writes blobs to Azure Blob Storage."""

from __future__ import annotations

import logging
from typing import Any

from azure.core.exceptions import AzureError, HttpResponseError, ServiceRequestError
from azure.storage.blob import BlobClient, ContentSettings

from ..content import UploadContent
from ..exceptions import RetryableUploadError, TerminalUploadError
from ..result import UploadResult

logger = logging.getLogger(__name__)


class AzureBlobTarget:
    """:class:`~remote_upload.target.UploadTarget` for Azure Blob Storage.

    Authenticates one of three ways: a full connection string, an endpoint URL
    plus an optional SAS token, or a pre-built :class:`BlobClient` (handy for
    reuse and tests). Uploads overwrite an existing blob (idempotent re-PUT of
    the same key).
    """

    def __init__(
        self,
        *,
        container: str,
        blob: str,
        connection_string: str | None = None,
        endpoint: str | None = None,
        sas_token: str | None = None,
        client: BlobClient | None = None,
    ) -> None:
        if not container:
            raise ValueError("AzureBlobTarget: container is required")
        if not blob:
            raise ValueError("AzureBlobTarget: blob is required")
        if client is None and not connection_string and not endpoint:
            raise ValueError("AzureBlobTarget: either connection_string, endpoint, or a client must be provided")
        self._container = container
        self._blob = blob
        self._connection_string = connection_string
        self._endpoint = endpoint
        self._sas_token = sas_token
        self._client = client

    def _build_client(self) -> BlobClient:
        """Build a :class:`BlobClient` from the configured connection string / endpoint."""
        if self._connection_string:
            return BlobClient.from_connection_string(
                self._connection_string,
                container_name=self._container,
                blob_name=self._blob,
            )
        # __init__ guarantees endpoint is set when no connection string is given.
        assert self._endpoint is not None
        return BlobClient(
            account_url=self._endpoint,
            container_name=self._container,
            blob_name=self._blob,
            credential=self._sas_token,
        )

    def upload(self, content: UploadContent) -> UploadResult:
        """Stream ``content`` into the blob, overwriting any existing object."""
        logger.debug("[AzureBlobTarget] PUT %s/%s", self._container, self._blob)

        owns_client = self._client is None
        client = self._client or self._build_client()

        kwargs: dict[str, Any] = {"data": content.body, "overwrite": True}
        if content.content_length is not None:
            kwargs["length"] = content.content_length
        if content.content_type:
            kwargs["content_settings"] = ContentSettings(content_type=content.content_type)
        if content.metadata:
            kwargs["metadata"] = dict(content.metadata)

        try:
            result = client.upload_blob(**kwargs)
            return UploadResult(
                key=self._blob,
                location=client.url,
                etag=result.get("etag"),
                version_id=result.get("version_id"),
                content_type=content.content_type,
            )
        except HttpResponseError as exc:
            status = exc.status_code
            msg = f"Azure upload {self._container}/{self._blob} failed (HTTP {status})"
            if status is not None and 400 <= status < 500:
                raise TerminalUploadError(msg) from exc
            raise RetryableUploadError(msg) from exc
        except (ServiceRequestError, AzureError) as exc:
            raise RetryableUploadError(f"Azure upload {self._container}/{self._blob} failed") from exc
        finally:
            # Close only a client we built ourselves; an injected client is the
            # caller's to manage.
            if owns_client:
                client.close()
