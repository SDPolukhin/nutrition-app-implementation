from __future__ import annotations

import pytest

from app.shared.currency import (
    DEFAULT_CURRENCY,
    detect_currency_from_text,
    is_valid_currency,
    resolve_currency,
)


# ---------- format validation ----------


@pytest.mark.parametrize("code", ["USD", "EUR", "GBP", "RUB", "JPY", "XAU"])
def test_is_valid_currency_accepts_iso_4217_alphabetic(code: str) -> None:
    assert is_valid_currency(code) is True


@pytest.mark.parametrize(
    "code",
    [
        "",          # empty
        "us",        # too short
        "USDT",      # too long
        "usd",       # lowercase not allowed
        "US1",       # digit
        "US$",       # symbol
        "EU R",      # space
    ],
)
def test_is_valid_currency_rejects_bad_codes(code: str) -> None:
    assert is_valid_currency(code) is False


# ---------- resolution precedence ----------


def test_resolve_prefers_override() -> None:
    assert resolve_currency("EUR", "USD", "GBP") == "EUR"


def test_resolve_falls_back_to_family_default_when_no_override() -> None:
    assert resolve_currency(None, "EUR", "GBP") == "EUR"


def test_resolve_uses_detection_only_after_family_default() -> None:
    # Family explicit setting wins over heuristic detection from the receipt.
    assert resolve_currency(None, "USD", "EUR") == "USD"


def test_resolve_falls_back_to_detection_when_family_unset() -> None:
    assert resolve_currency(None, None, "EUR") == "EUR"


def test_resolve_falls_back_to_system_default_when_all_unset() -> None:
    assert resolve_currency(None, None, None) == DEFAULT_CURRENCY


def test_resolve_treats_empty_strings_as_unset() -> None:
    # Pydantic regex validation rejects "" at the API edge, but the resolver
    # still handles it gracefully if an empty string sneaks through.
    assert resolve_currency("", "", "") == DEFAULT_CURRENCY
    assert resolve_currency("", "RUB", "") == "RUB"


# ---------- symbol detection ----------


@pytest.mark.parametrize(
    "text,expected",
    [
        ("Total: 12,50 €", "EUR"),
        ("Bread £3.50", "GBP"),
        ("Молоко 80₽", "RUB"),
        ("Bread ₹120", "INR"),
        ("Lunch ₩8000", "KRW"),
    ],
)
def test_detect_currency_from_text_recognizes_unambiguous_symbols(
    text: str, expected: str
) -> None:
    assert detect_currency_from_text(text) == expected


def test_detect_currency_from_text_returns_none_for_ambiguous_symbols() -> None:
    # ``$`` could be USD/CAD/AUD/MXN/etc. — intentionally not mapped.
    assert detect_currency_from_text("Total $12.50") is None
    # ``¥`` is shared by JPY and CNY — also not mapped.
    assert detect_currency_from_text("Total ¥1200") is None


def test_detect_currency_from_text_returns_none_when_no_symbol() -> None:
    assert detect_currency_from_text("ORG BAN 3.98\nWHL MLK 4.49") is None
