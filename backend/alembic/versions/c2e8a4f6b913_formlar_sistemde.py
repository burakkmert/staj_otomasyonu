"""Formların sistemde doldurulması: form taslakları, indirilen form sürümleri, belgenin form sürümü
(hoca_kararlari 12. bölüm, 23 Aralık 2026 akşamı)

Revision ID: c2e8a4f6b913
Revises: b7d2f4a91c36
Create Date: 2026-12-23
"""

import sqlalchemy as sa
from alembic import op

revision = 'c2e8a4f6b913'
down_revision = 'b7d2f4a91c36'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "form_taslaklari",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("basvuru_id", sa.Integer(), sa.ForeignKey("basvurular.id", ondelete="CASCADE"), nullable=False),
        sa.Column("tur", sa.String(10), nullable=False),
        sa.Column("degerler", sa.JSON(), nullable=True),
        sa.Column("guncelleme", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("basvuru_id", "tur"),
    )
    op.create_index("ix_form_taslaklari_basvuru_id", "form_taslaklari", ["basvuru_id"])
    op.create_table(
        "indirilen_formlar",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("basvuru_id", sa.Integer(), sa.ForeignKey("basvurular.id", ondelete="CASCADE"), nullable=False),
        sa.Column("tur", sa.String(10), nullable=False),
        sa.Column("surum", sa.Integer(), nullable=False),
        sa.Column("degerler", sa.JSON(), nullable=True),
        sa.Column("ozet", sa.String(64), nullable=False),
        sa.Column("indiren_id", sa.Integer(), sa.ForeignKey("kullanicilar.id"), nullable=True),
        sa.Column("zaman", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("basvuru_id", "tur", "surum"),
    )
    op.create_index("ix_indirilen_formlar_basvuru_id", "indirilen_formlar", ["basvuru_id"])
    op.add_column("belgeler", sa.Column("form_surumu", sa.Integer(), nullable=True))
    op.add_column("belgeler", sa.Column("form_kimligi", sa.String(20), nullable=True))


def downgrade() -> None:
    op.drop_column("belgeler", "form_kimligi")
    op.drop_column("belgeler", "form_surumu")
    op.drop_index("ix_indirilen_formlar_basvuru_id", table_name="indirilen_formlar")
    op.drop_table("indirilen_formlar")
    op.drop_index("ix_form_taslaklari_basvuru_id", table_name="form_taslaklari")
    op.drop_table("form_taslaklari")
