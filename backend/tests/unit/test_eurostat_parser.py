"""Unit tests for the Eurostat HICP JSON-stat decoder.

The decoder is the only piece worth unit-testing in isolation — the
upsert path is covered by integration. We feed it the fixture sample
downloaded with the spec to /tmp/pricing-samples and verify the
dimensional decomposition and anchor conversion.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.components.food_database.external_pricing.eurostat_anchors import (
    DEFAULT_ANCHORS_EUR_PER_100G_2015,
    load_anchors,
)
from app.components.food_database.external_pricing.fetch_eurostat_hicp import (
    _iter_jsonstat,
    _normalise_period,
    _period_to_datetime,
)

SAMPLE = Path("/tmp/pricing-samples/eurostat-hicp-multi.json")


def _load_sample() -> dict:
    if not SAMPLE.exists():
        pytest.skip(f"Eurostat sample not present at {SAMPLE}; fetch it first")
    return json.loads(SAMPLE.read_text())


def test_jsonstat_decoding_covers_all_observations():
    payload = _load_sample()
    rows = list(_iter_jsonstat(payload))
    # 1 freq × 1 unit × 3 coicop × 3 geo × 360 time = 3240 observations.
    assert len(rows) == 3240


def test_jsonstat_decoding_first_value_matches_known_origin():
    payload = _load_sample()
    rows = list(_iter_jsonstat(payload))
    # value['0'] in the sample is 71.9 for (DE, CP0111, 1996-01).
    assert rows[0] == ("CP0111", "Bread and cereals", "DE", "1996-01", 71.9)


def test_jsonstat_decomposition_recovers_country_and_coicop():
    payload = _load_sample()
    rows = list(_iter_jsonstat(payload))
    by_country = {row[2] for row in rows}
    by_coicop = {row[0] for row in rows}
    assert by_country == {"DE", "FR", "IT"}
    assert by_coicop == {"CP0111", "CP0112", "CP0113"}


def test_period_normalisation_accepts_multiple_formats():
    assert _normalise_period("2024-01") == "2024-01"
    assert _normalise_period("2024M01") == "2024-01"
    assert _normalise_period("2024m12") == "2024-12"
    assert _normalise_period("202403") == "2024-03"


def test_period_normalisation_rejects_garbage():
    with pytest.raises(ValueError):
        _normalise_period("Jan-2024")


def test_period_to_datetime_pins_to_first_of_month_utc():
    dt = _period_to_datetime("2024-03")
    assert (dt.year, dt.month, dt.day) == (2024, 3, 1)
    assert dt.utcoffset().total_seconds() == 0


def test_default_anchors_cover_all_food_coicop_groups():
    expected = {f"CP011{d}" for d in "123456789"}
    assert set(DEFAULT_ANCHORS_EUR_PER_100G_2015) == expected


def test_load_anchors_returns_defaults_when_env_unset(monkeypatch):
    monkeypatch.delenv("EUROSTAT_ANCHORS_JSON", raising=False)
    anchors = load_anchors()
    assert anchors == DEFAULT_ANCHORS_EUR_PER_100G_2015


def test_load_anchors_uses_env_override(tmp_path, monkeypatch):
    override_file = tmp_path / "anchors.json"
    override_file.write_text(json.dumps({"CP0111": 0.99}))
    monkeypatch.setenv("EUROSTAT_ANCHORS_JSON", str(override_file))
    anchors = load_anchors()
    assert anchors["CP0111"] == pytest.approx(0.99)


def test_load_anchors_falls_back_when_override_invalid(tmp_path, monkeypatch):
    override_file = tmp_path / "anchors.json"
    override_file.write_text("not json")
    monkeypatch.setenv("EUROSTAT_ANCHORS_JSON", str(override_file))
    anchors = load_anchors()
    assert anchors == DEFAULT_ANCHORS_EUR_PER_100G_2015
