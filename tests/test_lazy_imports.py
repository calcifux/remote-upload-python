"""Lazy package-root import behaviour (FTP-free build, all extras installed)."""

from __future__ import annotations

import pytest


def test_extra_gated_targets_import_from_root() -> None:
    # Needs every backend SDK; skip cleanly when the extras are not installed.
    for module in ("boto3", "azure.storage.blob", "google.cloud.storage", "paramiko", "httpx"):
        pytest.importorskip(module)
    from remote_upload import (  # noqa: F401
        AzureBlobTarget,
        GcsTarget,
        HttpxTarget,
        S3Target,
        SftpTarget,
    )


def test_http_target_is_always_available() -> None:
    import remote_upload

    assert remote_upload.HttpTarget is not None


def test_unknown_attribute_raises_attribute_error() -> None:
    import remote_upload

    with pytest.raises(AttributeError):
        remote_upload.Nope  # noqa: B018


def test_version_is_non_empty_str() -> None:
    import remote_upload

    assert isinstance(remote_upload.__version__, str)
    assert remote_upload.__version__


def test_ftp_target_is_absent() -> None:
    import remote_upload

    assert getattr(remote_upload, "FtpTarget", None) is None
    assert "FtpTarget" not in remote_upload.__all__
