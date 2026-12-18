"""Yönetim paneli: değişiklik geçmişi tablosu; EK-1'in iki geçerli sürümü ayara taşındı

Revision ID: f5a8b2d3c461
Revises: e4f7a9c1b250
Create Date: 2026-12-18
"""

import sqlalchemy as sa
from alembic import op

revision = 'f5a8b2d3c461'
down_revision = 'e4f7a9c1b250'
branch_labels = None
depends_on = None

# EK-1 başlık kutusunun ortak alanları ve iki geçerli sürümü (güncel_ayarlar 4. bölüm, 18 Aralık 2026)
EK1_EK = {
    "ilk_yayin_tarihi": "2025-03-19",
    "sayfa_no": "1/1",
    "gecerli_surumler": [
        {"revizyon_no": "00", "revizyon_tarihi": None},
        {"revizyon_no": "01", "revizyon_tarihi": "2026-07-08"},
    ],
}


def _form_surumlerini_guncelle(baglanti, degistir) -> None:
    ayarlar = sa.table("ayarlar", sa.column("id", sa.Integer), sa.column("ad", sa.String),
                       sa.column("deger", sa.JSON))
    for ayar_id, deger in baglanti.execute(
        sa.select(ayarlar.c.id, ayarlar.c.deger).where(ayarlar.c.ad == "form_surumleri")
    ).all():
        if not isinstance(deger, dict) or "EK-1" not in deger:
            continue
        yeni = dict(deger)
        yeni["EK-1"] = degistir(dict(deger["EK-1"]))
        baglanti.execute(ayarlar.update().where(ayarlar.c.id == ayar_id).values(deger=yeni))


def upgrade() -> None:
    op.create_table(
        "panel_gecmisi",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("donem_id", sa.Integer(), sa.ForeignKey("donemler.id", ondelete="CASCADE"), nullable=False),
        sa.Column("tur", sa.String(20), nullable=False),
        sa.Column("anahtar", sa.String(100), nullable=False),
        sa.Column("eski", sa.JSON(), nullable=True),
        sa.Column("yeni", sa.JSON(), nullable=True),
        sa.Column("etkilenen", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("geri_alinan_id", sa.Integer(), sa.ForeignKey("panel_gecmisi.id"), nullable=True),
        sa.Column("degistiren_id", sa.Integer(), sa.ForeignKey("kullanicilar.id"), nullable=True),
        sa.Column("zaman", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_panel_gecmisi_donem_id", "panel_gecmisi", ["donem_id"])

    def ekle(ek1: dict) -> dict:
        return {**EK1_EK, **ek1}

    _form_surumlerini_guncelle(op.get_bind(), ekle)


def downgrade() -> None:
    def cikar(ek1: dict) -> dict:
        return {k: v for k, v in ek1.items() if k not in EK1_EK}

    _form_surumlerini_guncelle(op.get_bind(), cikar)
    op.drop_index("ix_panel_gecmisi_donem_id", table_name="panel_gecmisi")
    op.drop_table("panel_gecmisi")
