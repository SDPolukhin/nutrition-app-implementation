"""Government price-data fetchers and the mapping-refresh script.

Each fetcher is a small CLI that pulls a published monthly series, normalises
to per-100g, and upserts rows into ``food_db.external_category_prices`` keyed
to the source's native taxonomy. They are designed to run from cron under the
``nutrition_admin`` role (see service-spec.md Section 7.4).

The fetchers are intentionally thin and idempotent — they do *not* resolve
external taxonomy codes to food_types. Resolution happens lazily on price
lookup via ``ExternalCategoryResolver``. Re-running a fetcher refreshes only
the raw observation table.
"""
