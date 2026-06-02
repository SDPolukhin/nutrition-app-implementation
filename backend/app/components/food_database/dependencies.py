"""FastAPI dependency factory.

The router can't use ``Depends(FoodDatabaseService)`` directly: FastAPI
introspects the class's ``__init__`` and tries to bind every parameter
as a request param. ``OpenFoodFactsClient | None`` isn't a Pydantic
type, so /openapi.json generation crashes. A bare factory function
sidesteps the introspection.
"""
from app.components.food_database.service import FoodDatabaseService


def get_food_database_service() -> FoodDatabaseService:
    return FoodDatabaseService()
