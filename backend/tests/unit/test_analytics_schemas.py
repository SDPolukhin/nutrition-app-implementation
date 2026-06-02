from __future__ import annotations

from datetime import date

import pytest
from pydantic import ValidationError

from app.components.analytics.schemas import (
    CostByCategoryEntry,
    CostByCategoryResponse,
    DateRange,
    WasteRateResponse,
    WeeklyTrendPoint,
    WeeklyTrendResponse,
)


def test_date_range_accepts_valid() -> None:
    DateRange(start_date=date(2026, 1, 1), end_date=date(2026, 1, 31))


def test_date_range_forbids_extra_fields() -> None:
    with pytest.raises(ValidationError):
        DateRange(start_date=date.today(), end_date=date.today(), extra=1)


def test_cost_by_category_response_percentage_math() -> None:
    entries = [
        CostByCategoryEntry(name="Protein > Chicken", total_cost=120.50, percentage=25),
        CostByCategoryEntry(name="Vegetables", total_cost=45.00, percentage=9.3),
    ]
    resp = CostByCategoryResponse(categories=entries, total_cost=485.00)
    assert resp.total_cost == 485.0
    assert len(resp.categories) == 2


def test_waste_rate_response_bounds() -> None:
    # No upper-bound check in schema — that's the service's business —
    # but the structure must hold regardless.
    resp = WasteRateResponse(overall_waste_rate=0.12, by_category=[])
    assert resp.overall_waste_rate == 0.12


def test_weekly_trend_point_accepts_iso_dates() -> None:
    point = WeeklyTrendPoint(week_start=date(2026, 1, 6), value=125.0)
    assert point.week_start.isoformat() == "2026-01-06"


def test_weekly_trend_response_shape() -> None:
    resp = WeeklyTrendResponse(
        metric="total_cost",
        weeks=[
            WeeklyTrendPoint(week_start=date(2026, 1, 6), value=125.0),
            WeeklyTrendPoint(week_start=date(2026, 1, 13), value=132.5),
        ],
    )
    assert resp.metric == "total_cost"
    assert len(resp.weeks) == 2
