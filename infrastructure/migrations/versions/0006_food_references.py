"""Add scoped append-only food references for synthetic research."""

from pathlib import Path

from alembic import op
from sqlalchemy import text

revision = "0006_food_references"
down_revision = "0005_patient_extensions"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.get_bind().exec_driver_sql(
        Path(__file__).with_name("0006-food-references.sql").read_text(),
        execution_options={"no_parameters": True},
    )


def downgrade() -> None:
    connection = op.get_bind()
    if (
        connection.execute(text("SELECT EXISTS (SELECT 1 FROM patients)")).scalar_one()
        or connection.execute(text("SELECT EXISTS (SELECT 1 FROM food_references)")).scalar_one()
    ):
        raise RuntimeError("Downgrade refused: patient records exist")
    if (
        not connection.execute(text("SELECT current_database()"))
        .scalar_one()
        .startswith("t1d_test_")
    ):
        raise RuntimeError("Downgrade restricted to empty disposable test databases")
    op.drop_table("food_references")
