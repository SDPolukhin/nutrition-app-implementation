"""inventory: rename food_items.purchase_price to cost

Semantic shift, not just a rename: the column originally tracked the
amount the user paid at acquisition time. Prepared dishes now also
populate this column with their computed COGS from constituent
ingredients, so calling it ``cost`` removes the misleading "purchase"
implication. No data is changed by this migration; the rename is pure
metadata.
"""
from alembic import op


revision = "inventory_0005"
down_revision = "inventory_0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column(
        "food_items",
        "purchase_price",
        new_column_name="cost",
        schema="inventory",
    )


def downgrade() -> None:
    op.alter_column(
        "food_items",
        "cost",
        new_column_name="purchase_price",
        schema="inventory",
    )
