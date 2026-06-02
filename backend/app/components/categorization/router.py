from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, status
from sqlalchemy.orm import Session

from app.components.categorization.schemas import (
    AssignFoodRequest,
    AssignmentOut,
    CategoryNode,
    CategoryOut,
    CreateCategoryRequest,
    SuggestedCategory,
    SuggestionRequest,
    SuggestionResponse,
    UpdateCategoryRequest,
)
from app.components.categorization.dependencies import get_categorization_service
from app.components.categorization.service import CategorizationService
from app.components.categorization.tree import CategoryNode as TreeNode
from app.database import get_db
from app.middleware.auth import get_current_auth_context
from app.shared.auth import AuthContext

router = APIRouter(tags=["categorization"])


def _to_pydantic(node: TreeNode) -> CategoryNode:
    return CategoryNode(
        id=node.id,
        name=node.name,
        parent_category_id=node.parent_id,
        children=[_to_pydantic(c) for c in node.children],
    )


@router.post(
    "/categories",
    response_model=CategoryOut,
    status_code=status.HTTP_201_CREATED,
)
def create_category(
    payload: CreateCategoryRequest,
    background_tasks: BackgroundTasks,
    auth: AuthContext = Depends(get_current_auth_context),
    db: Session = Depends(get_db),
    service: CategorizationService = Depends(get_categorization_service),
) -> CategoryOut:
    category = service.create_category(
        db, auth, name=payload.name, parent_category_id=payload.parent_category_id
    )
    # LLM prototype generation runs after the response is flushed —
    # the call can take 1–3 s on Ollama and we don't want the user
    # waiting for it. Failure is silently absorbed (logged) by the
    # service so a slow / unreachable Ollama doesn't surface here.
    background_tasks.add_task(
        service.enrich_category_prototypes, category.id, category.name
    )
    return CategoryOut.model_validate(category)


@router.get("/categories", response_model=list[CategoryNode])
def list_categories(
    auth: AuthContext = Depends(get_current_auth_context),
    db: Session = Depends(get_db),
    service: CategorizationService = Depends(get_categorization_service),
) -> list[CategoryNode]:
    return [_to_pydantic(root) for root in service.list_forest(db, auth)]


@router.put("/categories/{category_id}", response_model=CategoryOut)
def update_category(
    category_id: UUID,
    payload: UpdateCategoryRequest,
    background_tasks: BackgroundTasks,
    auth: AuthContext = Depends(get_current_auth_context),
    db: Session = Depends(get_db),
    service: CategorizationService = Depends(get_categorization_service),
) -> CategoryOut:
    category = service.update_category(
        db,
        auth,
        category_id,
        name=payload.name,
        parent_category_id=payload.parent_category_id,
    )
    # ``update_category`` already dropped any stale prototype rows
    # (they were generated against the old name). Schedule a fresh
    # enrichment pass against the new name, in the background — same
    # rationale as create_category.
    if payload.name is not None:
        background_tasks.add_task(
            service.enrich_category_prototypes, category.id, category.name
        )
    return CategoryOut.model_validate(category)


@router.delete(
    "/categories/{category_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_model=None,
)
def delete_category(
    category_id: UUID,
    auth: AuthContext = Depends(get_current_auth_context),
    db: Session = Depends(get_db),
    service: CategorizationService = Depends(get_categorization_service),
) -> None:
    service.delete_category(db, auth, category_id)


# Cap on how many categories to enqueue for prototype enrichment per
# suggest call. Ollama serialises inference, so a 50-category family
# would otherwise queue 50 minute-long jobs at once. We trickle them in
# over multiple suggest calls; the next pass picks up the rest.
_PROTOTYPE_ENRICHMENT_BATCH = 3


@router.post("/categories/suggest", response_model=SuggestionResponse)
def suggest_category(
    payload: SuggestionRequest,
    background_tasks: BackgroundTasks,
    auth: AuthContext = Depends(get_current_auth_context),
    db: Session = Depends(get_db),
    service: CategorizationService = Depends(get_categorization_service),
) -> SuggestionResponse:
    suggestions = service.suggest(
        db, auth, food_name=payload.food_name, top_k=payload.top_k
    )
    # Lazy enrichment: categories created before this mechanism existed
    # (or whose previous enrichment failed) only have their index-0
    # name row. Schedule a bounded batch of background generations so
    # subsequent suggest calls benefit from the multi-prototype
    # ranking, without flooding Ollama.
    for category_id, name in service.categories_missing_prototypes(
        db, auth.family_id
    )[:_PROTOTYPE_ENRICHMENT_BATCH]:
        background_tasks.add_task(
            service.enrich_category_prototypes, category_id, name
        )
    return SuggestionResponse(
        suggestions=[SuggestedCategory(**s) for s in suggestions]
    )


@router.post(
    "/categories/assign",
    response_model=AssignmentOut,
    status_code=status.HTTP_201_CREATED,
)
def assign_food(
    payload: AssignFoodRequest,
    auth: AuthContext = Depends(get_current_auth_context),
    db: Session = Depends(get_db),
    service: CategorizationService = Depends(get_categorization_service),
) -> AssignmentOut:
    assignment = service.assign_food_to_category(
        db, auth, food_type_id=payload.food_type_id, category_id=payload.category_id
    )
    return AssignmentOut.model_validate(assignment)


@router.get("/categories/{category_id}/foods", response_model=list[UUID])
def list_foods(
    category_id: UUID,
    auth: AuthContext = Depends(get_current_auth_context),
    db: Session = Depends(get_db),
    service: CategorizationService = Depends(get_categorization_service),
) -> list[UUID]:
    return service.list_foods_in_category(db, auth, category_id)


@router.get("/foods/{food_type_id}/category", response_model=CategoryOut | None)
def get_food_category(
    food_type_id: UUID,
    auth: AuthContext = Depends(get_current_auth_context),
    db: Session = Depends(get_db),
    service: CategorizationService = Depends(get_categorization_service),
) -> CategoryOut | None:
    """Return the active family's category assignment for the given food,
    or null if none exists. Used by the food detail page to surface the
    current assignment alongside the assignment picker.
    """
    category = service.get_category_for_food(db, auth, food_type_id)
    if category is None:
        return None
    return CategoryOut.model_validate(category)
