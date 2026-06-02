from __future__ import annotations

import pytest

from app.shared.ocr_language import (
    DEFAULT_LANGUAGE,
    is_valid_language,
    resolve_language,
)


def test_resolve_prefers_override() -> None:
    assert resolve_language("rus", "eng", "eng") == "rus"


def test_resolve_falls_back_to_user_default_when_no_override() -> None:
    assert resolve_language(None, "rus", "eng") == "rus"


def test_resolve_falls_back_to_system_default_when_user_unset() -> None:
    assert resolve_language(None, None, "eng") == "eng"


def test_resolve_treats_empty_strings_as_unset() -> None:
    # Pydantic regex validation rejects "" at the API edge, but the resolver
    # should still degrade gracefully if an empty string sneaks through.
    assert resolve_language("", "", "") == DEFAULT_LANGUAGE
    assert resolve_language("", "rus", "eng") == "rus"


@pytest.mark.parametrize("code", ["eng", "rus", "chi_sim", "eng+rus", "deu+fra+spa"])
def test_is_valid_language_accepts_tesseract_style_codes(code: str) -> None:
    assert is_valid_language(code) is True


@pytest.mark.parametrize(
    "code",
    [
        "",                       # empty
        "ENG",                    # uppercase not allowed
        "en-US",                  # hyphens not allowed (BCP-47 style)
        "eng rus",                # spaces not allowed
        "a" * 17,                 # too long
        "eng;rm -rf /",           # injection attempt
    ],
)
def test_is_valid_language_rejects_bad_codes(code: str) -> None:
    assert is_valid_language(code) is False
