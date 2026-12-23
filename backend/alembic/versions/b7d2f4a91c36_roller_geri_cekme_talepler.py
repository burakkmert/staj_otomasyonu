"""Komisyon üyesi rolü, geri çekme kilidi, OBS işareti, ıslak imzalı EK-1 işareti, iptal ve tarih
değişikliği talepleri (23 Aralık 2026 kararları)

Revision ID: b7d2f4a91c36
Revises: a1c5e7f20b14
Create Date: 2026-12-23
"""

import sqlalchemy as sa
from alembic import op

revision = 'b7d2f4a91c36'
down_revision = 'a1c5e7f20b14'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Yeni enum değeri işlem dışında eklenir (PostgreSQL)
    with op.get_context().autocommit_block():
        op.execute("ALTER TYPE rol ADD VALUE IF NOT EXISTS 'uye'")

    op.add_column("basvurular", sa.Column("incelemeye_alinma", sa.DateTime(timezone=True), nullable=True))
    op.add_column("basvurular", sa.Column("inceleyen_id", sa.Integer(), sa.ForeignKey("kullanicilar.id"),
                                          nullable=True))
    op.add_column("basvurular", sa.Column("obs_islendi", sa.DateTime(timezone=True), nullable=True))
    op.add_column("basvurular", sa.Column("obs_isleyen_id", sa.Integer(), sa.ForeignKey("kullanicilar.id"),
                                          nullable=True))
    op.add_column("basvurular", sa.Column("islak_ek1_teslim", sa.DateTime(timezone=True), nullable=True))
    op.add_column("basvurular", sa.Column("islak_ek1_alan_id", sa.Integer(), sa.ForeignKey("kullanicilar.id"),
                                          nullable=True))
    op.create_table(
        "talepler",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("basvuru_id", sa.Integer(), sa.ForeignKey("basvurular.id", ondelete="CASCADE"), nullable=False),
        sa.Column("ogrenci_id", sa.Integer(), sa.ForeignKey("kullanicilar.id"), nullable=False),
        sa.Column("tur", sa.String(20), nullable=False),
        sa.Column("sebep", sa.Text(), nullable=False),
        sa.Column("yeni_baslangic", sa.Date(), nullable=True),
        sa.Column("yeni_cumartesi", sa.Boolean(), nullable=True),
        sa.Column("durum", sa.String(20), nullable=False, server_default="bekliyor"),
        sa.Column("olusturma", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("karar_veren_id", sa.Integer(), sa.ForeignKey("kullanicilar.id"), nullable=True),
        sa.Column("karar_zamani", sa.DateTime(timezone=True), nullable=True),
        sa.Column("karar_notu", sa.Text(), nullable=True),
    )
    op.create_index("ix_talepler_basvuru_id", "talepler", ["basvuru_id"])
    # EK-1 denetim kuralları (44-55) EK-1A'ya da uygulanır
    op.execute("UPDATE kontrol_maddeleri SET belge = 'EK-1, EK-1A' WHERE no BETWEEN 44 AND 55 AND belge = 'EK-1'")


def downgrade() -> None:
    # Enum'a eklenen 'uye' değeri PostgreSQL'de geri alınamaz; değer kalır, kod kullanmaz.
    op.execute("UPDATE kontrol_maddeleri SET belge = 'EK-1' WHERE no BETWEEN 44 AND 55 AND belge = 'EK-1, EK-1A'")
    op.drop_index("ix_talepler_basvuru_id", table_name="talepler")
    op.drop_table("talepler")
    op.drop_column("basvurular", "islak_ek1_alan_id")
    op.drop_column("basvurular", "islak_ek1_teslim")
    op.drop_column("basvurular", "obs_isleyen_id")
    op.drop_column("basvurular", "obs_islendi")
    op.drop_column("basvurular", "inceleyen_id")
    op.drop_column("basvurular", "incelemeye_alinma")
