"""Analytics owns no ORM models.

This module is a placeholder so Alembic's env.py imports work uniformly
across components. All analytical queries go through cross-schema SQL
issued by ``service.py``.
"""
