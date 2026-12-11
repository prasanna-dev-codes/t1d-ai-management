"""Add an append-only synthetic personalization journal."""

from pathlib import Path

from alembic import op

revision = "0009_personalization_journal"
down_revision = "0008_scoped_source_locks"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.get_bind().exec_driver_sql(
        Path(__file__).with_name("0009-personalization-journal.sql").read_text(),
        execution_options={"no_parameters": True},
    )


def downgrade() -> None:
    connection = op.get_bind()
    if connection.exec_driver_sql(
        "SELECT EXISTS (SELECT 1 FROM personalization_journal)"
    ).scalar_one():
        raise RuntimeError("Downgrade refused: personalization journal is populated")
    op.drop_table("personalization_journal")
