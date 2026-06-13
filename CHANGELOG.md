# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.2.0] - 2026-06-13

### Added

- Optional web-framework adapters under `remote_upload.integrations`: `fastapi`,
  `flask`, and `django` modules with `upload(target, file)` that stream a received
  framework upload (FastAPI `UploadFile`, werkzeug `FileStorage`, Django
  `UploadedFile`) straight into a target, carrying its content type and filename.
  Gated behind the `[fastapi]` / `[flask]` / `[django]` extras and powered by a
  framework-neutral `integrations._base.upload`.

## [0.1.0] - 2026-06-12

Initial Python port of the Java remote-upload library.

### Added

- Core facade `RemoteUpload` with fluent `RemoteUploadRequest` builder.
- `UploadTarget` port plus `UploadContent`, `UploadResult`, and `ProgressListener`.
- Metered streaming that reports byte count, progress, and an optional checksum.
- Error hierarchy split into `RetryableUploadError` and `TerminalUploadError`.
- `HttpTarget` backend (stdlib), always available.
- Optional backends: `S3Target` (`[s3]`), `AzureBlobTarget` (`[azure]`),
  `GcsTarget` (`[gcs]`), `SftpTarget` (`[sftp]`), and `HttpxTarget` (`[httpx]`).
- `py.typed` marker (typed package).
- Requires Python >= 3.14.
