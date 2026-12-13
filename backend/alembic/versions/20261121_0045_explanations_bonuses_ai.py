"""Sual izahları, hibrid bonus sistemi, AI chat

Revision ID: 20261121_0045
Revises: 20260908_0044
"""

from alembic import op
import sqlalchemy as sa

revision = "20261121_0045"
down_revision = "20260908_0044"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("bank_questions", sa.Column("explanation_text", sa.Text(), nullable=True))
    op.add_column("bank_questions", sa.Column("explanation_audio_url", sa.String(length=512), nullable=True))
    op.add_column("bank_questions", sa.Column("explanation_video_url", sa.String(length=512), nullable=True))

    op.add_column("questions", sa.Column("explanation_text", sa.Text(), nullable=True))
    op.add_column("questions", sa.Column("explanation_audio_url", sa.String(length=512), nullable=True))
    op.add_column("questions", sa.Column("explanation_video_url", sa.String(length=512), nullable=True))

    op.create_table(
        "bonus_rewards",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("course_id", sa.Integer(), sa.ForeignKey("courses.id", ondelete="CASCADE"), nullable=True),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("reward_type", sa.String(length=32), nullable=False),
        sa.Column("payload_json", sa.JSON(), nullable=False, server_default=sa.text("'{}'")),
        sa.Column("image_url", sa.String(length=512), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("stock_limit", sa.Integer(), nullable=True),
        sa.Column("created_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_bonus_rewards_course_id", "bonus_rewards", ["course_id"])
    op.create_index("ix_bonus_rewards_reward_type", "bonus_rewards", ["reward_type"])
    op.create_index("ix_bonus_rewards_is_active", "bonus_rewards", ["is_active"])

    op.create_table(
        "bonus_rules",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("reward_id", sa.Integer(), sa.ForeignKey("bonus_rewards.id", ondelete="CASCADE"), nullable=False),
        sa.Column("course_id", sa.Integer(), sa.ForeignKey("courses.id", ondelete="CASCADE"), nullable=True),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("trigger_type", sa.String(length=32), nullable=False),
        sa.Column("conditions_json", sa.JSON(), nullable=False, server_default=sa.text("'{}'")),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_bonus_rules_reward_id", "bonus_rules", ["reward_id"])
    op.create_index("ix_bonus_rules_course_id", "bonus_rules", ["course_id"])
    op.create_index("ix_bonus_rules_is_active", "bonus_rules", ["is_active"])
    op.create_index("ix_bonus_rules_trigger_type", "bonus_rules", ["trigger_type"])

    op.create_table(
        "student_bonus_awards",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("student_id", sa.Integer(), sa.ForeignKey("students.id", ondelete="CASCADE"), nullable=False),
        sa.Column("reward_id", sa.Integer(), sa.ForeignKey("bonus_rewards.id", ondelete="CASCADE"), nullable=False),
        sa.Column("rule_id", sa.Integer(), sa.ForeignKey("bonus_rules.id", ondelete="SET NULL"), nullable=True),
        sa.Column("source", sa.String(length=16), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False, server_default="awarded"),
        sa.Column("awarded_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("fulfillment_json", sa.JSON(), nullable=False, server_default=sa.text("'{}'")),
        sa.Column("exam_id", sa.Integer(), sa.ForeignKey("exams.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("claimed_at", sa.DateTime(), nullable=True),
    )
    op.create_index("ix_student_bonus_awards_student_id", "student_bonus_awards", ["student_id"])
    op.create_index("ix_student_bonus_awards_reward_id", "student_bonus_awards", ["reward_id"])
    op.create_index("ix_student_bonus_awards_status", "student_bonus_awards", ["status"])
    op.create_index("ix_student_bonus_awards_exam_id", "student_bonus_awards", ["exam_id"])

    op.create_table(
        "question_ai_messages",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("student_id", sa.Integer(), sa.ForeignKey("students.id", ondelete="CASCADE"), nullable=False),
        sa.Column("question_id", sa.Integer(), sa.ForeignKey("questions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("role", sa.String(length=16), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_question_ai_messages_student_id", "question_ai_messages", ["student_id"])
    op.create_index("ix_question_ai_messages_question_id", "question_ai_messages", ["question_id"])


def downgrade() -> None:
    op.drop_table("question_ai_messages")
    op.drop_table("student_bonus_awards")
    op.drop_table("bonus_rules")
    op.drop_table("bonus_rewards")
    op.drop_column("questions", "explanation_video_url")
    op.drop_column("questions", "explanation_audio_url")
    op.drop_column("questions", "explanation_text")
    op.drop_column("bank_questions", "explanation_video_url")
    op.drop_column("bank_questions", "explanation_audio_url")
    op.drop_column("bank_questions", "explanation_text")
