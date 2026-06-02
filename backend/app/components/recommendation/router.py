from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.components.recommendation.schemas import (
    FitResponse,
    MealBreakdown,
    MealComponentOut,
    PreferenceScoreOut,
    RecommendedMeal,
    RecommendRequest,
    RecommendResponse,
    RegressionDiagnosticOut,
    SuggestionPairOut,
    SuggestionResponseRequest,
)
from app.components.recommendation.dependencies import get_recommendation_service
from app.components.recommendation.service import RecommendationService
from app.database import get_db
from app.middleware.auth import get_current_auth_context
from app.shared.auth import AuthContext
from app.shared.exceptions import ResourceNotFoundError

router = APIRouter(tags=["recommendation"])


@router.post(
    "/preferences/suggestion-response", status_code=status.HTTP_201_CREATED
)
def suggestion_response(
    payload: SuggestionResponseRequest,
    auth: AuthContext = Depends(get_current_auth_context),
    db: Session = Depends(get_db),
    service: RecommendationService = Depends(get_recommendation_service),
) -> dict:
    service.record_suggestion_response(
        db,
        auth,
        food_a_id=payload.food_a_id,
        food_a_type=payload.food_a_type,
        food_b_id=payload.food_b_id,
        food_b_type=payload.food_b_type,
        chosen_food_id=payload.chosen_food_id,
    )
    return {"status": "recorded"}


@router.get("/preferences/suggestions", response_model=SuggestionPairOut)
def next_suggestion(
    auth: AuthContext = Depends(get_current_auth_context),
    db: Session = Depends(get_db),
    service: RecommendationService = Depends(get_recommendation_service),
) -> SuggestionPairOut:
    pair = service.next_suggestion_pair(db, auth)
    if pair is None:
        raise ResourceNotFoundError("Not enough consumption history for a suggestion")
    return SuggestionPairOut(food_a=pair[0], food_b=pair[1], pair_kind=pair[2])


@router.post("/preferences/fit", response_model=FitResponse)
def fit_model(
    auth: AuthContext = Depends(get_current_auth_context),
    db: Session = Depends(get_db),
    service: RecommendationService = Depends(get_recommendation_service),
) -> FitResponse:
    total_items, iterations, regression_items = service.fit(db, auth)
    return FitResponse(
        total_items=total_items,
        iterations=iterations,
        regression_items=regression_items,
    )


@router.get("/preferences/regression", response_model=RegressionDiagnosticOut)
def regression_diagnostic(
    auth: AuthContext = Depends(get_current_auth_context),
    db: Session = Depends(get_db),
    service: RecommendationService = Depends(get_recommendation_service),
) -> RegressionDiagnosticOut:
    row = service.regression_diagnostic(db, auth)
    if row is None:
        raise ResourceNotFoundError("No regression model fitted for this user yet")
    return RegressionDiagnosticOut(
        n_training_items=row.n_training_items,
        r2_in_sample=row.r2_in_sample,
        ridge_lambda=row.ridge_lambda,
        feature_dim=row.feature_dim,
        model_name=row.model_name,
        last_fit_timestamp=row.last_fit_timestamp.isoformat(),
    )


@router.get("/preferences/{food_id}", response_model=PreferenceScoreOut)
def get_preference(
    food_id: UUID,
    auth: AuthContext = Depends(get_current_auth_context),
    db: Session = Depends(get_db),
    service: RecommendationService = Depends(get_recommendation_service),
) -> PreferenceScoreOut:
    return PreferenceScoreOut(
        food_id=food_id,
        preference_score=service.preference_score(db, auth, food_id),
    )


@router.post("/recommend", response_model=RecommendResponse)
def recommend(
    payload: RecommendRequest,
    auth: AuthContext = Depends(get_current_auth_context),
    db: Session = Depends(get_db),
    service: RecommendationService = Depends(get_recommendation_service),
) -> RecommendResponse:
    previous_meals_today = [m.model_dump() for m in payload.previous_meals_today]
    currency, results = service.recommend(
        db,
        auth,
        meal_type=payload.meal_type,
        previous_meals_today=previous_meals_today,
    )
    meals: list[RecommendedMeal] = []
    for r in results:
        meals.append(
            RecommendedMeal(
                components=[MealComponentOut(**c) for c in r["components"]],
                totals=MealBreakdown(**r["totals"]),
                total_cost=r["total_cost"],
                preference_score=r["preference_score"],
                deviations=r["deviations"],
            )
        )
    return RecommendResponse(currency=currency, recommendations=meals)
