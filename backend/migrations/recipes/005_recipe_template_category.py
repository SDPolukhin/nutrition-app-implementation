"""recipes: add recipe_templates.category_id

Lets a template carry its own "what kind of dish this is" assignment
from the family's category taxonomy. When a dish is cooked from the
template, the cooked food_type inherits the assignment so analytics
stops dumping every prepared instance into Uncategorized.

ON DELETE SET NULL: removing a family category shouldn't delete the
template — it just becomes uncategorized again, and the user can
re-assign.
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID


revision = "recipes_0005"
down_revision = "recipes_0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "recipe_templates",
        sa.Column(
            "category_id",
            UUID(as_uuid=True),
            sa.ForeignKey(
                "categories.categories.id",
                ondelete="SET NULL",
            ),
            nullable=True,
        ),
        schema="recipes",
    )
    op.create_index(
        "ix_recipe_templates_category_id",
        "recipe_templates",
        ["category_id"],
        schema="recipes",
    )


def downgrade() -> None:
    op.drop_index(
        "ix_recipe_templates_category_id",
        table_name="recipe_templates",
        schema="recipes",
    )
    op.drop_column("recipe_templates", "category_id", schema="recipes")
