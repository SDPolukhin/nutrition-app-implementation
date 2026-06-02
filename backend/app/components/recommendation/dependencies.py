"""FastAPI dependency factory — see food_database/dependencies.py for
the rationale.
"""
from app.components.recommendation.service import RecommendationService


def get_recommendation_service() -> RecommendationService:
    return RecommendationService()
