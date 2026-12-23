"""Başvuru zamanı, geç başvuru ve pazartesi dışı başlangıç (23 Aralık 2026 kararları)

- basvurular: pazartesi dışı başlangıç sebebi, geç başvuruya tanınan istisna
- 2027 yaz dönemi: 1 Haziran - 15 Temmuz (eski hesaplanan tarihler değişmediyse)
- ayarlar: EK-1 en az 10 gün önce (20 idiyse); teslim süresi 30 gün; başvuruya 1 gün ek süre
- kontrol maddeleri 15, 18, 43, 54'ün açıklaması

Eski ayar satırları (teslim_suresi_ay, basvuru_acilis_is_gunu, basvuru_kapanis_is_gunu) silinmez;
kod artık okumaz.

Revision ID: a1c5e7f20b14
Revises: d4b7e9c1f358
Create Date: 2026-12-23
"""

import json

import sqlalchemy as sa
from alembic import op

revision = 'a1c5e7f20b14'
down_revision = 'd4b7e9c1f358'
branch_labels = None
depends_on = None

MADDELER = {
    15: ("Staj iş günü başlıyor; pazartesi dışında başlıyorsa sebep yazılmış, karar komisyonda",
         "Staj pazartesi başlıyor ya da başka gün için hoca onayı var"),
    18: ("Başvuru, başvuru döneminde yapılmış (yaz: 1 Haziran - 15 Temmuz; dönem içi: ayın 10'una kadar)",
         "Başvuru, herkes için aynı olan başvuru döneminde yapılmış"),
    43: ("Defter ve sicil fişi süresinde (30 gün) teslim edilmiş",
         "Defter ve sicil fişi süresinde teslim edilmiş"),
    54: ("Onay tarihi yazılmış, yükleme tarihinden sonra değil; yükleme staj başlangıcından en az 10 gün önce, "
         "değilse geç başvuru uyarısı ve komisyona işaretli",
         "Onay tarihi yazılmış, yükleme tarihinden sonra değil; yükleme staj başlangıcından en az 20 gün önce"),
}


def _ayar_ekle(baglanti, ad: str, deger) -> None:
    baglanti.execute(sa.text(
        "INSERT INTO ayarlar (donem_id, ad, deger, acik) "
        "SELECT d.id, CAST(:ad AS varchar), CAST(:deger AS json), true FROM donemler d "
        "WHERE NOT EXISTS (SELECT 1 FROM ayarlar a WHERE a.donem_id = d.id AND a.ad = CAST(:ad AS varchar))"
    ), {"ad": ad, "deger": json.dumps(deger)})


def upgrade() -> None:
    op.add_column("basvurular", sa.Column("baslangic_sebebi", sa.Text(), nullable=True))
    op.add_column("basvurular", sa.Column("gec_istisna_zamani", sa.DateTime(timezone=True), nullable=True))
    op.add_column("basvurular", sa.Column("gec_istisna_veren_id", sa.Integer(),
                                          sa.ForeignKey("kullanicilar.id"), nullable=True))
    op.add_column("basvurular", sa.Column("gec_istisna_notu", sa.Text(), nullable=True))

    b = op.get_bind()
    b.execute(sa.text(
        "UPDATE donemler SET acilis = '2027-06-01', kapanis = '2027-07-15' "
        "WHERE yil = 2027 AND staj_turu = 'yaz' AND acilis = '2027-05-24' AND kapanis = '2027-06-14'"))
    b.execute(sa.text(
        "UPDATE ayarlar SET deger = CAST('10' AS json) "
        "WHERE ad = 'teslim_en_az_gun_once' AND CAST(deger AS text) = '20'"))
    _ayar_ekle(b, "teslim_suresi_gun", 30)
    _ayar_ekle(b, "basvuru_ek_sure_gun", 1)
    for no, (yeni, eski) in MADDELER.items():
        b.execute(sa.text("UPDATE kontrol_maddeleri SET aciklama = :yeni WHERE no = :no AND aciklama = :eski"),
                  {"yeni": yeni, "eski": eski, "no": no})


def downgrade() -> None:
    b = op.get_bind()
    for no, (yeni, eski) in MADDELER.items():
        b.execute(sa.text("UPDATE kontrol_maddeleri SET aciklama = :eski WHERE no = :no AND aciklama = :yeni"),
                  {"yeni": yeni, "eski": eski, "no": no})
    b.execute(sa.text("DELETE FROM ayarlar WHERE ad IN ('teslim_suresi_gun', 'basvuru_ek_sure_gun')"))
    b.execute(sa.text(
        "UPDATE ayarlar SET deger = CAST('20' AS json) "
        "WHERE ad = 'teslim_en_az_gun_once' AND CAST(deger AS text) = '10'"))
    b.execute(sa.text(
        "UPDATE donemler SET acilis = '2027-05-24', kapanis = '2027-06-14' "
        "WHERE yil = 2027 AND staj_turu = 'yaz' AND acilis = '2027-06-01' AND kapanis = '2027-07-15'"))
    op.drop_column("basvurular", "gec_istisna_notu")
    op.drop_column("basvurular", "gec_istisna_veren_id")
    op.drop_column("basvurular", "gec_istisna_zamani")
    op.drop_column("basvurular", "baslangic_sebebi")
