"""content_post likes + comments; rename Bloq badge to Xəbər"""

from alembic import op
import sqlalchemy as sa

revision = "20260719_0030"
down_revision = "20260718_0029"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "content_post_likes",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("post_id", sa.Integer(), sa.ForeignKey("content_posts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
        sa.UniqueConstraint("post_id", "user_id", name="uq_content_post_like"),
    )
    op.create_index("ix_content_post_likes_post_id", "content_post_likes", ["post_id"])
    op.create_index("ix_content_post_likes_user_id", "content_post_likes", ["user_id"])

    op.create_table(
        "content_post_comments",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("post_id", sa.Integer(), sa.ForeignKey("content_posts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
        sa.Column("updated_at", sa.DateTime(), nullable=True),
    )
    op.create_index("ix_content_post_comments_post_id", "content_post_comments", ["post_id"])
    op.create_index("ix_content_post_comments_user_id", "content_post_comments", ["user_id"])

    op.execute(
        sa.text("UPDATE content_posts SET badge = 'Xəbər' WHERE kind = 'blog' AND badge = 'Bloq'")
    )


def downgrade() -> None:
    op.drop_index("ix_content_post_comments_user_id", table_name="content_post_comments")
    op.drop_index("ix_content_post_comments_post_id", table_name="content_post_comments")
    op.drop_table("content_post_comments")
    op.drop_index("ix_content_post_likes_user_id", table_name="content_post_likes")
    op.drop_index("ix_content_post_likes_post_id", table_name="content_post_likes")
    op.drop_table("content_post_likes")
