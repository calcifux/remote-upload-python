# Contributing to remote-upload

Thanks for your interest in contributing! This document explains how to get the
project running locally, the conventions we follow, and how to send a Pull
Request with the best odds of being merged.

## Quick start

```bash
git clone https://github.com/calcifux/remote-upload-python.git
cd remote-upload-python
uv sync --all-extras            # venv + all backend SDKs + dev tools
uv run pytest                   # if the suite is green, you're ready
```

> Without all extras (`uv sync`), the backend tests that need a missing SDK are
> **skipped** rather than failing — the core suite still runs. For the full
> suite, use `--all-extras` (or `uv run --all-extras pytest`).

If you don't use `uv`: create a venv and `pip install -e ".[all]"` plus
`pytest ruff mypy`.

## Requirements

- **Python 3.14+**
- **[uv](https://docs.astral.sh/uv/)** (recommended) for env + dependency management
- **Git** with SSH or HTTPS auth to GitHub

No live cloud services are needed: the backend tests use injected mock clients /
fake connectors, never real network calls.

## Repository layout

```
src/remote_upload/
  __init__.py        public API (re-exports + lazy extra-gated targets)
  facade.py          RemoteUpload.to(...)
  request.py         fluent RemoteUploadRequest
  target.py          UploadTarget protocol (the port)
  content.py         UploadContent
  result.py          UploadResult
  metered.py         MeteredReader (byte count + progress + checksum)
  exceptions.py      RemoteUploadError / RetryableUploadError / TerminalUploadError
  targets/           one module per backend (http, s3, azure, gcs, sftp, httpx_target)
tests/               pytest; offline (mock clients / fake connectors / local servers)
```

## Guardrails (what CI validates)

Before opening a PR, run everything and leave it green:

```bash
uv run ruff format .        # format        | --check verifies only (CI mode)
uv run ruff check .         # lint          | --fix auto-fixes
uv run mypy                 # types (strict)
uv run --all-extras pytest  # tests
uv build                    # sdist + wheel build sanity
```

All at once:

```bash
uv run ruff format --check . && uv run ruff check . && uv run mypy && uv run --all-extras pytest
```

## Code style

- Identifiers, comments and docstrings in **English**.
- Every module starts with `from __future__ import annotations` (Ruff enforces it).
- Full type hints: `mypy` runs in **strict** mode over `src/remote_upload`.
- Use `X | None`, not `Optional[X]`.
- Formatting and import order are handled by **Ruff** — don't format by hand.
- No emojis in code/comments/docstrings.

## Adding a new backend target

1. Add `src/remote_upload/targets/<name>.py` with a class implementing
   `def upload(self, content: UploadContent) -> UploadResult`. Read
   `content.body` (a binary stream) but **do not close it** — the request owns
   its lifecycle.
2. Map provider failures to the two exceptions: transient (network, 5xx,
   timeout) → `RetryableUploadError`; permanent (auth, 4xx, quota, validation)
   → `TerminalUploadError`. Always chain with `from exc`.
3. If it needs a third-party SDK, add an extra in `pyproject.toml`
   (`[project.optional-dependencies]`), wire it into `all`, register the class
   in the lazy `_LAZY` map and `__all__` in `__init__.py`, and import the SDK at
   module top.
4. Add offline tests (inject a mock client / a fake connector seam, like the
   existing backends) and document it in the README.
5. Avoid clear-text protocols (e.g. plain FTP): SonarCloud flags them and they
   were deliberately excluded.

## Branches and commits

- `main` is always green. Don't push directly; open a PR.
- Feature branches: `feat/azure-sas`, `fix/http-redirect-mapping`, `docs/readme-examples`.
- [Conventional Commits](https://www.conventionalcommits.org/): `feat:`, `fix:`,
  `docs:`, `refactor:`, `test:`, `ci:`, `chore:`.

## PR checklist

- [ ] `ruff format --check .` and `ruff check .` pass
- [ ] `mypy` passes (strict)
- [ ] `uv run --all-extras pytest` passes
- [ ] `uv build` succeeds
- [ ] Subject follows Conventional Commits
- [ ] No secrets, credentials, or personal data
- [ ] Public behavior changes are reflected in the README / CHANGELOG

## Code of Conduct

This project adopts the [Code of Conduct](CODE_OF_CONDUCT.md) (Contributor
Covenant 2.1). By participating, you agree to abide by it.

## License

By contributing, you agree that your contribution is licensed under the
[MIT License](LICENSE).
