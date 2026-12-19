"""Telegram: öğrencinin sohbet numarası, bağlama kodları; whatsapp_bildirimi ayarı telegram_bildirimi oldu

Revision ID: c9f4a2b8d136
Revises: b8e3f1a7c925
Create Date: 2026-12-19
"""

import sqlalchemy as sa
from alembic import op

revision = 'c9f4a2b8d136'
down_revision = 'b8e3f1a7c925'
branch_labels = None
depends_on = None


def _ayar_adi_degistir(eski: str, yeni: str) -> None:
    """Panelde seçilmiş açık/kapalı değeri ve değişiklik geçmişi korunur."""
    op.execute(sa.text("UPDATE ayarlar SET ad = :yeni WHERE ad = :eski").bindparams(yeni=yeni, eski=eski))
    op.execute(sa.text("UPDATE panel_gecmisi SET anahtar = :yeni WHERE anahtar = :eski")
               .bindparams(yeni=yeni, eski=eski))


def upgrade() -> None:
    op.add_column("kullanicilar", sa.Column("telegram_chat_id", sa.BigInteger(), nullable=True))
    op.add_column("kullanicilar", sa.Column("telegram_koptu", sa.Boolean(), nullable=False,
                                            server_default=sa.false()))
    op.create_unique_constraint("uq_kullanicilar_telegram_chat_id", "kullanicilar", ["telegram_chat_id"])
    op.create_table(
        "telegram_kodlari",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("kullanici_id", sa.Integer(), sa.ForeignKey("kullanicilar.id", ondelete="CASCADE"), nullable=False),
        sa.Column("kod_ozeti", sa.String(64), nullable=False, unique=True),
        sa.Column("olusturma", sa.DateTime(timezone=True), nullable=False),
        sa.Column("son_gecerlilik", sa.DateTime(timezone=True), nullable=False),
        sa.Column("kullanildi", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("iptal", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.create_index("ix_telegram_kodlari_kullanici_id", "telegram_kodlari", ["kullanici_id"])
    _ayar_adi_degistir("whatsapp_bildirimi", "telegram_bildirimi")
    # WhatsApp artık kullanılmıyor: gönderilmeyi bekleyen mesaj varsa e-postayla gitsin
    op.execute("UPDATE bildirimler SET kanal = 'eposta' WHERE kanal = 'whatsapp' AND durum <> 'gonderildi'")


def downgrade() -> None:
    op.execute("UPDATE bildirimler SET kanal = 'eposta' WHERE kanal = 'telegram' AND durum <> 'gonderildi'")
    _ayar_adi_degistir("telegram_bildirimi", "whatsapp_bildirimi")
    op.drop_index("ix_telegram_kodlari_kullanici_id", table_name="telegram_kodlari")
    op.drop_table("telegram_kodlari")
    op.drop_constraint("uq_kullanicilar_telegram_chat_id", "kullanicilar", type_="unique")
    op.drop_column("kullanicilar", "telegram_koptu")
    op.drop_column("kullanicilar", "telegram_chat_id")
