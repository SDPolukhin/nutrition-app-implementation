"""Unit tests for the LLM-driven category prototype generator.

The real Ollama call is faked via a stub ``httpx.Client``-like object —
same approach the receipt-parsing tests use. We only assert on the
shape of the call (URL, payload model name, prompt content) and the
parser's robustness to garbage responses.
"""
from __future__ import annotations

import json
from dataclasses import dataclass

import httpx
import pytest

from app.components.categorization.prototypes import generate_prototypes


@dataclass
class _FakeResponse:
    status_code: int
    body: dict

    def json(self) -> dict:
        return self.body


class _FakeClient:
    def __init__(self, response: _FakeResponse | Exception) -> None:
        self._response = response
        self.last_url: str | None = None
        self.last_payload: dict | None = None

    def post(self, url: str, *, json: dict, timeout: float) -> _FakeResponse:  # noqa: A002
        self.last_url = url
        self.last_payload = json
        if isinstance(self._response, Exception):
            raise self._response
        return self._response


def _ollama_payload(examples: list[str]) -> _FakeResponse:
    return _FakeResponse(
        status_code=200,
        body={"response": json.dumps({"examples": examples})},
    )


def test_parses_valid_examples() -> None:
    client = _FakeClient(_ollama_payload(["beef", "pork", "chicken"]))
    result = generate_prototypes("meat", n=8, http_client=client)
    assert result.examples == ["beef", "pork", "chicken"]


def test_calls_generate_endpoint_with_configured_model() -> None:
    client = _FakeClient(_ollama_payload(["x"]))
    generate_prototypes("meat", http_client=client)
    assert client.last_url is not None
    assert client.last_url.endswith("/api/generate")
    assert client.last_payload is not None
    # Default in tests/conftest.py / config.py.
    assert client.last_payload["model"]
    assert client.last_payload["stream"] is False
    assert client.last_payload["format"] == "json"
    assert "meat" in client.last_payload["prompt"]


def test_returns_empty_on_http_error() -> None:
    client = _FakeClient(httpx.ConnectError("ollama-down"))
    result = generate_prototypes("meat", http_client=client)
    assert result.examples == []


def test_returns_empty_on_non_200() -> None:
    client = _FakeClient(_FakeResponse(status_code=503, body={}))
    result = generate_prototypes("meat", http_client=client)
    assert result.examples == []


def test_returns_empty_on_malformed_json() -> None:
    client = _FakeClient(
        _FakeResponse(status_code=200, body={"response": "not-json{"})
    )
    result = generate_prototypes("meat", http_client=client)
    assert result.examples == []


def test_returns_empty_when_examples_missing() -> None:
    client = _FakeClient(
        _FakeResponse(status_code=200, body={"response": json.dumps({})})
    )
    result = generate_prototypes("meat", http_client=client)
    assert result.examples == []


def test_filters_non_string_and_whitespace_items() -> None:
    client = _FakeClient(
        _FakeResponse(
            status_code=200,
            body={
                "response": json.dumps(
                    {"examples": ["beef", "", "   ", 42, None, "pork"]}
                )
            },
        )
    )
    result = generate_prototypes("meat", n=8, http_client=client)
    assert result.examples == ["beef", "pork"]


def test_drops_duplicate_of_category_name() -> None:
    # Index 0 already covers the bare name; an LLM echoing it would
    # produce a duplicate vector that wastes a slot.
    client = _FakeClient(
        _FakeResponse(
            status_code=200,
            body={"response": json.dumps({"examples": ["Meat", "beef"]})},
        )
    )
    result = generate_prototypes("meat", http_client=client)
    assert result.examples == ["beef"]


def test_caps_at_requested_n() -> None:
    client = _FakeClient(
        _FakeResponse(
            status_code=200,
            body={
                "response": json.dumps(
                    {"examples": [f"item{i}" for i in range(20)]}
                )
            },
        )
    )
    result = generate_prototypes("meat", n=5, http_client=client)
    assert len(result.examples) == 5


@pytest.mark.parametrize("name", ["meat", "мясо", "肉"])
def test_includes_category_name_in_prompt_verbatim(name: str) -> None:
    client = _FakeClient(_ollama_payload(["x"]))
    generate_prototypes(name, http_client=client)
    assert client.last_payload is not None
    assert name in client.last_payload["prompt"]
