"""student notification prefs, inbox, push campaigns"""

from alembic import op
import sqlalchemy as sa

revision = "20260719_0031"
down_revision = "20260719_0030"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "student_notification_prefs",
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("results", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("news", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("promos", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("broadcast", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("tickets", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("updated_at", sa.DateTime(), nullable=True),
    )

    op.create_table(
        "student_notifications",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("kind", sa.String(32), nullable=False),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("body", sa.Text(), nullable=False, server_default=""),
        sa.Column("data", sa.JSON(), nullable=False, server_default=sa.text("'{}'::json")),
        sa.Column("dedupe_key", sa.String(128), nullable=True),
        sa.Column("is_read", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
        sa.UniqueConstraint("user_id", "dedupe_key", name="uq_student_notifications_user_dedupe"),
    )
    op.create_index("ix_student_notifications_user_id", "student_notifications", ["user_id"])
    op.create_index("ix_student_notifications_kind", "student_notifications", ["kind"])
    op.create_index("ix_student_notifications_is_read", "student_notifications", ["is_read"])
    op.create_index("ix_student_notifications_created_at", "student_notifications", ["created_at"])

    op.create_table(
        "push_campaigns",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("body", sa.Text(), nullable=False, server_default=""),
        sa.Column("kind", sa.String(32), nullable=False, server_default="broadcast"),
        sa.Column("audience", sa.String(32), nullable=False, server_default="pref_filter"),
        sa.Column("status", sa.String(32), nullable=False, server_default="pending"),
        sa.Column("targeted_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("sent_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("failed_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("data", sa.JSON(), nullable=False, server_default=sa.text("'{}'::json")),
        sa.Column("created_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
        sa.Column("finished_at", sa.DateTime(), nullable=True),
    )
    op.create_index("ix_push_campaigns_kind", "push_campaigns", ["kind"])
    op.create_index("ix_push_campaigns_status", "push_campaigns", ["status"])
    op.create_index("ix_push_campaigns_created_by_id", "push_campaigns", ["created_by_id"])
    op.create_index("ix_push_campaigns_created_at", "push_campaigns", ["created_at"])


def downgrade() -> None:
    op.drop_table("push_campaigns")
    op.drop_table("student_notifications")
    op.drop_table("student_notification_prefs")
