"""content comment parent_id for threaded replies"""

from alembic import op
import sqlalchemy as sa

revision = "20260719_0032"
down_revision = "20260719_0031"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "content_post_comments",
        sa.Column("parent_id", sa.Integer(), nullable=True),
    )
    op.create_foreign_key(
        "fk_content_post_comments_parent_id",
        "content_post_comments",
        "content_post_comments",
        ["parent_id"],
        ["id"],
        ondelete="CASCADE",
    )
    op.create_index("ix_content_post_comments_parent_id", "content_post_comments", ["parent_id"])


def downgrade() -> None:
    op.drop_index("ix_content_post_comments_parent_id", table_name="content_post_comments")
    op.drop_constraint("fk_content_post_comments_parent_id", "content_post_comments", type_="foreignkey")
    op.drop_column("content_post_comments", "parent_id")
