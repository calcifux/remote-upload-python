""":class:`UploadTarget` that writes objects to Google Cloud Storage."""

from __future__ import annotations

import logging
from typing import Any

from google.api_core import exceptions as gcs_exceptions
from google.cloud import storage
from google.oauth2 import service_account

from ..content import UploadContent
from ..exceptions import RetryableUploadError, TerminalUploadError
from ..result import UploadResult

logger = logging.getLogger(__name__)


class GcsTarget:
    """:class:`~remote_upload.target.UploadTarget` backed by Google Cloud Storage.

    Credentials resolve in this order:

    #. an explicit ``credentials`` object;
    #. a service-account JSON file via ``credentials_path`` (an optional
       ``file:`` prefix is stripped);
    #. Application Default Credentials (env var, ``gcloud``, metadata server).

    For tests / reuse, supply a pre-built ``client`` -- an injected client is
    never closed by this target (the caller owns its lifecycle).
    """

    def __init__(
        self,
        *,
        bucket: str,
        object_name: str,
        project_id: str | None = None,
        credentials_path: str | None = None,
        credentials: object | None = None,
        client: object | None = None,
    ) -> None:
        if not bucket or not object_name:
            raise ValueError("GcsTarget: bucket and object_name are required")
        self._bucket = bucket
        self._object_name = object_name
        self._client: Any
        if client is not None:
            self._client = client
        else:
            self._client = self._build_client(project_id, credentials_path, credentials)

    @staticmethod
    def _build_client(
        project_id: str | None,
        credentials_path: str | None,
        credentials: object | None,
    ) -> Any:
        """Resolve credentials and build a :class:`storage.Client`."""
        creds: Any
        if credentials is not None:
            creds = credentials
        elif credentials_path:
            path = credentials_path
            if path.startswith("file:"):
                path = path[len("file:") :]
            creds = service_account.Credentials.from_service_account_file(path)  # type: ignore[no-untyped-call]
        else:
            creds = None
        return storage.Client(project=project_id, credentials=creds)

    def upload(self, content: UploadContent) -> UploadResult:
        """Stream ``content`` into the GCS object and return the outcome."""
        logger.debug("[GcsTarget] PUT gs://%s/%s", self._bucket, self._object_name)

        blob = self._client.bucket(self._bucket).blob(self._object_name)
        if content.content_type:
            blob.content_type = content.content_type
        if content.metadata:
            blob.metadata = dict(content.metadata)

        try:
            blob.upload_from_file(
                content.body,
                size=content.content_length,
                content_type=content.content_type,
            )
        except gcs_exceptions.GoogleAPICallError as exc:
            code = exc.code
            msg = f"GCS upload gs://{self._bucket}/{self._object_name} failed (code {code})"
            if code in (408, 429):
                raise RetryableUploadError(msg) from exc
            if code and 400 <= code < 500:
                raise TerminalUploadError(msg) from exc
            raise RetryableUploadError(msg) from exc
        except (gcs_exceptions.RetryError, gcs_exceptions.GoogleAPIError) as exc:
            msg = f"GCS upload gs://{self._bucket}/{self._object_name} failed"
            raise RetryableUploadError(msg) from exc

        version_id = str(blob.generation) if blob.generation is not None else None
        return UploadResult(
            key=self._object_name,
            location=f"gs://{self._bucket}/{self._object_name}",
            etag=blob.etag,
            version_id=version_id,
            content_type=content.content_type,
        )
