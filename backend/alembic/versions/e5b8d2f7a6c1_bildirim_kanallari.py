"""Bildirim kanalları: bu cihazda bildirim (web push) abonelikleri; WhatsApp izni kalktı
(hoca_kararlari 9. bölüm). Eski bildirim kayıtlarındaki "whatsapp" kanal adı geçmiş olarak durur.

Revision ID: e5b8d2f7a6c1
Revises: d7a3c9e1f402
Create Date: 2026-12-24
"""

import sqlalchemy as sa
from alembic import op

revision = 'e5b8d2f7a6c1'
down_revision = 'd7a3c9e1f402'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "push_abonelikleri",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("kullanici_id", sa.Integer(), sa.ForeignKey("kullanicilar.id", ondelete="CASCADE"), nullable=False,
                  index=True),
        sa.Column("endpoint", sa.String(1000), nullable=False, unique=True),
        sa.Column("p256dh", sa.String(200), nullable=False),
        sa.Column("auth", sa.String(100), nullable=False),
        sa.Column("olusturma", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.drop_column("kullanicilar", "whatsapp_izni")


def downgrade() -> None:
    op.add_column("kullanicilar", sa.Column("whatsapp_izni", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.drop_table("push_abonelikleri")
