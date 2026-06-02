"""Receipt parsing pipeline: OCR + (optional) LLM post-processing.

The LLM call goes to Ollama. If Ollama is unreachable or returns junk,
we fall back to a simple line-regex extractor so the component still
returns structured data. That fallback is pure and unit-tested.
"""
from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass
from typing import Protocol

import httpx

from app.config import get_settings
from app.shared.currency import detect_currency_from_text, is_valid_currency
from app.shared.ocr_language import DEFAULT_LANGUAGE

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ParsedLine:
    raw_text: str
    parsed_name: str
    quantity: float
    unit_price: float | None
    total: float | None
    confidence: float


@dataclass(frozen=True)
class ReceiptData:
    lines: list[ParsedLine]
    total: float | None
    retailer: str | None
    detected_currency: str | None = None  # ISO 4217 if the parser inferred one; service layer resolves the final value


class OCREngine(Protocol):
    def extract(self, image_bytes: bytes, language: str) -> str: ...  # pragma: no cover


class TesseractEngine:
    """Production OCR implementation using ``pytesseract``."""

    def extract(self, image_bytes: bytes, language: str) -> str:  # pragma: no cover - heavy dep
        import io

        import pytesseract
        from PIL import Image

        image = Image.open(io.BytesIO(image_bytes))
        return pytesseract.image_to_string(image, lang=language)


class ReceiptParser:
    def __init__(
        self,
        ocr: OCREngine | None = None,
        http_client: httpx.Client | None = None,
    ) -> None:
        self._ocr = ocr or TesseractEngine()
        self._http = http_client

    def parse(self, image_bytes: bytes, language: str = DEFAULT_LANGUAGE) -> ReceiptData:
        raw_text = self._ocr.extract(image_bytes, language)
        if not raw_text.strip():
            return ReceiptData(lines=[], total=None, retailer=None)

        llm_result = self._try_llm_parse(raw_text, language)
        if llm_result is not None:
            return llm_result

        return fallback_regex_parse(raw_text)

    def _try_llm_parse(self, raw_text: str, language: str) -> ReceiptData | None:
        settings = get_settings()
        url = f"{settings.ollama_url.rstrip('/')}/api/generate"
        prompt = _build_llm_prompt(raw_text, language)
        payload = {
            "model": settings.ollama_model,
            "prompt": prompt,
            "stream": False,
            "format": "json",
        }
        try:
            if self._http is not None:
                response = self._http.post(url, json=payload, timeout=30.0)
            else:  # pragma: no cover - real Ollama round-trip
                with httpx.Client(timeout=30.0) as client:
                    response = client.post(url, json=payload)
        except httpx.HTTPError as exc:
            logger.warning("Ollama call failed: %s", exc)
            return None

        if response.status_code != 200:
            return None
        try:
            body = response.json()
            raw_response = body.get("response") or "{}"
            data = json.loads(raw_response)
        except (ValueError, TypeError) as exc:
            logger.warning("LLM returned invalid JSON: %s", exc)
            return None

        try:
            return _coerce_llm_result(data, raw_text)
        except (KeyError, TypeError, ValueError) as exc:
            logger.warning("LLM response did not match schema: %s", exc)
            return None


def _build_llm_prompt(raw_text: str, language: str) -> str:
    return (
        "Parse this receipt into JSON with the shape: "
        '{"retailer": <str|null>, "total": <number|null>, '
        '"currency": <ISO 4217 alphabetic code as string, or null>, '
        '"items": [{"raw_text": <str>, "parsed_name": <str>, '
        '"quantity": <number>, "unit_price": <number|null>, '
        '"total": <number|null>, "confidence": <number 0-1>}]}. '
        "Extract only food and grocery items; skip taxes, subtotals, and "
        "discount lines. Numeric values must be JSON numbers using a dot "
        "decimal separator regardless of the receipt's locale (so write "
        '`3.98`, not `3,98`). For `currency`, return the ISO 4217 code '
        '(e.g. "USD", "EUR", "GBP", "RUB", "JPY") inferred from currency '
        "symbols or context on the receipt, or null if you can't tell. "
        f"The receipt text was OCR'd with Tesseract language code "
        f"'{language}', so item names may be in that language — preserve "
        "their original script in `parsed_name` rather than translating to "
        f"English.\n\nReceipt text:\n{raw_text}"
    )


def _coerce_llm_result(data: dict, raw_text: str) -> ReceiptData:
    items_raw = data.get("items") or []
    lines: list[ParsedLine] = []
    for entry in items_raw:
        lines.append(
            ParsedLine(
                raw_text=str(entry.get("raw_text") or entry.get("parsed_name") or ""),
                parsed_name=str(entry["parsed_name"]).strip(),
                quantity=float(entry.get("quantity") or 1),
                unit_price=(
                    float(entry["unit_price"]) if entry.get("unit_price") is not None else None
                ),
                total=float(entry["total"]) if entry.get("total") is not None else None,
                confidence=max(0.0, min(1.0, float(entry.get("confidence") or 0.5))),
            )
        )

    # The LLM may return a non-ISO string ("dollars") or a symbol ("$") in
    # `currency`. We accept only the strict ISO 4217 alphabetic format here;
    # anything else is dropped, and the service layer falls back to the next
    # tier in the resolution chain.
    raw_currency = data.get("currency")
    detected_currency: str | None = None
    if isinstance(raw_currency, str):
        candidate = raw_currency.strip().upper()
        if is_valid_currency(candidate):
            detected_currency = candidate
    if detected_currency is None:
        detected_currency = detect_currency_from_text(raw_text)

    return ReceiptData(
        lines=lines,
        total=float(data["total"]) if data.get("total") is not None else None,
        retailer=(data.get("retailer") or None),
        detected_currency=detected_currency,
    )


# ---------------------------------------------------------------------------
# Deterministic regex fallback (pure — unit-tested).
# ---------------------------------------------------------------------------


# Accept either ``.`` or ``,`` as the decimal separator. Many European and
# Russian-locale receipts write ``3,98`` instead of ``3.98``; we capture
# whatever is there and normalize via ``_to_float`` before float()-ing.
_PRICE = r"(\d+[.,]\d{2})"
_QTY = r"(\d+(?:[.,]\d+)?)"
# Currency-symbol prefix that may appear before a number on a line. Matched
# but not captured; only used to allow patterns to consume them.
_CURRENCY_PREFIX = r"[$£€¥₽₹₩₺₪฿]?"
_LINE_PATTERNS = [
    # "2 x ORG BAN  $3.98" or "ORG BAN 2 @ 1.99  3.98"
    re.compile(
        rf"^\s*{_QTY}\s*x\s+(.+?)\s+{_CURRENCY_PREFIX}{_PRICE}\s*$",
        re.IGNORECASE,
    ),
    re.compile(
        rf"^\s*(.+?)\s+{_QTY}\s*@\s*{_CURRENCY_PREFIX}{_PRICE}\s+{_CURRENCY_PREFIX}{_PRICE}\s*$",
        re.IGNORECASE,
    ),
    # "ORG BAN  $3.98"
    re.compile(rf"^\s*(.+?)\s+{_CURRENCY_PREFIX}{_PRICE}\s*$"),
]
_SKIP_PATTERNS = [
    re.compile(r"subtotal|total|tax|change|balance|cash|tender|discount|coupon", re.IGNORECASE),
    re.compile(r"^-{3,}$"),
]
_TOTAL_PATTERN = re.compile(
    rf"total\s+{_CURRENCY_PREFIX}{_PRICE}", re.IGNORECASE
)


def _to_float(value: str) -> float:
    """Parse a numeric token that may use ``.`` or ``,`` as the decimal mark."""
    return float(value.replace(",", "."))


def fallback_regex_parse(raw_text: str) -> ReceiptData:
    lines: list[ParsedLine] = []
    total_value: float | None = None
    retailer: str | None = None

    for raw_line in raw_text.splitlines():
        line = raw_line.strip()
        if not line:
            continue

        if retailer is None and _looks_like_retailer(line):
            retailer = line
            continue

        if total_match := _TOTAL_PATTERN.search(line):
            total_value = _to_float(total_match.group(1))
            continue

        if any(p.search(line) for p in _SKIP_PATTERNS):
            continue

        parsed = _extract_line(line)
        if parsed is not None:
            lines.append(parsed)

    return ReceiptData(
        lines=lines,
        total=total_value,
        retailer=retailer,
        detected_currency=detect_currency_from_text(raw_text),
    )


def _looks_like_retailer(line: str) -> bool:
    # Retailer names are usually short, alphabetic-heavy, and don't contain
    # digits or currency markers.
    if len(line) > 40:
        return False
    if re.search(r"\d", line):
        return False
    if re.search(r"[$£€¥₽₹₩₺₪฿]", line):
        return False
    # Heuristic: at least two uppercase words.
    alpha_words = [w for w in line.split() if w.isalpha()]
    return len(alpha_words) >= 2 and sum(1 for w in alpha_words if w[0].isupper()) >= 2


def _extract_line(line: str) -> ParsedLine | None:
    for pattern in _LINE_PATTERNS:
        match = pattern.match(line)
        if not match:
            continue
        groups = match.groups()
        if pattern is _LINE_PATTERNS[0]:
            qty = _to_float(groups[0])
            name = groups[1].strip()
            total = _to_float(groups[2])
            unit_price = total / qty if qty else None
        elif pattern is _LINE_PATTERNS[1]:
            name = groups[0].strip()
            qty = _to_float(groups[1])
            unit_price = _to_float(groups[2])
            total = _to_float(groups[3])
        else:
            name = groups[0].strip()
            qty = 1.0
            unit_price = _to_float(groups[1])
            total = unit_price
        if not name:
            return None
        return ParsedLine(
            raw_text=line,
            parsed_name=name,
            quantity=qty,
            unit_price=unit_price,
            total=total,
            confidence=0.6,  # fallback path — moderate confidence
        )
    return None
