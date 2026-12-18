"""Portal ve chatbot: duyurular, sohbet soruları, kaynak parçaları (metin araması)

Revision ID: a6d2c8e4f193
Revises: f5a8b2d3c461
Create Date: 2026-12-19
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = 'a6d2c8e4f193'
down_revision = 'f5a8b2d3c461'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "duyurular",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("baslik", sa.String(200), nullable=False),
        sa.Column("metin", sa.Text(), nullable=False),
        sa.Column("acik", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("olusturan_id", sa.Integer(), sa.ForeignKey("kullanicilar.id"), nullable=True),
        sa.Column("olusturma", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("guncelleyen_id", sa.Integer(), sa.ForeignKey("kullanicilar.id"), nullable=True),
        sa.Column("guncelleme", sa.DateTime(timezone=True), nullable=True),
        sa.Column("kapatan_id", sa.Integer(), sa.ForeignKey("kullanicilar.id"), nullable=True),
        sa.Column("kapanis", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_table(
        "sohbet_sorulari",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("soru", sa.Text(), nullable=False),
        sa.Column("soran_id", sa.Integer(), sa.ForeignKey("kullanicilar.id"), nullable=True),
        sa.Column("durum", sa.String(20), nullable=False),
        sa.Column("neden", sa.String(30), nullable=True),
        sa.Column("cevap", sa.Text(), nullable=True),
        sa.Column("kaynaklar", sa.JSON(), nullable=True),
        sa.Column("saglayici", sa.String(20), nullable=True),
        sa.Column("model", sa.String(100), nullable=True),
        sa.Column("giris_token", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("cikis_token", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("hoca_cevabi", sa.Text(), nullable=True),
        sa.Column("cevaplayan_id", sa.Integer(), sa.ForeignKey("kullanicilar.id"), nullable=True),
        sa.Column("cevap_zamani", sa.DateTime(timezone=True), nullable=True),
        sa.Column("kaynak_olsun", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("olusturma", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_sohbet_sorulari_soran_id", "sohbet_sorulari", ["soran_id"])
    op.create_index("ix_sohbet_sorulari_durum", "sohbet_sorulari", ["durum"])
    op.create_table(
        "kaynak_parcalari",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("kaynak", sa.String(20), nullable=False),
        sa.Column("ref_id", sa.Integer(), nullable=True),
        sa.Column("bolum", sa.Text(), nullable=False),
        sa.Column("sira", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("metin", sa.Text(), nullable=False),
        sa.Column("ozet", sa.String(64), nullable=True),
        sa.Column("arama", postgresql.TSVECTOR(), nullable=True),
    )
    op.create_index("ix_kaynak_parcalari_kaynak", "kaynak_parcalari", ["kaynak"])
    op.create_index("ix_kaynak_parcalari_arama", "kaynak_parcalari", ["arama"], postgresql_using="gin")


def downgrade() -> None:
    op.drop_index("ix_kaynak_parcalari_arama", table_name="kaynak_parcalari")
    op.drop_index("ix_kaynak_parcalari_kaynak", table_name="kaynak_parcalari")
    op.drop_table("kaynak_parcalari")
    op.drop_index("ix_sohbet_sorulari_durum", table_name="sohbet_sorulari")
    op.drop_index("ix_sohbet_sorulari_soran_id", table_name="sohbet_sorulari")
    op.drop_table("sohbet_sorulari")
    op.drop_table("duyurular")
