"""Regenerate ``seed_data/global_foods.json`` from a local USDA FoodData
Central (FDC) bulk dump.

**Maintainer-only**. End users never run this — they get the committed
JSON via ``git pull`` + ``alembic upgrade head``. This script is the
input side of that release pipeline: pull macros from FDC, merge in the
hand-authored Russian translations from ``ru_translations.json``, and
write the updated catalog to disk for the maintainer to review and
commit.

Usage::

    # 1. Download the SR Legacy + Foundation Foods bulk JSON
    #    from https://fdc.nal.usda.gov/download-datasets.html
    # 2. Unpack and point the script at the directory:
    python -m app.components.food_database.tools.build_seed_from_fdc \
        --fdc-dir ./FoodData_Central_sr_legacy_food_json_2018-04 \
        --whitelist ./fdc_whitelist.json \
        --translations ./ru_translations.json \
        --out ../seed_data/global_foods.json

Whitelist format (one FDC id per row, with a slug used as the catalog's
``external_id``)::

    [
      {"fdc_id": "171477", "external_id": "seed:chicken-breast-raw"},
      {"fdc_id": "169703", "external_id": "seed:apple-raw"},
      ...
    ]

Translations format::

    {
      "seed:chicken-breast-raw": "Куриная грудка, без кожи, сырая",
      "seed:apple-raw": "Яблоко, сырое",
      ...
    }

Translations are keyed by ``external_id``, not FDC id, so the
maintainer's hand work is stable across FDC dataset updates.

The script does not commit anything — it writes the JSON and exits with
a summary. The maintainer reviews the diff and commits.
"""
from __future__ import annotations

import argparse
import json
import logging
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)


def _load_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as fp:
        return json.load(fp)


def _index_fdc_dir(fdc_dir: Path) -> dict[str, dict]:
    """Build an index of FDC id → food record.

    The FDC bulk download ships as a single multi-megabyte JSON file per
    dataset. We scan every ``*.json`` under ``fdc_dir`` and collect each
    food record into a dict keyed by ``fdcId``.
    """
    index: dict[str, dict] = {}
    for path in sorted(fdc_dir.glob("*.json")):
        logger.info("Indexing %s", path.name)
        payload = _load_json(path)
        # Bulk files wrap records under "SRLegacyFoods" or "FoundationFoods".
        records = (
            payload.get("SRLegacyFoods")
            or payload.get("FoundationFoods")
            or payload.get("foods")
            or []
        )
        for record in records:
            fdc_id = str(record.get("fdcId") or record.get("fdc_id") or "")
            if not fdc_id:
                continue
            index[fdc_id] = record
    logger.info("Indexed %d FDC records", len(index))
    return index


# FDC nutrient numbers — stable across SR Legacy and Foundation Foods.
_NUTRIENT_PROTEIN = "203"
_NUTRIENT_FAT = "204"
_NUTRIENT_CARBS = "205"
_NUTRIENT_KCAL = "208"


def _extract_macros(record: dict) -> dict[str, int]:
    nutrients = {
        str(item.get("nutrient", {}).get("number") or item.get("nutrientNumber") or ""): item
        for item in (record.get("foodNutrients") or [])
    }

    def _value(num: str) -> int:
        item = nutrients.get(num)
        if not item:
            return 0
        amount = item.get("amount") or item.get("value")
        try:
            return max(0, int(round(float(amount))))
        except (TypeError, ValueError):
            return 0

    return {
        "protein_per_100g": _value(_NUTRIENT_PROTEIN),
        "carbs_per_100g": _value(_NUTRIENT_CARBS),
        "fat_per_100g": _value(_NUTRIENT_FAT),
        "calories_per_100g": _value(_NUTRIENT_KCAL),
    }


def _extract_name(record: dict) -> str:
    return (
        record.get("description")
        or record.get("commonNames")
        or record.get("name")
        or "Unknown"
    )


def _extract_default_serving(record: dict) -> dict[str, Any] | None:
    """Return a single ``serving`` portion if the record carries household
    portion data (FoodPortions table in SR Legacy). Returns ``None`` if
    there is no usable portion entry.
    """
    portions = record.get("foodPortions") or []
    for portion in portions:
        grams = portion.get("gramWeight")
        if not grams:
            continue
        try:
            grams = float(grams)
        except (TypeError, ValueError):
            continue
        if grams <= 0:
            continue
        return {"label": "serving", "grams": grams, "is_default": True}
    return None


def build_catalog(
    fdc_dir: Path,
    whitelist_path: Path,
    translations_path: Path,
) -> dict[str, Any]:
    index = _index_fdc_dir(fdc_dir)
    whitelist = _load_json(whitelist_path)
    translations = _load_json(translations_path)

    entries: list[dict[str, Any]] = []
    missing: list[str] = []
    for row in whitelist:
        fdc_id = str(row["fdc_id"])
        external_id = str(row["external_id"])
        record = index.get(fdc_id)
        if record is None:
            missing.append(fdc_id)
            continue
        macros = _extract_macros(record)
        name_en = _extract_name(record).strip()
        name_ru = translations.get(external_id)
        if not name_ru:
            logger.warning(
                "No RU translation for %s (%s); falling back to EN", external_id, name_en
            )
            name_ru = name_en
        entry = {
            "external_id": external_id,
            "name_en": name_en,
            "name_ru": name_ru,
            **macros,
        }
        serving = _extract_default_serving(record)
        if serving is not None:
            entry["servings"] = [serving]
        entries.append(entry)

    if missing:
        logger.warning("FDC ids absent from the dump: %s", ", ".join(missing))

    return {
        "version": 1,
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "entries": entries,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fdc-dir", required=True, type=Path, help="Directory of FDC JSON files")
    parser.add_argument("--whitelist", required=True, type=Path)
    parser.add_argument("--translations", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")

    catalog = build_catalog(args.fdc_dir, args.whitelist, args.translations)
    args.out.write_text(
        json.dumps(catalog, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    logger.info("Wrote %d entries to %s", len(catalog["entries"]), args.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
