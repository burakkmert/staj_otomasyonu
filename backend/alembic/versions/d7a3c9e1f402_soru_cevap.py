"""Soru-cevap: yeni durumlar, onaylı soru bağı, öğrencinin iletmesi, içe aktarma, kaynak belgeler
(hoca_kararlari 10. bölüm)

Revision ID: d7a3c9e1f402
Revises: c2e8a4f6b913
Create Date: 2026-12-24
"""

import sqlalchemy as sa
from alembic import op

revision = 'd7a3c9e1f402'
down_revision = 'c2e8a4f6b913'
branch_labels = None
depends_on = None

DURUMLAR = {"cevaplandi": "yz_cevabi", "hocada": "komisyonda", "hoca_cevapladi": "komisyon_cevapladi"}
NEDENLER = {"kaynak_yok": "emin_degil", "model_cevaplamadi": "emin_degil"}


def upgrade() -> None:
    op.add_column("sohbet_sorulari", sa.Column(
        "onayli_soru_id", sa.Integer(), sa.ForeignKey("sohbet_sorulari.id", ondelete="SET NULL"), nullable=True))
    op.add_column("sohbet_sorulari", sa.Column("iletildi", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column("sohbet_sorulari", sa.Column("ice_aktarildi", sa.Boolean(), nullable=False,
                                               server_default=sa.false()))
    for eski, yeni in DURUMLAR.items():
        op.execute(sa.text("UPDATE sohbet_sorulari SET durum = :y WHERE durum = :e").bindparams(y=yeni, e=eski))
    for eski, yeni in NEDENLER.items():
        op.execute(sa.text("UPDATE sohbet_sorulari SET neden = :y WHERE neden = :e").bindparams(y=yeni, e=eski))
    # Komisyonun cevabı artık her zaman herkese açık ve kaynak
    op.execute("UPDATE sohbet_sorulari SET kaynak_olsun = true WHERE durum = 'komisyon_cevapladi'")
    op.create_table(
        "kaynak_belgeler",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("ad", sa.String(200), nullable=False),
        sa.Column("dosya_yolu", sa.String(300), nullable=False),
        sa.Column("mime_turu", sa.String(100), nullable=False),
        sa.Column("boyut", sa.Integer(), nullable=False),
        sa.Column("karakter", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("yukleyen_id", sa.Integer(), sa.ForeignKey("kullanicilar.id"), nullable=True),
        sa.Column("olusturma", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("kaynak_belgeler")
    op.execute("DELETE FROM kaynak_parcalari WHERE kaynak = 'belge'")
    for eski, yeni in DURUMLAR.items():
        op.execute(sa.text("UPDATE sohbet_sorulari SET durum = :e WHERE durum = :y").bindparams(y=yeni, e=eski))
    op.execute("UPDATE sohbet_sorulari SET durum = 'hocada' WHERE durum IN ('onayli', 'komisyonda', 'alakasiz')")
    op.drop_column("sohbet_sorulari", "ice_aktarildi")
    op.drop_column("sohbet_sorulari", "iletildi")
    op.drop_column("sohbet_sorulari", "onayli_soru_id")
