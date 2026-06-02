"""FastAPI dependency factory — see food_database/dependencies.py for
the rationale.
"""
from app.components.recipe_management.service import RecipeManagementService


def get_recipe_management_service() -> RecipeManagementService:
    return RecipeManagementService()
