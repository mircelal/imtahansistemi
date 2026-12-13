"""Bilet üzrə keçirilmə vaxtı və məkan (kurs sitting)

Revision ID: 20260901_0043
Revises: 20260901_0042
"""

from alembic import op
import sqlalchemy as sa

revision = "20260901_0043"
down_revision = "20260901_0042"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("exam_tickets", sa.Column("event_starts_at", sa.DateTime(), nullable=True))
    op.add_column("exam_tickets", sa.Column("event_venue", sa.String(255), nullable=True))
    op.add_column("exam_tickets", sa.Column("event_city", sa.String(128), nullable=True))
    op.create_index("ix_exam_tickets_event_starts_at", "exam_tickets", ["event_starts_at"])


def downgrade() -> None:
    op.drop_index("ix_exam_tickets_event_starts_at", table_name="exam_tickets")
    op.drop_column("exam_tickets", "event_city")
    op.drop_column("exam_tickets", "event_venue")
    op.drop_column("exam_tickets", "event_starts_at")
