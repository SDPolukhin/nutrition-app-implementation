import time
from uuid import UUID

from app.shared.uuid7 import uuid7


def test_uuid7_is_version_7() -> None:
    u = uuid7()
    assert isinstance(u, UUID)
    assert u.version == 7


def test_uuid7_monotonic_across_time() -> None:
    first = uuid7()
    time.sleep(0.002)
    second = uuid7()
    assert second > first, "UUIDv7 embeds timestamp in high bits and must be time-ordered"


def test_uuid7_unique() -> None:
    seen = {uuid7() for _ in range(1000)}
    assert len(seen) == 1000
