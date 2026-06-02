from __future__ import annotations

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from app.components.receipt_parsing.dependencies import get_receipt_parsing_service
from app.components.receipt_parsing.schemas import (
    CacheStats,
    DeleteMappingRequest,
    ParseReceiptResponse,
    SaveMappingsRequest,
)
from app.components.receipt_parsing.service import ReceiptParsingService
from app.config import get_settings
from app.database import get_db
from app.middleware.auth import get_current_auth_context
from app.shared.auth import AuthContext
from app.shared.currency import CURRENCY_PATTERN
from app.shared.ocr_language import LANGUAGE_PATTERN

router = APIRouter(prefix="/parse-receipt", tags=["receipt-parsing"])


@router.post("", response_model=ParseReceiptResponse)
async def parse_receipt(
    file: UploadFile = File(...),
    language: str | None = Form(default=None, pattern=LANGUAGE_PATTERN),
    currency: str | None = Form(default=None, pattern=CURRENCY_PATTERN),
    auth: AuthContext = Depends(get_current_auth_context),
    db: Session = Depends(get_db),
    service: ReceiptParsingService = Depends(get_receipt_parsing_service),
) -> ParseReceiptResponse:
    settings = get_settings()
    data = await file.read()
    if len(data) > settings.receipt_max_upload_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File exceeds {settings.receipt_max_upload_bytes} bytes",
        )
    return service.parse_image(
        db,
        auth,
        data,
        language_override=language,
        currency_override=currency,
    )


@router.post("/mappings", status_code=status.HTTP_201_CREATED)
def save_mappings(
    payload: SaveMappingsRequest,
    auth: AuthContext = Depends(get_current_auth_context),
    service: ReceiptParsingService = Depends(get_receipt_parsing_service),
) -> dict:
    count = service.save_mappings(
        auth,
        payload.retailer,
        [(m.parsed_name, m.food_type_id, m.food_name) for m in payload.mappings],
    )
    return {"saved": count}


@router.delete(
    "/mappings",
    status_code=status.HTTP_204_NO_CONTENT,
    response_model=None,
)
def delete_mapping(
    payload: DeleteMappingRequest,
    auth: AuthContext = Depends(get_current_auth_context),
    service: ReceiptParsingService = Depends(get_receipt_parsing_service),
) -> None:
    service.delete_mapping(auth, payload.retailer, payload.parsed_name)


@router.get("/cache-stats", response_model=CacheStats)
def cache_stats(
    auth: AuthContext = Depends(get_current_auth_context),
    service: ReceiptParsingService = Depends(get_receipt_parsing_service),
) -> CacheStats:
    return CacheStats(**service.cache_stats(auth))
