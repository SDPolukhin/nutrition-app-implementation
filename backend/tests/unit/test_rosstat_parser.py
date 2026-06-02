"""Unit tests for the Rosstat 1-CEH CSV parser.

Real Rosstat downloads were not reachable from the sandbox where the
spec was written, so the parser is exercised against synthetic CSVs
that match the documented open-data format (semicolon-delimited, UTF-8
with BOM, comma decimal separator, Cyrillic product names).
"""
from __future__ import annotations

from datetime import datetime, timezone

import pytest

from app.components.food_database.external_pricing.fetch_rosstat import (
    parse_rosstat_csv,
)

HEADER = (
    "period;region_code;region_name;product_code;product_name;price_rub\n"
)


def _csv(*lines: str, bom: bool = True) -> str:
    body = HEADER + "\n".join(lines) + "\n"
    return ("﻿" if bom else "") + body


def test_parses_kg_priced_meat_row():
    text = _csv(
        "2026-04;RU-MOW;г. Москва;01.01.01.01;Говядина (кроме бескостного мяса), кг;789,50"
    )
    rows = parse_rosstat_csv(text)
    assert len(rows) == 1
    row = rows[0]
    # 789.50 RUB per 1000 g = 78.95 RUB per 100 g
    assert row.price_per_100g == pytest.approx(78.95)
    assert row.currency_code == "RUB"
    assert row.source == "rosstat"
    assert row.region_code == "RU-MOW"
    assert row.external_code == "01.01.01.01"
    assert row.observed_at == datetime(2026, 4, 1, tzinfo=timezone.utc)


def test_parses_liter_unit_as_thousand_grams():
    text = _csv(
        "2026-04;RU-MOW;г. Москва;01.05.01.01;Молоко, л;78,40"
    )
    rows = parse_rosstat_csv(text)
    # 78.40 RUB per litre treated as per 1000 g → 7.84 RUB per 100 g
    assert rows[0].price_per_100g == pytest.approx(7.84)


def test_parses_per_100g_unit():
    text = _csv(
        "2026-04;RU-MOW;г. Москва;01.07.02.01;Печенье, 100 г;55,00"
    )
    rows = parse_rosstat_csv(text)
    # 55 RUB per 100 g → 55 RUB per 100 g (no conversion)
    assert rows[0].price_per_100g == pytest.approx(55.0)


def test_parses_per_gram_unit():
    text = _csv(
        "2026-04;RU-MOW;г. Москва;01.09.01.01;Шафран, г;1500,00"
    )
    rows = parse_rosstat_csv(text)
    # 1500 RUB per gram → 150000 RUB per 100 g
    assert rows[0].price_per_100g == pytest.approx(150000.0)


def test_skips_unconvertible_unit():
    # "шт" (pieces) cannot be converted to grams without a per-item weight
    text = _csv(
        "2026-04;RU-MOW;г. Москва;01.04.01.01;Яйца куриные, 10 шт;120,00"
    )
    rows = parse_rosstat_csv(text)
    assert rows == []


def test_skips_malformed_price():
    text = _csv(
        "2026-04;RU-MOW;г. Москва;01.01.01.01;Говядина, кг;not-a-number"
    )
    rows = parse_rosstat_csv(text)
    assert rows == []


def test_skips_malformed_period():
    text = _csv(
        "2026/04;RU-MOW;г. Москва;01.01.01.01;Говядина, кг;789,50"
    )
    rows = parse_rosstat_csv(text)
    assert rows == []


def test_handles_no_bom():
    text = _csv(
        "2026-04;RU-MOW;г. Москва;01.01.01.01;Говядина, кг;789,50",
        bom=False,
    )
    rows = parse_rosstat_csv(text)
    assert len(rows) == 1


def test_handles_multiple_rows_and_regions():
    text = _csv(
        "2026-04;RU-MOW;г. Москва;01.01.01.01;Говядина, кг;789,50",
        "2026-04;RU-SPE;г. Санкт-Петербург;01.01.01.01;Говядина, кг;712,20",
    )
    rows = parse_rosstat_csv(text)
    assert len(rows) == 2
    regions = {r.region_code for r in rows}
    assert regions == {"RU-MOW", "RU-SPE"}


def test_rejects_missing_required_column():
    text = "period;product_code;price_rub\n2026-04;X;100,00\n"
    with pytest.raises(RuntimeError, match="missing required columns"):
        parse_rosstat_csv(text)
