"""content_posts — blog, elan, reklam (şagird app feed)"""

from alembic import op
import sqlalchemy as sa

revision = "20260718_0029"
down_revision = "20260718_0028"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "content_posts",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("kind", sa.String(length=32), nullable=False, server_default="blog"),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("summary", sa.String(length=512), nullable=True),
        sa.Column("body", sa.Text(), nullable=False, server_default=""),
        sa.Column("cover_image_url", sa.String(length=1024), nullable=True),
        sa.Column("cta_label", sa.String(length=64), nullable=True),
        sa.Column("cta_url", sa.String(length=1024), nullable=True),
        sa.Column("badge", sa.String(length=64), nullable=True),
        sa.Column("is_published", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("is_pinned", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("published_at", sa.DateTime(), nullable=True),
        sa.Column("created_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
        sa.Column("updated_at", sa.DateTime(), nullable=True),
    )
    op.create_index("ix_content_posts_kind", "content_posts", ["kind"])
    op.create_index("ix_content_posts_is_published", "content_posts", ["is_published"])
    op.create_index("ix_content_posts_is_pinned", "content_posts", ["is_pinned"])
    op.create_index("ix_content_posts_sort_order", "content_posts", ["sort_order"])
    op.create_index("ix_content_posts_published_at", "content_posts", ["published_at"])
    op.create_index("ix_content_posts_created_by_id", "content_posts", ["created_by_id"])

    # Demo feed — app ana səhifə boş qalmasın
    op.execute(
        sa.text(
            """
            INSERT INTO content_posts
              (kind, title, summary, body, badge, cta_label, cta_url, is_published, is_pinned, sort_order, published_at, created_at)
            VALUES
              ('announcement', 'Yeni buraxılış imtahanı açıldı',
               'Bakı və regionlar üzrə qeydiyyat başladı. Yerini xəritədən seç.',
               'Buraxılış imtahanı üçün biletlər satışdadır. Təqvimə baxın, yaxın mərkəzi seçin və onlayn ödəniş edin.',
               'Elan', NULL, NULL, true, true, 1, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP),
              ('announcement', 'Nəticələr 24 saat ərzində',
               'Skan bitəndən sonra analitika kabinetinizdə görünür.',
               'OMR skan tamamlandıqdan sonra faiz, fənn bölgüsü və kohort müqayisəsi avtomatik yenilənir.',
               'Yenilik', NULL, NULL, true, false, 2, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP),
              ('promo', 'Erkən qeydiyyat endirimi',
               'Seçilmiş imtahanlarda 10% endirim — bu həftə.',
               'Kampaniya yalnız onlayn ödənişlə keçərlidir. Şərtlər biletdə göstərilir.',
               'Kampaniya', 'İmtahanlara bax', '/exams', true, true, 1, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP),
              ('promo', 'Kurs tərəfdaşlığı',
               'Kursunuz Bilik platformasına qoşulsun.',
               'Menecer paneli, bilet satışı və skan axını bir yerdə.',
               'Reklam', 'Ətraflı', '/', true, false, 2, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP),
              ('blog', 'İmtahana necə hazırlaşmalı?',
               '3 praktiki addım: plan, məşq, nəticə analizi.',
               '1) Həftəlik mövzu planı qurun.\n2) Keçmiş nəticələrə baxın — zəif fənnləri seçin.\n3) Hər imtahandan sonra analitikanı oxuyun.',
               'Bloq', NULL, NULL, true, false, 1, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP),
              ('blog', 'Bilet QR və giriş qaydaları',
               'Mərkəzdə QR skanı — telefon ekranı kifayətdir.',
               'Ödənişdən sonra biletlər bölməsində QR görünür. Operator skanı təsdiqləyir. PDF qəbul vərəqini paylaşa bilərsiniz.',
               'Bələdçi', NULL, NULL, true, false, 2, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP),
              ('blog', 'Apple üslubunda təcrübə',
               'Sadə naviqasiya, aydın analitika, sayt ödənişi.',
               'Tətbiqdə ödəniş sayta yönləndirilir — App Store / Play komissiyası yoxdur.',
               'Məhsul', NULL, NULL, true, false, 3, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
            """
        )
    )


def downgrade() -> None:
    op.drop_index("ix_content_posts_created_by_id", table_name="content_posts")
    op.drop_index("ix_content_posts_published_at", table_name="content_posts")
    op.drop_index("ix_content_posts_sort_order", table_name="content_posts")
    op.drop_index("ix_content_posts_is_pinned", table_name="content_posts")
    op.drop_index("ix_content_posts_is_published", table_name="content_posts")
    op.drop_index("ix_content_posts_kind", table_name="content_posts")
    op.drop_table("content_posts")
