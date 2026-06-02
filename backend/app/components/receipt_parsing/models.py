"""Receipt Parsing does not own any PostgreSQL tables.

All state lives in Redis (see ``mapping_cache.py``). This module exists
so Alembic's env.py can import it uniformly with the others without
conditional logic.
"""
