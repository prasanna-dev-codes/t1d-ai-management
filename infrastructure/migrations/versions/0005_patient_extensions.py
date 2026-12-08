"""Add scoped append-only patient extensions for synthetic research."""

from pathlib import Path

from alembic import op
from sqlalchemy import text

revision = "0005_patient_extensions"
down_revision = "0004_memory_snapshots"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.get_bind().exec_driver_sql(
        Path(__file__).with_name("0005-patient-extensions.sql").read_text(),
        execution_options={"no_parameters": True},
    )


def downgrade() -> None:
    connection = op.get_bind()
    if (
        connection.execute(text("SELECT EXISTS (SELECT 1 FROM patients)")).scalar_one()
        or connection.execute(text("SELECT EXISTS (SELECT 1 FROM patient_extensions)")).scalar_one()
    ):
        raise RuntimeError("Downgrade refused: patient records exist")
    if (
        not connection.execute(text("SELECT current_database()"))
        .scalar_one()
        .startswith("t1d_test_")
    ):
        raise RuntimeError("Downgrade restricted to empty disposable test databases")
    op.drop_table("patient_extensions")
