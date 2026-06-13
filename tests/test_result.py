"""Tests for :class:`remote_upload.result.UploadResult` and the exception hierarchy."""

from __future__ import annotations

from datetime import timedelta

from remote_upload.exceptions import (
    RemoteUploadError,
    RetryableUploadError,
    TerminalUploadError,
)
from remote_upload.result import UploadResult


def test_bytes_per_second_computes_throughput() -> None:
    result = UploadResult(
        key="k",
        bytes_transferred=2000,
        duration=timedelta(seconds=2),
    )

    assert result.bytes_per_second == 1000


def test_bytes_per_second_is_zero_when_duration_none() -> None:
    result = UploadResult(key="k", bytes_transferred=2000, duration=None)

    assert result.bytes_per_second == 0


def test_bytes_per_second_is_zero_for_zero_duration() -> None:
    result = UploadResult(
        key="k",
        bytes_transferred=2000,
        duration=timedelta(0),
    )

    assert result.bytes_per_second == 0


def test_retryable_upload_error_is_remote_upload_error() -> None:
    assert issubclass(RetryableUploadError, RemoteUploadError)
    assert isinstance(RetryableUploadError("boom"), RemoteUploadError)


def test_terminal_upload_error_is_remote_upload_error() -> None:
    assert issubclass(TerminalUploadError, RemoteUploadError)
    assert isinstance(TerminalUploadError("boom"), RemoteUploadError)
