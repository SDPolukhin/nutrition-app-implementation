"""FastAPI dependency factory — see food_database/dependencies.py for
the rationale (Depends(SomeClass) breaks /openapi.json when __init__
has non-Pydantic typed params).
"""
from app.components.categorization.service import CategorizationService


def get_categorization_service() -> CategorizationService:
    return CategorizationService()
