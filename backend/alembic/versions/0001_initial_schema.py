"""Schema iniziale completo di PitchPulse (utenti, centri, campi modulari, prenotazioni e guasti).

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-04 18:35:00
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0001_initial_schema"
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

ENUM_NAMES = (
    "notification_type",
    "ticket_status",
    "ticket_severity",
    "ticket_category",
    "needed_position",
    "booking_status",
    "split_group",
    "pitch_status",
    "surface_type",
    "partnership_status",
    "player_position",
    "user_role",
)


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column("full_name", sa.String(length=120), nullable=False),
        sa.Column(
            "role",
            sa.Enum("PLAYER", "CENTER_MANAGER", "PLATFORM_ADMIN", name="user_role"),
            nullable=False,
        ),
        sa.Column(
            "preferred_position",
            sa.Enum(
                "PORTIERE",
                "DIFENSORE",
                "CENTROCAMPISTA",
                "ATTACCANTE",
                "JOLLY",
                name="player_position",
            ),
            nullable=False,
        ),
        sa.Column("city", sa.String(length=100), nullable=False),
        sa.Column("notify_open_matches", sa.Boolean(), nullable=False),
        sa.Column("telegram_chat_id", sa.String(length=64), nullable=True),
        sa.Column("age", sa.Integer(), nullable=True),
        sa.Column("preferred_play_time", sa.String(length=50), nullable=True),
        sa.Column("preferred_play_days", sa.String(length=30), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_users_id"), "users", ["id"], unique=False)
    op.create_index(op.f("ix_users_email"), "users", ["email"], unique=True)

    op.create_table(
        "centers",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("manager_id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=150), nullable=False),
        sa.Column("city", sa.String(length=100), nullable=False),
        sa.Column("address", sa.String(length=255), nullable=False),
        sa.Column("latitude", sa.Float(), nullable=False),
        sa.Column("longitude", sa.Float(), nullable=False),
        sa.Column(
            "partnership_status",
            sa.Enum("PENDING", "APPROVED", "SUSPENDED", name="partnership_status"),
            nullable=False,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["manager_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_centers_id"), "centers", ["id"], unique=False)

    op.create_table(
        "physical_pitches",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("center_id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column(
            "surface_type",
            sa.Enum("SYNTHETIC", "NATURAL", "INDOOR", name="surface_type"),
            nullable=False,
        ),
        sa.Column("is_covered", sa.Boolean(), nullable=False),
        sa.Column("has_lighting", sa.Boolean(), nullable=False),
        sa.Column(
            "status",
            sa.Enum("ACTIVE", "LIGHTING_FAULT", "MAINTENANCE", name="pitch_status"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["center_id"], ["centers.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_physical_pitches_id"), "physical_pitches", ["id"], unique=False)

    op.create_table(
        "pitch_configs",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("physical_pitch_id", sa.Integer(), nullable=False),
        sa.Column("label", sa.String(length=150), nullable=False),
        sa.Column("format", sa.Integer(), nullable=False),
        sa.Column(
            "split_group",
            sa.Enum(
                "FULL_11",
                "SPLIT_2X7",
                "SPLIT_2X9",
                "SPLIT_3X5",
                "SINGLE_5",
                "SINGLE_7",
                name="split_group",
            ),
            nullable=False,
        ),
        sa.Column("zone_start", sa.Integer(), nullable=False),
        sa.Column("zone_end", sa.Integer(), nullable=False),
        sa.Column("requires_approval", sa.Boolean(), nullable=False),
        sa.Column("price_per_hour", sa.Float(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.ForeignKeyConstraint(["physical_pitch_id"], ["physical_pitches.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_pitch_configs_id"), "pitch_configs", ["id"], unique=False)

    op.create_table(
        "bookings",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("pitch_config_id", sa.Integer(), nullable=False),
        sa.Column("organizer_id", sa.Integer(), nullable=False),
        sa.Column("start_time", sa.DateTime(timezone=True), nullable=False),
        sa.Column("end_time", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "status",
            sa.Enum(
                "PENDING_APPROVAL",
                "CONFIRMED",
                "REJECTED",
                "CANCELLED",
                "MAINT_BLOCKED",
                name="booking_status",
            ),
            nullable=False,
        ),
        sa.Column("open_lobby", sa.Boolean(), nullable=False),
        sa.Column("missing_players", sa.Integer(), nullable=False),
        sa.Column(
            "needed_position",
            sa.Enum(
                "ANY",
                "PORTIERE",
                "DIFENSORE",
                "CENTROCAMPISTA",
                "ATTACCANTE",
                name="needed_position",
            ),
            nullable=False,
        ),
        sa.Column("needed_roles", sa.String(length=200), nullable=True),
        sa.Column("price_per_player", sa.Float(), nullable=True),
        sa.Column("notes", sa.String(length=500), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["organizer_id"], ["users.id"]),
        sa.ForeignKeyConstraint(["pitch_config_id"], ["pitch_configs.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_bookings_id"), "bookings", ["id"], unique=False)
    op.create_index(op.f("ix_bookings_start_time"), "bookings", ["start_time"], unique=False)
    op.create_index(op.f("ix_bookings_end_time"), "bookings", ["end_time"], unique=False)

    op.create_table(
        "lobby_participants",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("booking_id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("chosen_role", sa.String(length=80), nullable=False),
        sa.Column("joined_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["booking_id"], ["bookings.id"]),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("booking_id", "user_id", name="uq_lobby_booking_user"),
    )
    op.create_index(op.f("ix_lobby_participants_id"), "lobby_participants", ["id"], unique=False)

    op.create_table(
        "maintenance_tickets",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("physical_pitch_id", sa.Integer(), nullable=False),
        sa.Column("reporter_id", sa.Integer(), nullable=False),
        sa.Column(
            "category",
            sa.Enum("TURF", "LIGHTING", "NETS", "LOCKERS", name="ticket_category"),
            nullable=False,
        ),
        sa.Column(
            "severity",
            sa.Enum(
                "LOW",
                "NIGHT_BLOCK",
                "SECTOR_BLOCK",
                "TOTAL_BLOCK",
                name="ticket_severity",
            ),
            nullable=False,
        ),
        sa.Column(
            "status",
            sa.Enum("OPEN", "IN_PROGRESS", "RESOLVED", name="ticket_status"),
            nullable=False,
        ),
        sa.Column("title", sa.String(length=150), nullable=False),
        sa.Column("description", sa.String(length=1000), nullable=False),
        sa.Column("coord_x", sa.Float(), nullable=False),
        sa.Column("coord_y", sa.Float(), nullable=False),
        sa.Column("photo_url", sa.String(length=500), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["physical_pitch_id"], ["physical_pitches.id"]),
        sa.ForeignKeyConstraint(["reporter_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_maintenance_tickets_id"), "maintenance_tickets", ["id"], unique=False)

    op.create_table(
        "notifications",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column(
            "type",
            sa.Enum(
                "SPLIT_REQUESTED",
                "SPLIT_APPROVED",
                "SPLIT_REJECTED",
                "PLAYER_JOINED",
                "PITCH_MAINTENANCE",
                "MATCH_ROLE_ALERT",
                name="notification_type",
            ),
            nullable=False,
        ),
        sa.Column("message", sa.String(length=500), nullable=False),
        sa.Column("is_read", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_notifications_id"), "notifications", ["id"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_notifications_id"), table_name="notifications")
    op.drop_table("notifications")

    op.drop_index(op.f("ix_maintenance_tickets_id"), table_name="maintenance_tickets")
    op.drop_table("maintenance_tickets")

    op.drop_index(op.f("ix_lobby_participants_id"), table_name="lobby_participants")
    op.drop_table("lobby_participants")

    op.drop_index(op.f("ix_bookings_end_time"), table_name="bookings")
    op.drop_index(op.f("ix_bookings_start_time"), table_name="bookings")
    op.drop_index(op.f("ix_bookings_id"), table_name="bookings")
    op.drop_table("bookings")

    op.drop_index(op.f("ix_pitch_configs_id"), table_name="pitch_configs")
    op.drop_table("pitch_configs")

    op.drop_index(op.f("ix_physical_pitches_id"), table_name="physical_pitches")
    op.drop_table("physical_pitches")

    op.drop_index(op.f("ix_centers_id"), table_name="centers")
    op.drop_table("centers")

    op.drop_index(op.f("ix_users_email"), table_name="users")
    op.drop_index(op.f("ix_users_id"), table_name="users")
    op.drop_table("users")

    if op.get_bind().dialect.name == "postgresql":
        for enum_name in ENUM_NAMES:
            op.execute(sa.text(f"DROP TYPE IF EXISTS {enum_name}"))
