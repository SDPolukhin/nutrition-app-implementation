import os
import time
from uuid import UUID


def uuid7() -> UUID:
    """Generate a UUIDv7 per RFC 9562.

    Layout:
      - 48 bits: Unix timestamp in ms (big-endian)
      - 4 bits:  version (7)
      - 12 bits: random (sub-ms entropy)
      - 2 bits:  variant (10)
      - 62 bits: random
    """
    ts_ms = int(time.time() * 1000) & ((1 << 48) - 1)
    rand_a = int.from_bytes(os.urandom(2)) & 0x0FFF
    rand_b = int.from_bytes(os.urandom(8)) & ((1 << 62) - 1)

    value = ts_ms << 80
    value |= 0x7 << 76
    value |= rand_a << 64
    value |= 0b10 << 62
    value |= rand_b
    return UUID(int=value)
