"""SFTP upload target backed by paramiko (the ``[sftp]`` extra)."""

from __future__ import annotations

import logging
from types import TracebackType
from typing import Protocol, runtime_checkable

import paramiko

from ..content import UploadContent
from ..exceptions import RetryableUploadError, TerminalUploadError
from ..result import UploadResult

logger = logging.getLogger(__name__)

# Key types tried in order when authenticating with a private key file.
# DSS/DSA is intentionally omitted: it is insecure, deprecated, and removed in
# paramiko 5.x (no more paramiko.DSSKey).
_KEY_TYPES: tuple[type[paramiko.PKey], ...] = (
    paramiko.Ed25519Key,
    paramiko.ECDSAKey,
    paramiko.RSAKey,
)


@runtime_checkable
class SftpSession(Protocol):
    """A connected, authenticated SFTP session exposing a ready client.

    Used as a context manager: ``__exit__`` releases the SFTP client and the
    underlying transport (best-effort). Internal seam that keeps the paramiko
    wiring out of :meth:`SftpTarget.upload`.
    """

    #: Ready paramiko ``SFTPClient``-like object for this session.
    client: paramiko.SFTPClient

    def __enter__(self) -> SftpSession: ...

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None: ...


@runtime_checkable
class SftpConnector(Protocol):
    """Internal seam that connects + authenticates and hands back a session.

    The production implementation (:class:`_ParamikoConnector`) uses paramiko;
    tests inject a fake so :meth:`SftpTarget.upload`'s logic is unit-testable
    without a live server. Implementations should raise
    :class:`~remote_upload.exceptions.TerminalUploadError` on authentication
    failure and :class:`~remote_upload.exceptions.RetryableUploadError` on
    connection failure.
    """

    def connect(self) -> SftpSession:
        """Return a connected, authenticated session."""
        ...


class _ParamikoSession:
    """Owns a paramiko transport + SFTP client and releases both on close."""

    def __init__(self, client: paramiko.SFTPClient, transport: paramiko.Transport) -> None:
        self.client = client
        self._transport = transport

    def __enter__(self) -> _ParamikoSession:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self.close()

    def close(self) -> None:
        """Close the SFTP client then the transport (best-effort)."""
        try:
            self.client.close()
        except Exception:  # noqa: BLE001 -- best-effort cleanup
            logger.debug("[SftpTarget] ignored SFTP client close failure", exc_info=True)
        try:
            self._transport.close()
        except Exception:  # noqa: BLE001 -- best-effort cleanup
            logger.debug("[SftpTarget] ignored transport close failure", exc_info=True)


class _ParamikoConnector:
    """Production :class:`SftpConnector` backed by paramiko.

    Builds a :class:`paramiko.Transport`, starts the client, authenticates with
    a password or a private key file, and opens an ``SFTPClient``. The thin,
    hard-to-unit-test wiring lives here; the testable upload logic stays in
    :class:`SftpTarget` behind the :class:`SftpConnector` seam.
    """

    def __init__(
        self,
        *,
        host: str,
        port: int,
        user: str,
        password: str | None,
        private_key_path: str | None,
        connect_timeout: float,
        auth_timeout: float,
    ) -> None:
        self._host = host
        self._port = port
        self._user = user
        self._password = password
        self._private_key_path = private_key_path
        self._connect_timeout = connect_timeout
        self._auth_timeout = auth_timeout

    def connect(self) -> SftpSession:
        """Connect, authenticate and return a ready :class:`SftpSession`."""
        transport = paramiko.Transport((self._host, self._port))
        transport.auth_timeout = self._auth_timeout
        try:
            transport.start_client(timeout=self._connect_timeout)
            self._authenticate(transport)
            sftp = paramiko.SFTPClient.from_transport(transport)
            if sftp is None:  # pragma: no cover -- paramiko returns None only on a dead transport
                raise paramiko.SSHException("failed to open SFTP channel")
            return _ParamikoSession(sftp, transport)
        except BaseException:
            # Any failure before hand-off (incl. TerminalUploadError from auth):
            # release the transport, then re-raise unchanged for upload() to map.
            transport.close()
            raise

    def _authenticate(self, transport: paramiko.Transport) -> None:
        """Authenticate the transport, mapping auth failure to terminal."""
        try:
            if self._private_key_path is not None:
                transport.auth_publickey(self._user, self._load_key(self._private_key_path))
            else:
                transport.auth_password(self._user, self._password or "")
        except paramiko.AuthenticationException as exc:
            raise TerminalUploadError(f"SFTP authentication failed for {self._user}@{self._host}") from exc

    @staticmethod
    def _load_key(path: str) -> paramiko.PKey:
        """Load a private key from ``path``, trying the supported key types."""
        last_error: Exception | None = None
        for key_type in _KEY_TYPES:
            try:
                return key_type.from_private_key_file(path)
            except paramiko.PasswordRequiredException as exc:
                # An encrypted key without a passphrase is a config error, not transient.
                raise TerminalUploadError(f"SFTP private key {path} is encrypted (passphrase required)") from exc
            except paramiko.SSHException as exc:
                last_error = exc
        raise TerminalUploadError(
            f"SFTP private key {path} could not be loaded as a supported key type"
        ) from last_error


class SftpTarget:
    """:class:`~remote_upload.target.UploadTarget` that writes a file over SFTP.

    Authenticates with a password or a private key file. Authentication failures
    surface as :class:`~remote_upload.exceptions.TerminalUploadError`; connection
    and I/O failures as :class:`~remote_upload.exceptions.RetryableUploadError`.

    The connect/auth wiring lives behind the :class:`SftpConnector` seam
    (:class:`_ParamikoConnector` in production), keeping :meth:`upload`
    unit-testable without a live server.
    """

    def __init__(
        self,
        *,
        host: str,
        user: str,
        path: str,
        port: int = 22,
        password: str | None = None,
        private_key_path: str | None = None,
        connect_timeout: float = 30.0,
        auth_timeout: float = 30.0,
        connector: SftpConnector | None = None,
    ) -> None:
        if not host or not user or not path:
            raise ValueError("SftpTarget: host, user and path are required")
        if password is None and private_key_path is None and connector is None:
            raise ValueError("SftpTarget: either password or private_key_path must be supplied")
        self._host = host
        self._port = port
        self._user = user
        self._path = path
        self._password = password
        self._private_key_path = private_key_path
        self._connect_timeout = connect_timeout
        self._auth_timeout = auth_timeout
        self._connector = connector

    def upload(self, content: UploadContent) -> UploadResult:
        """Stream ``content`` to the remote path over SFTP and return the outcome."""
        logger.debug("[SftpTarget] write sftp://%s@%s:%s%s", self._user, self._host, self._port, self._path)

        connector = self._connector or _ParamikoConnector(
            host=self._host,
            port=self._port,
            user=self._user,
            password=self._password,
            private_key_path=self._private_key_path,
            connect_timeout=self._connect_timeout,
            auth_timeout=self._auth_timeout,
        )

        location = f"sftp://{self._host}:{self._port}{self._path}"
        try:
            with connector.connect() as session:
                # putfo reads sequentially from the file-like, driving metering.
                session.client.putfo(content.body, self._path, file_size=content.content_length or 0)
            return UploadResult(
                key=self._path,
                location=location,
                content_type=content.content_type,
            )
        except TerminalUploadError:
            raise
        except paramiko.AuthenticationException as exc:
            raise TerminalUploadError(f"SFTP authentication failed for {self._user}@{self._host}") from exc
        except (paramiko.SSHException, OSError, EOFError) as exc:
            raise RetryableUploadError(f"SFTP error writing {location}") from exc
