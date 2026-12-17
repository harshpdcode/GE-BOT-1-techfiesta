"""Upgrade GE-BOT-1 schema from prototype to multi-user farm platform, preserving existing rows.

Revision ID: 0001_upgrade_schema
Revises:
Create Date: 2026-12-17
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0001_upgrade_schema"
down_revision = None
branch_labels = None
depends_on = None


def _table_names(conn) -> set[str]:
    return set(sa.inspect(conn).get_table_names())


def _col_names(conn, table: str) -> set[str]:
    return {c["name"] for c in sa.inspect(conn).get_columns(table)}


def _add_col_if_missing(table: str, col: sa.Column) -> None:
    conn = op.get_bind()
    if col.name not in _col_names(conn, table):
        with op.batch_alter_table(table) as batch_op:
            batch_op.add_column(col)


def upgrade() -> None:
    conn = op.get_bind()
    existing = _table_names(conn)

    # Create any brand-new tables cleanly via SQLAlchemy metadata
    from apps.api.database import Base
    import apps.api.models  # noqa: F401

    Base.metadata.create_all(bind=conn)

    # If upgrading from existing prototype DB, append new columns & preserve rows as simulated=true
    if "users" in existing:
        for col in [
            sa.Column("phone", sa.String(20), nullable=True),
            sa.Column("email", sa.String(160), nullable=True),
            sa.Column("password_hash", sa.String(256), nullable=True),
            sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("is_agronomist", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("onboarding_status", sa.String(32), nullable=False, server_default="step_1"),
            sa.Column("onboarding_data_json", sa.Text(), nullable=False, server_default="{}"),
            sa.Column("consents_json", sa.Text(), nullable=False, server_default="{}"),
            sa.Column("state", sa.String(80), nullable=True),
            sa.Column("taluka", sa.String(80), nullable=True),
            sa.Column("village", sa.String(120), nullable=True),
            sa.Column("village_lgd_code", sa.String(32), nullable=True),
            sa.Column("photo_url", sa.String(260), nullable=True),
            sa.Column("alternate_contact", sa.String(32), nullable=True),
            sa.Column("failed_login_attempts", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("locked_until", sa.DateTime(timezone=True), nullable=True),
            sa.Column("must_change_password", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("last_login_at", sa.DateTime(timezone=True), nullable=True),
        ]:
            _add_col_if_missing("users", col)
        op.execute("UPDATE users SET is_agronomist = 1, role = 'admin' WHERE role = 'expert'")
        op.execute("UPDATE users SET simulated = 1 WHERE password_hash IS NULL")

    if "scans" in existing:
        for col in [
            sa.Column("plot_id", sa.String(64), nullable=True),
            sa.Column("cell_id", sa.String(64), nullable=True),
            sa.Column("session_id", sa.String(64), nullable=True),
            sa.Column("source", sa.String(32), nullable=False, server_default="phone"),
            sa.Column("capture_quality_json", sa.Text(), nullable=False, server_default="{}"),
            sa.Column("canopy_exg", sa.Float(), nullable=True),
            sa.Column("idempotency_key", sa.String(96), nullable=True),
        ]:
            _add_col_if_missing("scans", col)
        op.execute("UPDATE scans SET simulated = 1 WHERE plot_id IS NULL")

    if "alerts" in existing:
        for col in [
            sa.Column("farm_id", sa.String(64), nullable=True),
            sa.Column("plot_id", sa.String(64), nullable=True),
            sa.Column("cell_id", sa.String(64), nullable=True),
            sa.Column("user_id", sa.String(64), nullable=True),
        ]:
            _add_col_if_missing("alerts", col)

    if "escalations" in existing:
        _add_col_if_missing("escalations", sa.Column("plot_id", sa.String(64), nullable=True))


def downgrade() -> None:
    pass
