"""Protected committed Phase 05 replay manifests for synthetic qualification."""

from pathlib import Path

from alembic import op
from sqlalchemy import text

revision = "0004_memory_snapshots"
down_revision = "0003_memory"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.get_bind().exec_driver_sql(
        (Path(__file__).parent / "0004-memory-snapshots.sql").read_text(),
        execution_options={"no_parameters": True},
    )


def downgrade() -> None:
    connection = op.get_bind()
    if (
        connection.execute(text("SELECT EXISTS (SELECT 1 FROM patients)")).scalar_one()
        or connection.execute(
            text("SELECT EXISTS (SELECT 1 FROM memory_retrieval_snapshots)")
        ).scalar_one()
    ):
        raise RuntimeError("Downgrade refused: patient records or memory snapshots exist")
    if (
        not connection.execute(text("SELECT current_database()"))
        .scalar_one()
        .startswith("t1d_test_")
    ):
        raise RuntimeError("Downgrade restricted to empty disposable test databases")
    op.execute("DROP TABLE memory_retrieval_snapshots")
