from __future__ import annotations

from uuid import UUID

from sqlalchemy.orm import Session

from app.components.receipt_parsing.mapping_cache import ReceiptMappingCache
from app.components.receipt_parsing.parser import ParsedLine, ReceiptData, ReceiptParser
from app.components.receipt_parsing.schemas import ParsedItem, ParseReceiptResponse
from app.components.user.models import Family, User
from app.config import get_settings
from app.shared.auth import AuthContext
from app.shared.currency import resolve_currency
from app.shared.ocr_language import resolve_language


class ReceiptParsingService:
    def __init__(self, parser: ReceiptParser, cache: ReceiptMappingCache) -> None:
        self._parser = parser
        self._cache = cache

    def parse_image(
        self,
        db: Session,
        actor: AuthContext,
        image_bytes: bytes,
        *,
        language_override: str | None = None,
        currency_override: str | None = None,
    ) -> ParseReceiptResponse:
        # The user's stored default applies unless this request overrode it.
        # Fall back to the system default if the user record is missing for
        # any reason (shouldn't normally happen for an authenticated request).
        user = db.get(User, actor.user_id)
        user_default_lang = user.receipt_language if user is not None else None
        language = resolve_language(
            override=language_override,
            user_default=user_default_lang,
            fallback=get_settings().tesseract_lang,
        )
        data = self._parser.parse(image_bytes, language=language)

        family = db.get(Family, actor.family_id)
        family_currency = family.currency_code if family is not None else None
        currency = resolve_currency(
            override=currency_override,
            family_default=family_currency,
            detected=data.detected_currency,
        )
        return self._enrich_with_cache(actor, data, currency)

    def _enrich_with_cache(
        self, actor: AuthContext, data: ReceiptData, currency: str
    ) -> ParseReceiptResponse:
        items: list[ParsedItem] = []
        matched = 0
        for line in data.lines:
            cached = self._cache.lookup(actor.family_id, data.retailer, line.parsed_name)
            food_type_id: UUID | None = None
            food_type_name: str | None = None
            if cached is not None:
                try:
                    food_type_id = UUID(cached["food_type_id"])
                    food_type_name = cached.get("food_name")
                    matched += 1
                except (KeyError, ValueError, TypeError):
                    food_type_id = None
            items.append(
                ParsedItem(
                    raw_text=line.raw_text,
                    parsed_name=line.parsed_name,
                    quantity=line.quantity,
                    unit_price=line.unit_price,
                    total=line.total,
                    confidence=line.confidence,
                    food_type_id=food_type_id,
                    food_type_name=food_type_name,
                )
            )
        return ParseReceiptResponse(
            items=items,
            total=data.total,
            retailer=data.retailer,
            currency=currency,
            auto_matched_count=matched,
            unmatched_count=len(items) - matched,
        )

    def save_mappings(
        self,
        actor: AuthContext,
        retailer: str | None,
        entries: list[tuple[str, UUID, str]],
    ) -> int:
        return self._cache.save_many(actor.family_id, retailer, entries)

    def delete_mapping(
        self, actor: AuthContext, retailer: str | None, parsed_name: str
    ) -> bool:
        return self._cache.delete(actor.family_id, retailer, parsed_name)

    def cache_stats(self, actor: AuthContext) -> dict:
        return self._cache.stats(actor.family_id)
