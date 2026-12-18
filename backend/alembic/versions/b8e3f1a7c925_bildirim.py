"""Bildirim: bildirimler tablosu, kullanıcının son işlem zamanı, başvurunun eksik turu

Revision ID: b8e3f1a7c925
Revises: a6d2c8e4f193
Create Date: 2026-12-19
"""

import sqlalchemy as sa
from alembic import op

revision = 'b8e3f1a7c925'
down_revision = 'a6d2c8e4f193'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("kullanicilar", sa.Column("son_islem", sa.DateTime(timezone=True), nullable=True))
    op.add_column("basvurular", sa.Column("eksik_turu", sa.Integer(), nullable=False, server_default="0"))
    op.create_table(
        "bildirimler",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("kullanici_id", sa.Integer(), sa.ForeignKey("kullanicilar.id", ondelete="CASCADE"), nullable=True),
        sa.Column("basvuru_id", sa.Integer(), sa.ForeignKey("basvurular.id", ondelete="CASCADE"), nullable=True),
        sa.Column("tur", sa.String(40), nullable=False),
        sa.Column("anahtar", sa.String(150), nullable=False, unique=True),
        sa.Column("kanal", sa.String(20), nullable=False),
        sa.Column("konu", sa.String(200), nullable=False),
        sa.Column("metin", sa.Text(), nullable=False),
        sa.Column("durum", sa.String(20), nullable=False, server_default="bekliyor"),
        sa.Column("deneme", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("hata", sa.String(300), nullable=True),
        sa.Column("gun", sa.Date(), nullable=False),
        sa.Column("ayrinti", sa.JSON(), nullable=True),
        sa.Column("olusturma", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("gonderim", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_bildirimler_kullanici_id", "bildirimler", ["kullanici_id"])
    op.create_index("ix_bildirimler_basvuru_id", "bildirimler", ["basvuru_id"])


def downgrade() -> None:
    op.drop_index("ix_bildirimler_basvuru_id", table_name="bildirimler")
    op.drop_index("ix_bildirimler_kullanici_id", table_name="bildirimler")
    op.drop_table("bildirimler")
    op.drop_column("basvurular", "eksik_turu")
    op.drop_column("kullanicilar", "son_islem")
