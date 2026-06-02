from __future__ import annotations

from datetime import date
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.components.nutrition.schemas import (
    DailyIntakeOut,
    GoalOut,
    GoalRequest,
    IntakeSummary,
    LogMealRequest,
    MealItemOut,
    MealOut,
    MealWithItems,
)
from app.components.nutrition.dependencies import get_nutrition_service
from app.components.nutrition.service import NutritionService
from app.database import get_db
from app.middleware.auth import get_current_auth_context
from app.shared.auth import AuthContext
from app.shared.exceptions import ResourceNotFoundError

router = APIRouter(tags=["nutrition"])


@router.post("/goals", response_model=GoalOut, status_code=status.HTTP_201_CREATED)
def set_goal(
    payload: GoalRequest,
    auth: AuthContext = Depends(get_current_auth_context),
    db: Session = Depends(get_db),
    service: NutritionService = Depends(get_nutrition_service),
) -> GoalOut:
    goal = service.set_goal(
        db,
        auth,
        protein_target=payload.protein_target,
        carbs_target=payload.carbs_target,
        fat_target=payload.fat_target,
        calories_target=payload.calories_target,
    )
    return GoalOut.model_validate(goal)


@router.put("/goals", response_model=GoalOut)
def update_goal(
    payload: GoalRequest,
    auth: AuthContext = Depends(get_current_auth_context),
    db: Session = Depends(get_db),
    service: NutritionService = Depends(get_nutrition_service),
) -> GoalOut:
    goal = service.set_goal(
        db,
        auth,
        protein_target=payload.protein_target,
        carbs_target=payload.carbs_target,
        fat_target=payload.fat_target,
        calories_target=payload.calories_target,
    )
    return GoalOut.model_validate(goal)


@router.get("/goals", response_model=GoalOut)
def get_goal(
    auth: AuthContext = Depends(get_current_auth_context),
    db: Session = Depends(get_db),
    service: NutritionService = Depends(get_nutrition_service),
) -> GoalOut:
    goal = service.get_goal(db, auth)
    if goal is None:
        raise ResourceNotFoundError("No nutrition goals set")
    return GoalOut.model_validate(goal)


@router.post("/meals", response_model=MealWithItems, status_code=status.HTTP_201_CREATED)
def log_meal(
    payload: LogMealRequest,
    auth: AuthContext = Depends(get_current_auth_context),
    db: Session = Depends(get_db),
    service: NutritionService = Depends(get_nutrition_service),
) -> MealWithItems:
    meal = service.log_meal(
        db,
        auth,
        meal_type=payload.meal_type,
        occurred_at=payload.occurred_at,
        notes=payload.notes,
        items=payload.items,
    )
    meal_items = service.list_meal_items(db, meal.id)
    return MealWithItems(
        **MealOut.model_validate(meal).model_dump(),
        items=[MealItemOut.model_validate(i) for i in meal_items],
    )


@router.get("/meals", response_model=list[MealWithItems])
def list_meals(
    target_date: date = Query(alias="date"),
    auth: AuthContext = Depends(get_current_auth_context),
    db: Session = Depends(get_db),
    service: NutritionService = Depends(get_nutrition_service),
) -> list[MealWithItems]:
    meals = service.list_meals_on_date(db, auth, target_date)
    result: list[MealWithItems] = []
    for m in meals:
        items = service.list_meal_items(db, m.id)
        result.append(
            MealWithItems(
                **MealOut.model_validate(m).model_dump(),
                items=[MealItemOut.model_validate(i) for i in items],
            )
        )
    return result


@router.delete(
    "/meals/{meal_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_model=None,
)
def delete_meal(
    meal_id: UUID,
    auth: AuthContext = Depends(get_current_auth_context),
    db: Session = Depends(get_db),
    service: NutritionService = Depends(get_nutrition_service),
) -> None:
    service.delete_meal(db, auth, meal_id)


@router.get("/intake/daily", response_model=DailyIntakeOut)
def daily_intake(
    target_date: date = Query(alias="date"),
    auth: AuthContext = Depends(get_current_auth_context),
    db: Session = Depends(get_db),
    service: NutritionService = Depends(get_nutrition_service),
) -> DailyIntakeOut:
    return DailyIntakeOut(**service.daily_intake(db, auth, target_date))


@router.get("/intake/summary", response_model=IntakeSummary)
def intake_summary(
    start_date: date,
    end_date: date,
    auth: AuthContext = Depends(get_current_auth_context),
    db: Session = Depends(get_db),
    service: NutritionService = Depends(get_nutrition_service),
) -> IntakeSummary:
    summary = service.intake_summary(db, auth, start_date, end_date)
    summary["days"] = [DailyIntakeOut(**d) for d in summary["days"]]
    return IntakeSummary(**summary)
