"""Stateful in-memory replacements for every external dependency the
backend talks to in production. Tests reset the class-level state in
their fixtures, then either rely on the default empty registry (so calls
return ``None``) or seed it before triggering an HTTP call.

Why class-level state, not dependency injection: the production callers
construct these clients inline (``OpenFoodFactsClient()`` inside
``FoodDatabaseService.__init__``, etc.). Patching the *method* on the
class makes every instance — past, future, lru-cached — use the fake,
without threading injection parameters through every layer.
"""
from __future__ import annotations

import json
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any

from app.components.food_database.openfoodfacts import OpenFoodFactsClient
from app.components.food_database.open_prices_client import OpenPricesClient
from app.components.categorization.embedding import (
    CrossEncoderService,
    EmbeddingService,
)


# ---------------------------------------------------------------------------
# Redis
# ---------------------------------------------------------------------------


class FakeRedis:
    """Subset of ``redis.Redis`` exercised by ReceiptMappingCache.

    Lifted from tests/unit/test_receipt_parsing.py (the docstring there
    describes the same shape). Kept tiny on purpose — adding new methods
    here means a new code path is touching Redis from production.
    """

    def __init__(self) -> None:
        self.data: dict[str, str] = {}

    def get(self, key: str) -> str | None:
        return self.data.get(key)

    def set(self, key: str, value: str) -> None:
        self.data[key] = value

    def delete(self, key: str) -> int:
        return 1 if self.data.pop(key, None) is not None else 0

    def pipeline(self) -> "_FakeRedisPipeline":
        return _FakeRedisPipeline(self)

    def scan_iter(self, match: str | None = None, count: int = 500) -> Iterable[str]:
        prefix = (match or "").rstrip("*")
        for k in list(self.data.keys()):
            if k.startswith(prefix):
                yield k

    def reset(self) -> None:
        self.data.clear()


class _FakeRedisPipeline:
    def __init__(self, parent: FakeRedis) -> None:
        self._parent = parent
        self._ops: list[tuple[str, str, str]] = []

    def set(self, key: str, value: str) -> "_FakeRedisPipeline":
        self._ops.append(("set", key, value))
        return self

    def execute(self) -> list[int]:
        for _, key, value in self._ops:
            self._parent.data[key] = value
        return [1] * len(self._ops)


# ---------------------------------------------------------------------------
# OCR + Ollama (receipt parsing)
# ---------------------------------------------------------------------------


class FakeOCR:
    """Returns whatever text the test most recently registered. The OCR
    interface (``extract(image_bytes, language)``) ignores its arguments
    here — tests drive the response by setting ``next_text``.
    """

    def __init__(self) -> None:
        self.next_text: str = ""
        self.last_language: str | None = None

    def extract(self, _image_bytes: bytes, language: str) -> str:
        self.last_language = language
        return self.next_text


class FakeOllama:
    """Quacks like ``httpx.Client``. ``ReceiptParser`` calls
    ``http_client.post(url, json=...)`` and reads ``.json()["response"]``
    as a JSON string holding the structured items.
    """

    def __init__(self) -> None:
        self.next_response: dict | Exception | None = None
        self.last_request: dict | None = None

    def post(self, _url: str, **kwargs: Any) -> "_FakeHttpResponse":
        self.last_request = kwargs.get("json")
        if isinstance(self.next_response, Exception):
            raise self.next_response
        if self.next_response is None:
            # Simulate Ollama down so the fallback regex parser kicks in.
            import httpx

            raise httpx.ConnectError("fake-ollama-down")
        body = {"response": json.dumps(self.next_response)}
        return _FakeHttpResponse(200, body)


@dataclass
class _FakeHttpResponse:
    status_code: int
    payload: dict

    def json(self) -> dict:
        return self.payload

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise RuntimeError(f"fake HTTP {self.status_code}")


# ---------------------------------------------------------------------------
# OpenFoodFacts + Open Prices (class-level monkeypatches)
# ---------------------------------------------------------------------------


@dataclass
class _OffState:
    products: dict[str, dict | None] = field(default_factory=dict)


@dataclass
class _OpState:
    by_barcode: dict[str, list[dict]] = field(default_factory=dict)


_OFF = _OffState()
_OP = _OpState()


def reset_external_clients() -> None:
    _OFF.products.clear()
    _OP.by_barcode.clear()


def register_off_product(barcode: str, product: dict | None) -> None:
    """Tell the fake OpenFoodFacts client what to return for ``barcode``.

    ``None`` simulates a 404 (product unknown), which the real client
    represents as ``lookup`` returning ``None``.
    """
    _OFF.products[barcode] = product


def register_open_prices(barcode: str, rows: list[dict]) -> None:
    """Tell the fake Open Prices client what rows to return for ``barcode``.
    Rows follow the same shape ``OpenPricesClient.fetch_for_barcode``
    returns: ``{"price_per_100g": float, "currency": str, "observed_at": date}``.
    """
    _OP.by_barcode[barcode] = rows


def _fake_off_lookup(self: OpenFoodFactsClient, barcode: str) -> dict | None:
    return _OFF.products.get(barcode)


def _fake_op_fetch(self: OpenPricesClient, barcode: str) -> list[dict]:
    return list(_OP.by_barcode.get(barcode, []))


def install_external_client_fakes(monkeypatch) -> None:
    """Class-level patch — every instance of the two clients, whether
    constructed by ``FoodDatabaseService`` or by ``PriceService`` deep
    inside ``ExternalCategoryResolver``, sees the fake methods.
    """
    monkeypatch.setattr(OpenFoodFactsClient, "lookup", _fake_off_lookup, raising=True)
    monkeypatch.setattr(OpenPricesClient, "fetch_for_barcode", _fake_op_fetch, raising=True)


# ---------------------------------------------------------------------------
# Embedding model (class-level monkeypatch on EmbeddingService)
# ---------------------------------------------------------------------------


def _fake_embed(self: EmbeddingService, text: str) -> list[float]:
    return _deterministic_vector(text)


def _fake_embed_many(self: EmbeddingService, texts: list[str]) -> list[list[float]]:
    return [_deterministic_vector(t) for t in texts]


def _deterministic_vector(text: str) -> list[float]:
    """384-dim L2-normalised vector seeded by the text's bytes.

    Good enough for cosine ordering across a small fixture set — two
    distinct strings collide only on a hash collision; identical strings
    produce identical vectors.
    """
    import hashlib
    import math

    raw = hashlib.sha256(text.encode("utf-8")).digest()
    # Tile the 32 raw bytes up to 384 dims, then map to [-1, 1].
    vec = [(raw[i % len(raw)] - 128) / 128.0 for i in range(384)]
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [v / norm for v in vec]


def install_embedding_fake(monkeypatch) -> None:
    monkeypatch.setattr(EmbeddingService, "embed", _fake_embed, raising=True)
    monkeypatch.setattr(EmbeddingService, "embed_many", _fake_embed_many, raising=True)
    # ``warm`` would otherwise pull the real model on lifespan startup.
    monkeypatch.setattr(EmbeddingService, "warm", lambda self: None, raising=True)


def _fake_cross_encoder_score(
    self: CrossEncoderService, pairs: list[tuple[str, str]]
) -> list[float]:
    """Deterministic stand-in for the cross-encoder.

    Returns 0.8 when the query (case-insensitively) appears in the
    document and 0.3 otherwise — enough to drive rank order in tests
    without loading a real transformer.
    """
    out: list[float] = []
    for query, doc in pairs:
        out.append(0.8 if query.casefold() in doc.casefold() else 0.3)
    return out


def install_cross_encoder_fake(monkeypatch) -> None:
    monkeypatch.setattr(
        CrossEncoderService, "score", _fake_cross_encoder_score, raising=True
    )
    monkeypatch.setattr(CrossEncoderService, "warm", lambda self: None, raising=True)


__all__ = [
    "FakeOCR",
    "FakeOllama",
    "FakeRedis",
    "install_cross_encoder_fake",
    "install_embedding_fake",
    "install_external_client_fakes",
    "register_off_product",
    "register_open_prices",
    "reset_external_clients",
]
