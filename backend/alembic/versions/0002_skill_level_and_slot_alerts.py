"""Aggiunge livello di gioco su users/bookings, notifiche SLOT_FREED e tabella slot_alerts.

Revision ID: 0002_skill_level_and_slot_alerts
Revises: 0001_initial_schema
Create Date: 2026-12-05 03:35:00
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0002_skill_level_and_slot_alerts"
down_revision: Union[str, Sequence[str], None] = "0001_initial_schema"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        with op.get_context().autocommit_block():
            op.execute(sa.text("ALTER TYPE notification_type ADD VALUE IF NOT EXISTS 'SLOT_FREED'"))

    op.add_column("users", sa.Column("skill_level", sa.String(length=20), nullable=True))
    op.add_column(
        "bookings",
        sa.Column(
            "skill_level",
            sa.String(length=20),
            server_default="ANY",
            nullable=False,
        ),
    )

    op.create_table(
        "slot_alerts",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("pitch_config_id", sa.Integer(), nullable=False),
        sa.Column("start_time", sa.DateTime(timezone=True), nullable=False),
        sa.Column("end_time", sa.DateTime(timezone=True), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("notified_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["pitch_config_id"], ["pitch_configs.id"]),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "pitch_config_id", "start_time", name="uq_slot_alert_user_cfg_start"),
    )
    op.create_index(op.f("ix_slot_alerts_id"), "slot_alerts", ["id"], unique=False)
    op.create_index(op.f("ix_slot_alerts_user_id"), "slot_alerts", ["user_id"], unique=False)
    op.create_index(op.f("ix_slot_alerts_pitch_config_id"), "slot_alerts", ["pitch_config_id"], unique=False)
    op.create_index(op.f("ix_slot_alerts_start_time"), "slot_alerts", ["start_time"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_slot_alerts_start_time"), table_name="slot_alerts")
    op.drop_index(op.f("ix_slot_alerts_pitch_config_id"), table_name="slot_alerts")
    op.drop_index(op.f("ix_slot_alerts_user_id"), table_name="slot_alerts")
    op.drop_index(op.f("ix_slot_alerts_id"), table_name="slot_alerts")
    op.drop_table("slot_alerts")

    op.drop_column("bookings", "skill_level")
    op.drop_column("users", "skill_level")
