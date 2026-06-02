import os

# Force deterministic test settings before anything reads Settings().
os.environ.setdefault("JWT_SECRET", "test-secret-for-unit-tests-only-do-not-use-in-production")
os.environ.setdefault("DATABASE_URL", "postgresql+psycopg://app:password@localhost:5432/test_db")
os.environ.setdefault("REDIS_URL", "redis://localhost:6379/15")
os.environ.setdefault("BCRYPT_COST", "4")  # fast hashing for tests


import pytest  # noqa: E402

from app.config import get_settings  # noqa: E402


@pytest.fixture(autouse=True)
def _reset_settings_cache() -> None:
    get_settings.cache_clear()
    yield
