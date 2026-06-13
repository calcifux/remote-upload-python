"""Exception hierarchy for remote-upload.

Targets translate provider failures into one of two subtypes so callers can act
on the distinction without parsing messages:

* :class:`RetryableUploadError` -- transient (network blip, 5xx, timeout):
  retrying later may succeed.
* :class:`TerminalUploadError` -- permanent (auth, 4xx, quota, validation):
  retrying the same request will fail again; fix something first.

This retryable/terminal split is the deliberate improvement over a single
exception type: it lets an outbox / sync coordinator decide between "keep
retrying" and "mark failed, surface to user".
"""

from __future__ import annotations


class RemoteUploadError(Exception):
    """Base error for failures raised while streaming a body to a destination.

    Prefer raising one of the two subtypes (:class:`RetryableUploadError` /
    :class:`TerminalUploadError`) so callers can branch on retry semantics.
    """


class RetryableUploadError(RemoteUploadError):
    """A transient upload failure -- a network blip, a 5xx response, a timeout.

    Callers with a retry budget (an offline outbox, a sync coordinator) should
    re-enqueue with backoff when they catch this.
    """


class TerminalUploadError(RemoteUploadError):
    """A permanent upload failure -- invalid credentials, a 4xx, quota, validation.

    Retrying the same request will fail again; the caller must change something
    (re-auth, fix the payload, escalate) instead of blindly retrying.
    """
