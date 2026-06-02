from __future__ import annotations

from datetime import date
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.components.analytics.schemas import (
    BreakdownMode,
    CategoryFoodEntry,
    CategoryFoodsResponse,
    CostByCategoryEntry,
    CostByCategoryResponse,
    CostEfficiencyFoodEntry,
    CostEfficiencyResponse,
    NutritionByCategoryEntry,
    NutritionByCategoryResponse,
    TrendMetric,
    WasteRateCategoryEntry,
    WasteRateResponse,
    WeeklyTrendPoint,
    WeeklyTrendResponse,
)
from app.components.analytics.service import AnalyticsService
from app.database import get_db
from app.middleware.auth import get_current_auth_context
from app.shared.auth import AuthContext

router = APIRouter(tags=["analytics"])


@router.get("/dashboards/cost-by-category", response_model=CostByCategoryResponse)
def cost_by_category(
    start_date: date,
    end_date: date,
    breakdown_mode: BreakdownMode = Query(default="recipes"),
    auth: AuthContext = Depends(get_current_auth_context),
    db: Session = Depends(get_db),
    service: AnalyticsService = Depends(AnalyticsService),
) -> CostByCategoryResponse:
    data = service.cost_by_category(
        db, auth, start_date, end_date, breakdown_mode=breakdown_mode
    )
    return CostByCategoryResponse(
        total_cost=data["total_cost"],
        categories=[CostByCategoryEntry(**c) for c in data["categories"]],
    )


@router.get(
    "/dashboards/nutrition-by-category", response_model=NutritionByCategoryResponse
)
def nutrition_by_category(
    start_date: date,
    end_date: date,
    breakdown_mode: BreakdownMode = Query(default="recipes"),
    auth: AuthContext = Depends(get_current_auth_context),
    db: Session = Depends(get_db),
    service: AnalyticsService = Depends(AnalyticsService),
) -> NutritionByCategoryResponse:
    data = service.nutrition_by_category(
        db, auth, start_date, end_date, breakdown_mode=breakdown_mode
    )
    return NutritionByCategoryResponse(
        categories=[NutritionByCategoryEntry(**c) for c in data["categories"]]
    )


@router.get("/dashboards/category-foods", response_model=CategoryFoodsResponse)
def category_foods(
    start_date: date,
    end_date: date,
    category_id: UUID | None = Query(default=None),
    breakdown_mode: BreakdownMode = Query(default="recipes"),
    auth: AuthContext = Depends(get_current_auth_context),
    db: Session = Depends(get_db),
    service: AnalyticsService = Depends(AnalyticsService),
) -> CategoryFoodsResponse:
    """Foods contributing to a single category (or to the uncategorized
    bucket when ``category_id`` is omitted) over the date range.

    In ``ingredients`` mode the response lists raw constituent foods
    after expanding prepared dishes through their COOKED_INTO chain —
    the standard path for tracking down what's still uncategorized.
    """
    data = service.category_foods(
        db,
        auth,
        category_id=category_id,
        start=start_date,
        end=end_date,
        breakdown_mode=breakdown_mode,
    )
    return CategoryFoodsResponse(
        foods=[CategoryFoodEntry(**f) for f in data["foods"]]
    )


@router.get("/statistics/waste-rate", response_model=WasteRateResponse)
def waste_rate(
    start_date: date,
    end_date: date,
    auth: AuthContext = Depends(get_current_auth_context),
    db: Session = Depends(get_db),
    service: AnalyticsService = Depends(AnalyticsService),
) -> WasteRateResponse:
    data = service.waste_rate(db, auth, start_date, end_date)
    return WasteRateResponse(
        overall_waste_rate=data["overall_waste_rate"],
        by_category=[WasteRateCategoryEntry(**c) for c in data["by_category"]],
    )


@router.get("/statistics/cost-efficiency", response_model=CostEfficiencyResponse)
def cost_efficiency(
    start_date: date,
    end_date: date,
    auth: AuthContext = Depends(get_current_auth_context),
    db: Session = Depends(get_db),
    service: AnalyticsService = Depends(AnalyticsService),
) -> CostEfficiencyResponse:
    data = service.cost_efficiency(db, auth, start_date, end_date)
    return CostEfficiencyResponse(
        cost_per_calorie=data["cost_per_calorie"],
        cost_per_gram_protein=data["cost_per_gram_protein"],
        by_food=[CostEfficiencyFoodEntry(**f) for f in data["by_food"]],
    )


@router.get("/trends/weekly", response_model=WeeklyTrendResponse)
def weekly_trend(
    metric: TrendMetric = Query(default="total_cost"),
    weeks: int = Query(default=12, ge=1, le=104),
    auth: AuthContext = Depends(get_current_auth_context),
    db: Session = Depends(get_db),
    service: AnalyticsService = Depends(AnalyticsService),
) -> WeeklyTrendResponse:
    data = service.weekly_trend(db, auth, metric, weeks)
    return WeeklyTrendResponse(
        metric=data["metric"],
        weeks=[WeeklyTrendPoint(**w) for w in data["weeks"]],
    )
