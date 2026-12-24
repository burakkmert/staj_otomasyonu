"""Kişisel e-postayla öğrenci girişi: bağlı kişisel adres, okul e-postası doğrulandı işareti, sistem ayarları

Revision ID: a9d4e2c7b815
Revises: f8c4e1a9b3d2
Create Date: 2026-12-24
"""

import sqlalchemy as sa
from alembic import op

revision = 'a9d4e2c7b815'
down_revision = 'f8c4e1a9b3d2'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("kullanicilar", sa.Column("kisisel_eposta", sa.String(255), nullable=True))
    op.create_unique_constraint("uq_kullanicilar_kisisel_eposta", "kullanicilar", ["kisisel_eposta"])
    op.add_column("kullanicilar", sa.Column("okul_dogrulandi", sa.Boolean(), nullable=False,
                                            server_default=sa.true()))
    # Bugüne kadar öğrenciler yalnızca okul e-postasıyla girebiliyordu: var olan hesaplar doğrulanmış sayılır.

    op.add_column("giris_kodlari", sa.Column("ogrenci_no", sa.String(20), nullable=True))
    op.add_column("giris_kodlari", sa.Column("kaynak", sa.String(10), nullable=False, server_default="eposta"))

    op.create_table(
        "sistem_ayarlari",
        sa.Column("ad", sa.String(50), primary_key=True),
        sa.Column("acik", sa.Boolean(), nullable=False),
        sa.Column("degistiren_id", sa.Integer(), sa.ForeignKey("kullanicilar.id"), nullable=True),
        sa.Column("zaman", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("sistem_ayarlari")
    op.drop_column("giris_kodlari", "kaynak")
    op.drop_column("giris_kodlari", "ogrenci_no")
    op.drop_column("kullanicilar", "okul_dogrulandi")
    op.drop_constraint("uq_kullanicilar_kisisel_eposta", "kullanicilar", type_="unique")
    op.drop_column("kullanicilar", "kisisel_eposta")
