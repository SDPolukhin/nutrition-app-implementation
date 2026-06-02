"""Shared validation + resolution for ISO 4217 currency codes.

The same format is used for the per-family default
(``users.families.currency_code``), the per-item snapshot
(``inventory.food_items.currency_code``), and the per-request override on
``POST /parse-receipt``. The system does not maintain an exhaustive list of
ISO codes — only the format is validated. Unknown codes are accepted and
flow through; downstream display is the frontend's concern.
"""
from __future__ import annotations

import re

# Three uppercase ASCII letters — the ISO 4217 alphabetic format.
CURRENCY_PATTERN = r"^[A-Z]{3}$"
_CURRENCY_RE = re.compile(CURRENCY_PATTERN)

DEFAULT_CURRENCY = "USD"

# Best-effort mapping from currency symbols seen on receipts to ISO codes.
# Only unambiguous symbols are listed: ``$`` and ``¥`` are intentionally
# absent because they are shared across multiple currencies (USD/CAD/AUD/MXN
# for ``$``; JPY/CNY for ``¥``) and a regex fallback can't reliably
# disambiguate them. The LLM path or the family default handles those.
SYMBOL_TO_CURRENCY: dict[str, str] = {
    "€": "EUR",
    "£": "GBP",
    "₽": "RUB",
    "₹": "INR",
    "₩": "KRW",
    "₺": "TRY",
    "₪": "ILS",
    "฿": "THB",
}


def is_valid_currency(value: str) -> bool:
    return bool(_CURRENCY_RE.match(value))


def resolve_currency(
    override: str | None,
    family_default: str | None,
    detected: str | None,
    fallback: str = DEFAULT_CURRENCY,
) -> str:
    """First non-empty wins: override → family default → detected → fallback.

    ``detected`` is the currency the parser inferred from the receipt itself
    (e.g. via the LLM or a currency symbol). It ranks below the family
    default because the family preference is an explicit user choice, while
    detection is heuristic and can be wrong on poorly OCR'd receipts.
    """
    for candidate in (override, family_default, detected, fallback):
        if candidate:
            return candidate
    return DEFAULT_CURRENCY


def detect_currency_from_text(text: str) -> str | None:
    """Scan text for an unambiguous currency symbol and return its ISO code.

    Returns ``None`` if no recognized symbol is present, or if only an
    ambiguous symbol (``$``, ``¥``) is found. Order of precedence is the
    iteration order of ``SYMBOL_TO_CURRENCY``; on a receipt that mixes
    multiple symbols (rare), the first one wins.
    """
    for symbol, code in SYMBOL_TO_CURRENCY.items():
        if symbol in text:
            return code
    return None
