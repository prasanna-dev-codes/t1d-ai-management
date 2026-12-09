"""Record immutable post-export custody for disposable synthetic forecasts."""

from pathlib import Path

from alembic import op

revision = "0010_synthetic_forecast_receipts"
down_revision = "0009_personalization_journal"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.get_bind().exec_driver_sql(
        Path(__file__).with_name("0010-forecast-receipts.sql").read_text(),
        execution_options={"no_parameters": True},
    )


def downgrade() -> None:
    connection = op.get_bind()
    if connection.exec_driver_sql(
        "SELECT EXISTS (SELECT 1 FROM synthetic_forecast_receipts)"
    ).scalar_one():
        raise RuntimeError("Downgrade refused: synthetic forecast receipts are populated")
    op.drop_table("synthetic_forecast_receipts")
