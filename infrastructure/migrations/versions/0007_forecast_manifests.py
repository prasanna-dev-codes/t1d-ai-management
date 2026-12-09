"""Persist protected disposable synthetic forecast manifests."""

from pathlib import Path

from alembic import op

revision = "0007_forecast_manifests"
down_revision = "0006_food_references"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.get_bind().exec_driver_sql(
        Path(__file__).with_name("0007-forecast-manifests.sql").read_text(),
        execution_options={"no_parameters": True},
    )


def downgrade() -> None:
    connection = op.get_bind()
    if connection.exec_driver_sql("SELECT EXISTS (SELECT 1 FROM forecast_manifests)").scalar_one():
        raise RuntimeError("Downgrade refused: forecast manifests exist")
    connection.exec_driver_sql("DROP FUNCTION public.t1d_lock_forecast_sources(uuid,uuid,uuid[])")
    connection.exec_driver_sql("DROP FUNCTION public.t1d_cleanup_expired_synthetic_forecasts()")
    op.drop_table("forecast_manifests")
