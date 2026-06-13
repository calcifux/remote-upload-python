"""Tests for :class:`remote_upload.metered.MeteredReader`."""

from __future__ import annotations

import hashlib
import io

from remote_upload.metered import MeteredReader


def test_reading_all_bytes_counts_exact_total() -> None:
    data = b"the quick brown fox jumps over the lazy dog" * 100
    reader = MeteredReader(io.BytesIO(data), total=len(data))

    consumed = reader.readall()

    assert consumed == data
    assert reader.bytes_transferred == len(data)


def test_checksum_hex_matches_hashlib_sha256() -> None:
    data = b"hello world, this is some payload bytes" * 50
    reader = MeteredReader(io.BytesIO(data), digest_algorithm="sha256")

    reader.readall()

    assert reader.checksum_hex == hashlib.sha256(data).hexdigest()


def test_java_style_algorithm_name_is_normalized() -> None:
    data = b"normalize me" * 64
    reader = MeteredReader(io.BytesIO(data), digest_algorithm="SHA-256")

    reader.readall()

    assert reader.checksum_hex == hashlib.sha256(data).hexdigest()


def test_no_digest_yields_none_checksum() -> None:
    reader = MeteredReader(io.BytesIO(b"payload"))

    reader.readall()

    assert reader.checksum_hex is None


def test_progress_listener_receives_increasing_calls() -> None:
    data = b"x" * 10_000
    total = len(data)
    calls: list[tuple[int, int | None]] = []

    reader = MeteredReader(
        io.BytesIO(data),
        total=total,
        listener=lambda transferred, t: calls.append((transferred, t)),
    )

    # Pull in small chunks so the listener fires multiple times.
    while reader.read(1024):
        pass

    assert calls, "expected at least one progress callback"
    # The total is always passed through unchanged.
    assert all(t == total for _, t in calls)
    # The transferred count is monotonically increasing.
    transferred_values = [transferred for transferred, _ in calls]
    assert transferred_values == sorted(transferred_values)
    assert transferred_values[0] > 0
    assert transferred_values[-1] == total


def test_progress_listener_total_is_none_when_unknown() -> None:
    data = b"y" * 2048
    seen_totals: list[int | None] = []

    reader = MeteredReader(
        io.BytesIO(data),
        total=None,
        listener=lambda transferred, t: seen_totals.append(t),
    )

    reader.readall()

    assert seen_totals
    assert all(t is None for t in seen_totals)


class _ClosableBytesIO(io.BytesIO):
    """BytesIO that records when it has been closed."""

    def __init__(self, data: bytes) -> None:
        super().__init__(data)
        self.close_calls = 0

    def close(self) -> None:
        self.close_calls += 1
        super().close()


def test_closing_metered_reader_closes_underlying_stream() -> None:
    raw = _ClosableBytesIO(b"data to read")
    reader = MeteredReader(raw)

    reader.read()
    reader.close()

    assert raw.close_calls == 1
    assert raw.closed


def test_close_is_idempotent_and_closes_raw_once() -> None:
    raw = _ClosableBytesIO(b"data")
    reader = MeteredReader(raw)

    reader.close()
    reader.close()

    assert raw.close_calls == 1
    assert reader.closed
