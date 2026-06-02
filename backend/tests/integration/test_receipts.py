"""Receipt parsing: OCR + LLM (faked), mapping cache, idempotent re-parse.

The interesting invariant: once the user maps a parsed item to a known
food once, re-uploading the same receipt resolves it automatically
without going through the LLM again (the mapping cache is hit). This
is what the spec calls out in components/receipt-parsing/component.md.
"""
from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from tests.integration.factories import register_user
from tests.integration.fakes import FakeOCR, FakeOllama


def _llm_response_with_one_item() -> dict:
    return {
        "retailer": "Whole Foods",
        "total": 3.98,
        "items": [
            {
                "raw_text": "ORG BAN",
                "parsed_name": "Organic Bananas",
                "quantity": 1,
                "unit_price": 3.98,
                "total": 3.98,
                "confidence": 0.95,
            }
        ],
    }


def test_parse_receipt_returns_llm_parsed_items(
    client: TestClient, fake_ocr: FakeOCR, fake_ollama: FakeOllama
) -> None:
    user = register_user(client)
    fake_ocr.next_text = "ORG BAN  $3.98\nTotal $3.98"
    fake_ollama.next_response = _llm_response_with_one_item()

    r = client.post(
        "/parse-receipt",
        files={"file": ("r.png", b"fake-png-bytes", "image/png")},
        headers={"Authorization": f"Bearer {user.access_token}", "X-Family-Id": str(user.family_id)},
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["retailer"] == "Whole Foods"
    assert len(body["items"]) == 1
    assert body["items"][0]["parsed_name"] == "Organic Bananas"
    # No prior mapping; the item is unmatched.
    assert body["unmatched_count"] == 1
    assert body["auto_matched_count"] == 0


def test_save_mapping_then_reparse_auto_matches(
    client: TestClient, fake_ocr: FakeOCR, fake_ollama: FakeOllama
) -> None:
    user = register_user(client)
    food = client.post(
        "/foods",
        json={
            "name": "Organic Bananas",
            "protein_per_100g": 1,
            "carbs_per_100g": 23,
            "fat_per_100g": 0,
            "calories_per_100g": 89,
        },
        headers=user.headers(),
    ).json()

    fake_ocr.next_text = "ORG BAN  $3.98\nTotal $3.98"
    fake_ollama.next_response = _llm_response_with_one_item()

    r1 = client.post(
        "/parse-receipt",
        files={"file": ("r.png", b"img", "image/png")},
        headers={"Authorization": f"Bearer {user.access_token}", "X-Family-Id": str(user.family_id)},
    )
    r1.raise_for_status()
    parsed_name = r1.json()["items"][0]["parsed_name"]

    save = client.post(
        "/parse-receipt/mappings",
        json={
            "retailer": "Whole Foods",
            "mappings": [
                {
                    "parsed_name": parsed_name,
                    "food_type_id": food["id"],
                    "food_name": food["name"],
                }
            ],
        },
        headers=user.headers(),
    )
    assert save.status_code == 201
    assert save.json()["saved"] == 1

    # Re-parse the same receipt. The mapping cache resolves the item
    # to the saved food, so the response now reports auto_matched.
    r2 = client.post(
        "/parse-receipt",
        files={"file": ("r.png", b"img", "image/png")},
        headers={"Authorization": f"Bearer {user.access_token}", "X-Family-Id": str(user.family_id)},
    )
    r2.raise_for_status()
    body = r2.json()
    assert body["auto_matched_count"] == 1
    assert body["items"][0]["food_type_id"] == food["id"]


def test_cache_stats_reports_saved_mappings(
    client: TestClient, fake_ocr: FakeOCR, fake_ollama: FakeOllama
) -> None:
    user = register_user(client)
    food = client.post(
        "/foods",
        json={
            "name": "Whole Milk 1L",
            "protein_per_100g": 3,
            "carbs_per_100g": 5,
            "fat_per_100g": 3,
            "calories_per_100g": 60,
        },
        headers=user.headers(),
    ).json()

    client.post(
        "/parse-receipt/mappings",
        json={
            "retailer": "Tesco",
            "mappings": [
                {
                    "parsed_name": "WHL MLK",
                    "food_type_id": food["id"],
                    "food_name": food["name"],
                }
            ],
        },
        headers=user.headers(),
    ).raise_for_status()

    stats = client.get(
        "/parse-receipt/cache-stats", headers=user.headers()
    ).json()
    assert stats["total_mappings"] == 1
    assert stats["by_retailer"].get("tesco") == 1
