from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class CategoryNode(BaseModel):
    id: UUID
    name: str
    parent_category_id: UUID | None
    children: list[CategoryNode] = []


CategoryNode.model_rebuild()


class CreateCategoryRequest(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    parent_category_id: UUID | None = None


class UpdateCategoryRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    parent_category_id: UUID | None = None


class CategoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    family_id: UUID
    name: str
    parent_category_id: UUID | None
    created_at: datetime


class SuggestionRequest(BaseModel):
    food_name: str = Field(min_length=1, max_length=200)
    description: str | None = None
    top_k: int = Field(default=3, ge=1, le=10)


class SuggestedCategory(BaseModel):
    category_id: UUID
    name: str
    path: str
    confidence: float


class SuggestionResponse(BaseModel):
    suggestions: list[SuggestedCategory]


class AssignFoodRequest(BaseModel):
    food_type_id: UUID
    category_id: UUID


class AssignmentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    food_type_id: UUID
    family_id: UUID
    category_id: UUID
    assigned_at: datetime
