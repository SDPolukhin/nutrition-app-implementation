from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.components.recipe_management.schemas import (
    ConstraintOut,
    ConstraintViolation,
    CreateTemplateRequest,
    EnvelopeAssignmentOut,
    EnvelopeResponse,
    EnvelopeVertexOut,
    NutritionPer100gOut,
    PrepareRequest,
    PrepareResponse,
    ShareResponse,
    TemplateOut,
    UpdateTemplateRequest,
    ValidateRequest,
    ValidateResponse,
)
from app.components.recipe_management.dependencies import get_recipe_management_service
from app.components.recipe_management.service import RecipeManagementService
from app.components.user.models import Family
from app.database import get_db
from app.middleware.auth import get_current_auth_context
from app.shared.auth import AuthContext
from app.shared.currency import DEFAULT_CURRENCY

router = APIRouter(prefix="/templates", tags=["recipe-management"])


def _serialize(template) -> TemplateOut:  # noqa: ANN001
    return TemplateOut(
        id=template.id,
        created_by_user_id=template.created_by_user_id,
        family_id=template.family_id,
        name=template.name,
        instructions=template.instructions,
        is_shared_with_family=template.is_shared_with_family,
        category_id=template.category_id,
        created_at=template.created_at,
        constraints=[ConstraintOut.model_validate(c) for c in template.constraints],
    )


@router.post("", response_model=TemplateOut, status_code=status.HTTP_201_CREATED)
def create_template(
    payload: CreateTemplateRequest,
    auth: AuthContext = Depends(get_current_auth_context),
    db: Session = Depends(get_db),
    service: RecipeManagementService = Depends(get_recipe_management_service),
) -> TemplateOut:
    template = service.create_template(
        db,
        auth,
        name=payload.name,
        instructions=payload.instructions,
        category_id=payload.category_id,
        constraints=payload.constraints,
    )
    return _serialize(template)


@router.get("", response_model=list[TemplateOut])
def list_templates(
    auth: AuthContext = Depends(get_current_auth_context),
    db: Session = Depends(get_db),
    service: RecipeManagementService = Depends(get_recipe_management_service),
) -> list[TemplateOut]:
    return [_serialize(t) for t in service.list_templates(db, auth)]


@router.get("/{template_id}", response_model=TemplateOut)
def get_template(
    template_id: UUID,
    auth: AuthContext = Depends(get_current_auth_context),
    db: Session = Depends(get_db),
    service: RecipeManagementService = Depends(get_recipe_management_service),
) -> TemplateOut:
    return _serialize(service.get_template(db, auth, template_id))


@router.put("/{template_id}", response_model=TemplateOut)
def update_template(
    template_id: UUID,
    payload: UpdateTemplateRequest,
    auth: AuthContext = Depends(get_current_auth_context),
    db: Session = Depends(get_db),
    service: RecipeManagementService = Depends(get_recipe_management_service),
) -> TemplateOut:
    # `model_fields_set` lets us distinguish "category_id was omitted"
    # from "category_id was explicitly set to null". The service uses
    # `category_id_set` to decide whether to touch the field at all.
    template = service.update_template(
        db,
        auth,
        template_id,
        name=payload.name,
        instructions=payload.instructions,
        category_id=payload.category_id,
        category_id_set="category_id" in payload.model_fields_set,
        constraints=payload.constraints,
    )
    return _serialize(template)


@router.delete(
    "/{template_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_model=None,
)
def delete_template(
    template_id: UUID,
    auth: AuthContext = Depends(get_current_auth_context),
    db: Session = Depends(get_db),
    service: RecipeManagementService = Depends(get_recipe_management_service),
) -> None:
    service.delete_template(db, auth, template_id)


@router.post("/{template_id}/share", response_model=ShareResponse)
def share_template(
    template_id: UUID,
    auth: AuthContext = Depends(get_current_auth_context),
    db: Session = Depends(get_db),
    service: RecipeManagementService = Depends(get_recipe_management_service),
) -> ShareResponse:
    t = service.share_template(db, auth, template_id)
    return ShareResponse(id=t.id, is_shared_with_family=t.is_shared_with_family)


@router.post("/{template_id}/validate", response_model=ValidateResponse)
def validate(
    template_id: UUID,
    payload: ValidateRequest,
    auth: AuthContext = Depends(get_current_auth_context),
    db: Session = Depends(get_db),
    service: RecipeManagementService = Depends(get_recipe_management_service),
) -> ValidateResponse:
    violations = service.validate_ingredients(db, auth, template_id, payload.ingredients)
    return ValidateResponse(
        valid=not violations,
        violations=[
            ConstraintViolation(
                category_id=v.category_id,
                actual_fraction=v.actual_fraction,
                min_fraction=v.min_fraction,
                max_fraction=v.max_fraction,
                is_required_missing=v.is_required_missing,
            )
            for v in violations
        ],
    )


@router.get("/{template_id}/envelope", response_model=EnvelopeResponse)
def get_envelope(
    template_id: UUID,
    auth: AuthContext = Depends(get_current_auth_context),
    db: Session = Depends(get_db),
    service: RecipeManagementService = Depends(get_recipe_management_service),
) -> EnvelopeResponse:
    """Return the recipe's macro-feasibility vertex set in the family currency.

    Exposed so the frontend can preview "what this recipe looks like
    nutritionally" without going through the recommend flow. The set is
    the same one the recommender expands into Candidates internally.
    """
    family = db.get(Family, auth.family_id)
    currency = family.currency_code if family is not None else DEFAULT_CURRENCY
    region = family.region_code if family is not None else None

    vertices = service.get_or_refresh_envelope(
        db, auth, template_id, currency=currency, region=region
    )
    return EnvelopeResponse(
        template_id=template_id,
        currency_code=currency,
        vertices=[
            EnvelopeVertexOut(
                label=v.label,
                protein_per_100g=v.protein_per_100g,
                carbs_per_100g=v.carbs_per_100g,
                fat_per_100g=v.fat_per_100g,
                calories_per_100g=v.calories_per_100g,
                cost_per_100g=v.cost_per_100g,
                assignments=[
                    EnvelopeAssignmentOut(
                        category_id=a.category_id,
                        fraction=a.fraction,
                        suggested_food_type_id=a.suggested_food_type_id,
                        suggested_food_name=a.suggested_food_name,
                    )
                    for a in v.assignments
                ],
            )
            for v in vertices
        ],
    )


@router.post(
    "/{template_id}/prepare",
    response_model=PrepareResponse,
    status_code=status.HTTP_201_CREATED,
)
def prepare(
    template_id: UUID,
    payload: PrepareRequest,
    auth: AuthContext = Depends(get_current_auth_context),
    db: Session = Depends(get_db),
    service: RecipeManagementService = Depends(get_recipe_management_service),
) -> PrepareResponse:
    result = service.prepare_dish(
        db, auth, template_id, payload.ingredients, payload.total_weight_grams
    )
    return PrepareResponse(
        food_type_id=result.food_type_id,
        food_item_id=result.food_item_id,
        name=result.name,
        total_weight_grams=result.total_weight_grams,
        nutrition_per_100g=NutritionPer100gOut(
            protein=int(round(result.nutrition_per_100g["protein"])),
            carbs=int(round(result.nutrition_per_100g["carbs"])),
            fat=int(round(result.nutrition_per_100g["fat"])),
            calories=int(round(result.nutrition_per_100g["calories"])),
        ),
    )
