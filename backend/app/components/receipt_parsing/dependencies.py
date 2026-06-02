from app.components.receipt_parsing.mapping_cache import ReceiptMappingCache
from app.components.receipt_parsing.parser import ReceiptParser
from app.components.receipt_parsing.service import ReceiptParsingService
from app.redis_client import get_redis


def get_receipt_parsing_service() -> ReceiptParsingService:
    return ReceiptParsingService(
        parser=ReceiptParser(),
        cache=ReceiptMappingCache(get_redis()),
    )
