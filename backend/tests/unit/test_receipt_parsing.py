from __future__ import annotations

import json
from unittest.mock import MagicMock
from uuid import UUID, uuid4

import httpx
import pytest

from app.components.receipt_parsing.mapping_cache import (
    ReceiptMappingCache,
    build_key,
)
from app.components.receipt_parsing.parser import (
    ReceiptData,
    ReceiptParser,
    fallback_regex_parse,
)


# ---------- mapping cache tests ----------


class FakeRedis:
    def __init__(self) -> None:
        self.data: dict[str, str] = {}

    def get(self, key):  # noqa: ANN001
        return self.data.get(key)

    def set(self, key, value):  # noqa: ANN001
        self.data[key] = value

    def delete(self, key):  # noqa: ANN001
        return 1 if self.data.pop(key, None) is not None else 0

    def pipeline(self):
        return _Pipeline(self)

    def scan_iter(self, match=None, count=500):  # noqa: ANN001
        prefix = (match or "").rstrip("*")
        for k in list(self.data.keys()):
            if k.startswith(prefix):
                yield k


class _Pipeline:
    def __init__(self, parent: FakeRedis) -> None:
        self._parent = parent
        self._ops: list[tuple] = []

    def set(self, key, value):  # noqa: ANN001
        self._ops.append(("set", key, value))
        return self

    def execute(self):
        for _, key, value in self._ops:
            self._parent.data[key] = value
        return [1] * len(self._ops)


def test_build_key_normalizes_retailer_and_name() -> None:
    fid = uuid4()
    k1 = build_key(fid, "  Whole Foods  ", "ORG BAN")
    k2 = build_key(fid, "whole foods", "org ban")
    assert k1 == k2
    assert "whole foods" in k1
    assert k1.endswith("org ban")


def test_build_key_uses_default_retailer_when_absent() -> None:
    fid = uuid4()
    k = build_key(fid, None, "milk")
    assert "_default" in k
    k2 = build_key(fid, "", "milk")
    assert k == k2


def test_mapping_cache_roundtrip() -> None:
    fid = uuid4()
    cache = ReceiptMappingCache(FakeRedis())
    food_type_id = uuid4()
    cache.save(fid, "Whole Foods", "ORG BAN", food_type_id=food_type_id, food_name="Organic Bananas")
    hit = cache.lookup(fid, "Whole Foods", "ORG BAN")
    assert hit == {"food_type_id": str(food_type_id), "food_name": "Organic Bananas"}


def test_mapping_cache_miss_returns_none() -> None:
    cache = ReceiptMappingCache(FakeRedis())
    assert cache.lookup(uuid4(), "Whole Foods", "never-seen") is None


def test_mapping_cache_falls_back_to_default_retailer() -> None:
    fid = uuid4()
    cache = ReceiptMappingCache(FakeRedis())
    food_type_id = uuid4()
    # Saved without a retailer (default bucket).
    cache.save(fid, None, "MILK 1L", food_type_id=food_type_id, food_name="Milk")
    # Later scanned with a retailer context — still should match via fallback.
    hit = cache.lookup(fid, "Trader Joe's", "milk 1l")
    assert hit == {"food_type_id": str(food_type_id), "food_name": "Milk"}


def test_save_many_and_stats() -> None:
    fid = uuid4()
    cache = ReceiptMappingCache(FakeRedis())
    entries = [
        ("ORG BAN", uuid4(), "Organic Bananas"),
        ("WHL MLK", uuid4(), "Whole Milk"),
    ]
    saved = cache.save_many(fid, "Whole Foods", entries)
    assert saved == 2
    stats = cache.stats(fid)
    assert stats["total_mappings"] == 2


def test_delete_mapping_returns_true_on_hit() -> None:
    fid = uuid4()
    cache = ReceiptMappingCache(FakeRedis())
    cache.save(fid, "x", "y", food_type_id=uuid4(), food_name="z")
    assert cache.delete(fid, "x", "y") is True
    assert cache.delete(fid, "x", "y") is False


# ---------- regex fallback parser tests ----------


def test_fallback_parses_simple_priced_lines() -> None:
    text = """Whole Foods Market
ORG BAN  $3.98
WHL MLK $4.49
Subtotal $8.47
Total $8.47"""
    result = fallback_regex_parse(text)
    assert result.retailer == "Whole Foods Market"
    assert result.total == 8.47
    assert [i.parsed_name for i in result.lines] == ["ORG BAN", "WHL MLK"]
    assert result.lines[0].total == 3.98
    assert result.lines[1].total == 4.49


def test_fallback_parses_quantity_prefix_lines() -> None:
    text = "2 x ORG BANANAS $3.98"
    result = fallback_regex_parse(text)
    assert len(result.lines) == 1
    line = result.lines[0]
    assert line.parsed_name == "ORG BANANAS"
    assert line.quantity == 2
    assert line.total == 3.98
    assert line.unit_price == pytest.approx(1.99)


def test_fallback_ignores_tax_and_discount_lines() -> None:
    text = """Tax $0.50
Discount $1.00
COUPON -$0.25"""
    result = fallback_regex_parse(text)
    assert result.lines == []


def test_fallback_returns_empty_on_blank_input() -> None:
    assert fallback_regex_parse("").lines == []


def test_fallback_parses_european_decimal_separator() -> None:
    # German/Russian receipts use ``,`` as the decimal separator. The parser
    # must accept either ``.`` or ``,`` and normalize to a Python float.
    text = """REWE
Brot 3,98
Milch 1,29
Total 5,27"""
    result = fallback_regex_parse(text)
    assert result.total == pytest.approx(5.27)
    parsed = {line.parsed_name: line.total for line in result.lines}
    assert parsed["Brot"] == pytest.approx(3.98)
    assert parsed["Milch"] == pytest.approx(1.29)


def test_fallback_detects_unambiguous_currency_symbol() -> None:
    text = """Tesco
Bread £1.50
Total £1.50"""
    result = fallback_regex_parse(text)
    assert result.detected_currency == "GBP"


def test_fallback_does_not_guess_currency_for_dollar_sign() -> None:
    # ``$`` is shared across many currencies; the regex fallback intentionally
    # leaves detection to the LLM or to family preference.
    text = "Whole Foods Market\nORG BAN $3.98"
    result = fallback_regex_parse(text)
    assert result.detected_currency is None


# ---------- parser with LLM mock ----------


def _http_response(status_code: int, body: dict) -> httpx.Response:
    return httpx.Response(status_code, json=body)


def test_parser_uses_llm_result_when_valid() -> None:
    class FakeOCR:
        def extract(self, _image_bytes: bytes, _language: str) -> str:
            return "doesn't matter"

    llm_items = {
        "retailer": "Whole Foods",
        "total": 8.47,
        "items": [
            {
                "raw_text": "ORG BAN 2x",
                "parsed_name": "Organic Bananas",
                "quantity": 2,
                "unit_price": 1.99,
                "total": 3.98,
                "confidence": 0.92,
            }
        ],
    }
    http_client = MagicMock()
    http_client.post.return_value = _http_response(
        200, {"response": json.dumps(llm_items)}
    )
    parser = ReceiptParser(ocr=FakeOCR(), http_client=http_client)
    result = parser.parse(b"fake-image")
    assert result.retailer == "Whole Foods"
    assert result.total == 8.47
    assert result.lines[0].parsed_name == "Organic Bananas"
    assert result.lines[0].confidence == pytest.approx(0.92)


def test_parser_falls_back_when_llm_fails() -> None:
    class FakeOCR:
        def extract(self, _image_bytes: bytes, _language: str) -> str:
            return "ORG BAN $3.98\nTotal $3.98"

    http_client = MagicMock()
    http_client.post.side_effect = httpx.ConnectError("no ollama")
    parser = ReceiptParser(ocr=FakeOCR(), http_client=http_client)
    result = parser.parse(b"img")
    assert [i.parsed_name for i in result.lines] == ["ORG BAN"]
    assert result.total == 3.98


def test_parser_returns_empty_on_empty_ocr() -> None:
    class FakeOCR:
        def extract(self, _image_bytes: bytes, _language: str) -> str:
            return ""

    parser = ReceiptParser(ocr=FakeOCR(), http_client=MagicMock())
    result = parser.parse(b"")
    assert result.lines == []


def test_parser_extracts_currency_from_llm_response() -> None:
    class FakeOCR:
        def extract(self, _image_bytes: bytes, _language: str) -> str:
            return "REWE\nBrot 3,98\nTotal 3,98"

    http_client = MagicMock()
    http_client.post.return_value = _http_response(
        200,
        {
            "response": json.dumps(
                {
                    "retailer": "REWE",
                    "total": 3.98,
                    "currency": "EUR",
                    "items": [
                        {
                            "raw_text": "Brot 3,98",
                            "parsed_name": "Brot",
                            "quantity": 1,
                            "unit_price": 3.98,
                            "total": 3.98,
                            "confidence": 0.9,
                        }
                    ],
                }
            )
        },
    )
    parser = ReceiptParser(ocr=FakeOCR(), http_client=http_client)
    result = parser.parse(b"img", language="deu")
    assert result.detected_currency == "EUR"


def test_parser_drops_invalid_currency_from_llm_response() -> None:
    # If the LLM returns a non-ISO-shaped string (e.g. "dollars"), the
    # parser must drop it and fall back to symbol detection on the raw text.
    class FakeOCR:
        def extract(self, _image_bytes: bytes, _language: str) -> str:
            return "Tesco\nBread £1.50\nTotal £1.50"

    http_client = MagicMock()
    http_client.post.return_value = _http_response(
        200,
        {
            "response": json.dumps(
                {
                    "retailer": "Tesco",
                    "total": 1.50,
                    "currency": "pounds",  # malformed
                    "items": [
                        {
                            "raw_text": "Bread £1.50",
                            "parsed_name": "Bread",
                            "quantity": 1,
                            "unit_price": 1.50,
                            "total": 1.50,
                            "confidence": 0.9,
                        }
                    ],
                }
            )
        },
    )
    parser = ReceiptParser(ocr=FakeOCR(), http_client=http_client)
    result = parser.parse(b"img", language="eng")
    # ``pounds`` rejected; symbol-detection fallback picks up ``£``.
    assert result.detected_currency == "GBP"


def test_parser_passes_language_to_ocr_and_llm_prompt() -> None:
    seen: dict[str, str] = {}

    class FakeOCR:
        def extract(self, _image_bytes: bytes, language: str) -> str:
            seen["ocr_lang"] = language
            return "Молоко 2L  $3.50\nTotal $3.50"

    http_client = MagicMock()
    http_client.post.return_value = _http_response(
        200,
        {
            "response": json.dumps(
                {
                    "retailer": None,
                    "total": 3.5,
                    "items": [
                        {
                            "raw_text": "Молоко 2L",
                            "parsed_name": "Молоко",
                            "quantity": 1,
                            "unit_price": 3.5,
                            "total": 3.5,
                            "confidence": 0.9,
                        }
                    ],
                }
            )
        },
    )

    parser = ReceiptParser(ocr=FakeOCR(), http_client=http_client)
    result = parser.parse(b"img", language="rus")

    assert seen["ocr_lang"] == "rus"
    # LLM prompt should mention the resolved language so the model knows
    # what script to expect in the parsed names.
    call_kwargs = http_client.post.call_args.kwargs
    assert "rus" in call_kwargs["json"]["prompt"]
    assert result.lines[0].parsed_name == "Молоко"
