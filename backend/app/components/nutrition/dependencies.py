"""FastAPI dependency factory — see food_database/dependencies.py for
the rationale.
"""
from app.components.nutrition.service import NutritionService


def get_nutrition_service() -> NutritionService:
    return NutritionService()
