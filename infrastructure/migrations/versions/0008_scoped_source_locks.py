"""Enable scoped source row locking without runtime UPDATE privileges."""

from pathlib import Path

from alembic import op

revision = "0008_scoped_source_locks"
down_revision = "0007_forecast_manifests"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.get_bind().exec_driver_sql(
        Path(__file__).with_name("0008-scoped-source-locks.sql").read_text(),
        execution_options={"no_parameters": True},
    )


def downgrade() -> None:
    op.get_bind().exec_driver_sql("DROP FUNCTION public.t1d_lock_scoped_sources(uuid,uuid,jsonb)")
