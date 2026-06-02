from __future__ import annotations

from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class ParsedItem(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    raw_text: str
    parsed_name: str
    quantity: float = Field(gt=0)
    unit_price: float | None = Field(default=None, ge=0)
    total: float | None = Field(default=None, ge=0)
    confidence: float = Field(ge=0, le=1)
    food_type_id: UUID | None = None
    food_type_name: str | None = None


class ParseReceiptResponse(BaseModel):
    items: list[ParsedItem]
    total: float | None = None
    retailer: str | None = None
    currency: str  # ISO 4217 alphabetic; resolved per-receipt (override > family > detected > USD).
    auto_matched_count: int
    unmatched_count: int


class MappingEntry(BaseModel):
    parsed_name: str
    food_type_id: UUID
    food_name: str


class SaveMappingsRequest(BaseModel):
    retailer: str | None = None
    mappings: list[MappingEntry] = Field(min_length=1, max_length=500)


class DeleteMappingRequest(BaseModel):
    retailer: str | None = None
    parsed_name: str = Field(min_length=1)


class CacheStats(BaseModel):
    family_id: UUID
    total_mappings: int
    by_retailer: dict[str, int]
