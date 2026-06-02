"""Redis-backed cache of receipt-item → food_type mappings.

Key format (per spec): ``receipt_map:{family_id}:{retailer}:{parsed_name}``
- ``retailer`` is lowercased + trimmed, or ``_default`` when unknown.
- ``parsed_name`` is lowercased + trimmed.

Value: JSON object ``{"food_type_id": "<uuid>", "food_name": "..."}``.
"""
from __future__ import annotations

import json
from collections.abc import Iterable
from typing import TYPE_CHECKING
from uuid import UUID

if TYPE_CHECKING:  # pragma: no cover
    import redis


_KEY_PREFIX = "receipt_map"
_DEFAULT_RETAILER = "_default"


def _normalize(s: str | None) -> str:
    return (s or "").strip().lower()


def build_key(family_id: UUID, retailer: str | None, parsed_name: str) -> str:
    retailer_key = _normalize(retailer) or _DEFAULT_RETAILER
    return f"{_KEY_PREFIX}:{family_id}:{retailer_key}:{_normalize(parsed_name)}"


class ReceiptMappingCache:
    def __init__(self, client: "redis.Redis") -> None:
        self._client = client

    def lookup(
        self, family_id: UUID, retailer: str | None, parsed_name: str
    ) -> dict | None:
        primary = build_key(family_id, retailer, parsed_name)
        value = self._client.get(primary)
        if value is None and retailer:
            # Fall back to the default-retailer bucket so mappings learned
            # without a retailer context still match.
            value = self._client.get(build_key(family_id, None, parsed_name))
        if value is None:
            return None
        try:
            return json.loads(value)
        except (TypeError, ValueError):
            return None

    def save(
        self,
        family_id: UUID,
        retailer: str | None,
        parsed_name: str,
        *,
        food_type_id: UUID,
        food_name: str,
    ) -> None:
        payload = json.dumps({"food_type_id": str(food_type_id), "food_name": food_name})
        self._client.set(build_key(family_id, retailer, parsed_name), payload)

    def save_many(
        self,
        family_id: UUID,
        retailer: str | None,
        entries: Iterable[tuple[str, UUID, str]],
    ) -> int:
        pipe = self._client.pipeline()
        count = 0
        for parsed_name, food_type_id, food_name in entries:
            payload = json.dumps(
                {"food_type_id": str(food_type_id), "food_name": food_name}
            )
            pipe.set(build_key(family_id, retailer, parsed_name), payload)
            count += 1
        pipe.execute()
        return count

    def delete(self, family_id: UUID, retailer: str | None, parsed_name: str) -> bool:
        return bool(self._client.delete(build_key(family_id, retailer, parsed_name)))

    def stats(self, family_id: UUID) -> dict:
        pattern = f"{_KEY_PREFIX}:{family_id}:*"
        total = 0
        by_retailer: dict[str, int] = {}
        for key in self._client.scan_iter(match=pattern, count=500):
            total += 1
            parts = (key if isinstance(key, str) else key.decode()).split(":", 3)
            retailer = parts[2] if len(parts) >= 4 else _DEFAULT_RETAILER
            by_retailer[retailer] = by_retailer.get(retailer, 0) + 1
        return {"family_id": family_id, "total_mappings": total, "by_retailer": by_retailer}
