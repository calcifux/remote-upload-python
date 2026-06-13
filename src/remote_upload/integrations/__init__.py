"""Thin, optional web-framework adapters that push a received upload into a target.

Each framework lives in its own module behind its own extra, so importing one
without the framework installed fails clearly:

    from remote_upload.integrations.fastapi import upload  # remote-upload[fastapi]
    from remote_upload.integrations.flask import upload    # remote-upload[flask]
    from remote_upload.integrations.django import upload   # remote-upload[django]

They are tiny wrappers over the framework-neutral :func:`._base.upload`, which
extracts the byte stream plus content type / length / filename from the
framework's upload object and streams it into the target. Frameworks not covered
here need no adapter -- call the core ``RemoteUpload`` API directly.
"""

from __future__ import annotations
