from functools import lru_cache
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "nutrition-tracker"
    environment: str = Field(default="development")

    database_url: str = Field(default="postgresql+psycopg://app:password@localhost:5432/nutrition_db")
    database_admin_url: str | None = Field(default=None)
    redis_url: str = Field(default="redis://localhost:6379/0")

    jwt_secret: str = Field(default="dev-secret-change-me")
    jwt_algorithm: str = "HS256"
    access_token_ttl_minutes: int = 15
    refresh_token_ttl_days: int = 30

    # Controls who may call POST /auth/register. See
    # components/user/component.md (Registration Modes). Dev compose
    # overrides to "open" for convenience.
    registration_mode: Literal["open", "closed", "invite"] = Field(default="open")

    bcrypt_cost: int = 12

    ollama_url: str = Field(default="http://localhost:11434")
    ollama_model: str = Field(default="qwen3:8b")

    openfoodfacts_base_url: str = "https://world.openfoodfacts.org/api/v0"
    openfoodfacts_timeout_seconds: float = 5.0

    open_prices_base_url: str = "https://prices.openfoodfacts.org/api/v1"
    open_prices_timeout_seconds: float = 5.0
    open_prices_ttl_days: int = 7

    # Government data fetchers
    usda_api_key: str | None = Field(default=None)
    usda_base_url: str = "https://api.ers.usda.gov/data/arms"
    eurostat_base_url: str = "https://ec.europa.eu/eurostat/api/dissemination/sdmx/3.0"
    rosstat_base_url: str = "https://rosstat.gov.ru/storage/mediabank"

    # PriceService configuration
    external_pricing_currencies: list[str] = Field(
        default_factory=lambda: ["USD", "EUR", "RUB", "GBP"]
    )
    pricing_match_threshold: float = 0.7
    pricing_tie_window_days: int = 30

    # paraphrase-multilingual-MiniLM-L12-v2 — covers 50+ languages including
    # Russian, Chinese, Arabic, Hebrew. Same 384-dim output as the original
    # English-only all-MiniLM-L6-v2, so existing pgvector columns and indexes
    # do not need re-sizing. Override via env if a different multilingual
    # encoder is preferred.
    embedding_model_name: str = "paraphrase-multilingual-MiniLM-L12-v2"
    embedding_dimension: int = 384

    # Category suggestions below this cosine-similarity-derived confidence
    # are dropped. The pgvector ranking always returns ``top_k`` rows
    # regardless of how distant they are, so without a floor a brand-new
    # food name (e.g. "quail" against a "Meat"/"Fish"/"Grains" taxonomy)
    # gets three confidently-presented but semantically irrelevant
    # picks. 0.35 is the rough boundary between "name shares a real
    # semantic field with the category" and "model is guessing" for
    # ``paraphrase-multilingual-MiniLM-L12-v2`` on short labels — tune
    # if the encoder changes.
    category_suggestion_min_confidence: float = 0.35

    # Two-stage retrieval: bi-encoder shortlists this many candidates,
    # the cross-encoder reranks them. Wider than the final ``top_k``
    # so the cross-encoder has room to promote a semantically relevant
    # category that the bi-encoder ranked below the visible window. Set
    # to 0 to disable reranking entirely (falls back to pure
    # bi-encoder ordering).
    category_rerank_shortlist: int = 10

    # Cross-encoder used for the rerank stage. ``BAAI/bge-reranker-
    # v2-m3`` (~568M params) is the genuinely multilingual variant —
    # ``bge-reranker-base`` is largely English-trained and fails on
    # cross-lingual short labels (e.g. Russian "перепел"). The
    # latency cost on CPU is roughly 2× the base model (~300-400 ms
    # for a 10-pair rerank vs ~150-200 ms). Override via env if the
    # cost is unacceptable in a given deployment.
    category_reranker_model_name: str = "BAAI/bge-reranker-v2-m3"

    # Final suggestions whose reranker score falls below this threshold
    # are dropped. The cross-encoder's sigmoided output is well-
    # calibrated (strong matches near 1.0, weak near 0.0), so a
    # mid-range cut works.
    category_rerank_min_confidence: float = 0.5

    bradley_terry_refit_threshold: int = 50

    # Window during which a just-compared pair will not be re-offered as
    # a suggestion. Bounds the "session" with no explicit session table
    # and keeps the heuristic + bootstrap paths from re-asking the same
    # pair while the BT refit threshold has not yet been crossed. Repeat
    # comparisons across sessions are still allowed (the user may want
    # to record a changed preference).
    suggestion_session_window_minutes: int = 60

    # Per-user ridge regression that generalises Bradley-Terry mu from
    # comparison-derived items onto the broader food catalog via name
    # embeddings. See components/recommendation/component.md (Novelty
    # Generalisation). Below ``ridge_min_training_items`` distinct food
    # types in the BT fit, the regression is skipped entirely.
    ridge_min_training_items: int = 8
    ridge_lambda: float = 1.0

    # Recipe macro-envelope cache. The constraints_hash on each row
    # invalidates immediately on template edits; the TTL is the upper
    # bound on staleness from category-assignment drift and price
    # observations changing under us.
    recipe_envelope_ttl_minutes: int = 60

    receipt_max_upload_bytes: int = 10 * 1024 * 1024

    tesseract_lang: str = "eng"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
