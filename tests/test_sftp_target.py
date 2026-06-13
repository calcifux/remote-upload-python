"""Tests for :class:`SftpTarget` with a fake ``SftpConnector`` / session.

paramiko is never asked to open a real connection: a fake
:class:`SftpConnector` returns a fake :class:`SftpSession` (a context manager
whose ``.client`` is a :class:`~unittest.mock.MagicMock`) injected via
``connector=``. Error mapping mirrors the source: ``connect()`` raising terminal
propagates; ``putfo`` raising :class:`paramiko.SSHException` or :class:`OSError`
-> retryable. Constructor validation: missing host/user/path -> ``ValueError``;
no password, no private key and no connector -> ``ValueError``.
"""

from __future__ import annotations

from types import TracebackType
from unittest.mock import MagicMock

import paramiko
import pytest

from remote_upload import RemoteUpload
from remote_upload.exceptions import RetryableUploadError, TerminalUploadError
from remote_upload.targets.sftp import SftpTarget

_PATH = "/incoming/report.pdf"


class _FakeSession:
    """Fake :class:`SftpSession`: a context manager exposing a mock client."""

    def __init__(self, client: MagicMock) -> None:
        self.client = client
        self.exited = False

    def __enter__(self) -> _FakeSession:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self.exited = True


class _FakeConnector:
    """Fake :class:`SftpConnector` that hands back a prepared session."""

    def __init__(self, session: _FakeSession) -> None:
        self._session = session
        self.connect_calls = 0

    def connect(self) -> _FakeSession:
        self.connect_calls += 1
        return self._session


class _RaisingConnector:
    """Fake :class:`SftpConnector` whose :meth:`connect` raises."""

    def __init__(self, error: BaseException) -> None:
        self._error = error

    def connect(self) -> _FakeSession:
        raise self._error


def _target(connector: object) -> SftpTarget:
    return SftpTarget(host="sftp.example.com", user="alice", path=_PATH, connector=connector)


def test_success_calls_putfo_with_body_and_path() -> None:
    client = MagicMock(spec=paramiko.SFTPClient)
    session = _FakeSession(client)
    connector = _FakeConnector(session)

    # Capture what putfo received while the body is still open: upload() closes
    # the metered body once the target returns, so read it inside the call.
    seen: dict[str, object] = {}

    def _capture(fileobj: object, remotepath: str, *args: object, **kwargs: object) -> None:
        seen["body"] = fileobj.read()  # type: ignore[attr-defined]
        seen["path"] = remotepath
        seen["kwargs"] = kwargs

    client.putfo.side_effect = _capture

    result = RemoteUpload.to(_target(connector)).body(b"hello sftp").upload()

    assert connector.connect_calls == 1
    client.putfo.assert_called_once()
    # The body forwarded to putfo is the metered wrapper over b"hello sftp".
    assert seen["body"] == b"hello sftp"
    # The remote path is passed (positionally or as the second arg).
    assert seen["path"] == _PATH
    assert seen["kwargs"].get("file_size") == len(b"hello sftp")  # type: ignore[union-attr]

    assert result.key == _PATH
    assert result.location == f"sftp://sftp.example.com:22{_PATH}"
    assert result.bytes_transferred == len(b"hello sftp")
    assert session.exited is True


def test_connector_terminal_error_propagates() -> None:
    connector = _RaisingConnector(TerminalUploadError("auth failed"))

    with pytest.raises(TerminalUploadError):
        RemoteUpload.to(_target(connector)).body(b"x").upload()


def test_putfo_sshexception_maps_to_retryable() -> None:
    client = MagicMock(spec=paramiko.SFTPClient)
    client.putfo.side_effect = paramiko.SSHException("channel closed")
    connector = _FakeConnector(_FakeSession(client))

    with pytest.raises(RetryableUploadError):
        RemoteUpload.to(_target(connector)).body(b"x").upload()


def test_putfo_oserror_maps_to_retryable() -> None:
    client = MagicMock(spec=paramiko.SFTPClient)
    client.putfo.side_effect = OSError("disk full")
    connector = _FakeConnector(_FakeSession(client))

    with pytest.raises(RetryableUploadError):
        RemoteUpload.to(_target(connector)).body(b"x").upload()


def test_missing_host_raises_value_error() -> None:
    with pytest.raises(ValueError):
        SftpTarget(host="", user="alice", path=_PATH, connector=_FakeConnector(_FakeSession(MagicMock())))


def test_missing_user_raises_value_error() -> None:
    with pytest.raises(ValueError):
        SftpTarget(host="h", user="", path=_PATH, connector=_FakeConnector(_FakeSession(MagicMock())))


def test_missing_path_raises_value_error() -> None:
    with pytest.raises(ValueError):
        SftpTarget(host="h", user="alice", path="", connector=_FakeConnector(_FakeSession(MagicMock())))


def test_no_auth_source_and_no_connector_raises_value_error() -> None:
    with pytest.raises(ValueError):
        SftpTarget(host="h", user="alice", path=_PATH)
