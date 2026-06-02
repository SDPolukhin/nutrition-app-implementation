"""Locale resolution from incoming HTTP requests.

The backend's only locale-aware surface today is per-food display names
(``food_db.food_types.name_translations``). This module resolves the
request's ``Accept-Language`` header to a short language code that
matches the keys in those JSONB blobs (``"en"``, ``"ru"``).

We intentionally do **not** pull a heavier dependency (e.g. ``babel``)
for what is currently a two-language decision. If the supported locale
set grows, swap ``SUPPORTED_LOCALES`` here and consider migrating to a
proper Accept-Language parser.
"""
from __future__ import annotations

from fastapi import Header

SUPPORTED_LOCALES: tuple[str, ...] = ("en", "ru")
DEFAULT_LOCALE = "en"


def resolve_locale(accept_language: str | None) -> str:
    """Return the first supported locale from an Accept-Language header.

    Falls back to ``DEFAULT_LOCALE`` if the header is missing or names
    only unsupported locales. Parses just the language subtag (``ru-RU``
    → ``ru``) and ignores quality values — the order in the header is
    the client's preference order, which is all we need.
    """
    if not accept_language:
        return DEFAULT_LOCALE
    for raw in accept_language.split(","):
        tag = raw.strip().split(";", 1)[0].strip()
        if not tag:
            continue
        lang = tag.split("-", 1)[0].lower()
        if lang in SUPPORTED_LOCALES:
            return lang
    return DEFAULT_LOCALE


def get_locale(accept_language: str | None = Header(default=None)) -> str:
    """FastAPI dependency exposing the resolved request locale."""
    return resolve_locale(accept_language)
