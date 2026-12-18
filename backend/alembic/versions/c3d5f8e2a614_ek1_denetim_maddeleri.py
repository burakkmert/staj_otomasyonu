"""EK-1 denetim maddeleri

güncel_ayarlar.md 4. sürüm, 13. bölüm: 44-55 numaralı kontroller her dönemin kontrol
listesine eklenir; 1, 20, 24 ve 25 numaralı maddelerin açıklaması ve kararı veren güncellenir.
20 numaralı madde "hocaya düşer"den "mesaj"a geçer (başkan değiştirmediyse).
54 numaralı kontrolün gün sayısı için "teslim_en_az_gun_once" ayarı eklenir.

Revision ID: c3d5f8e2a614
Revises: b7e1c4a90d21
Create Date: 2026-12-18 12:30:00
"""
import json

from alembic import op
import sqlalchemy as sa


revision = 'c3d5f8e2a614'
down_revision = 'b7e1c4a90d21'
branch_labels = None
depends_on = None

YENI = [
    (44, "Öğrenci no 12 hane, YYYY13709NNN, yıl 2015 ile bu yıl arası", "Kod"),
    (45, "Ad soyad yalnızca harf ve boşluk, en az iki sözcük, her sözcük en az iki harf", "Kod"),
    (46, "TC 99 ile başlıyorsa uyruk yazılmış", "Kod"),
    (47, "Öğrenci telefonu cep telefonu (5 ile başlayan 10 hane)", "Kod"),
    (48, "Firma ve yetkili telefonu biçime uyuyor; kısa ve dahili numara yanlış, yetkilide firma numarası "
         "yazılıysa dahili kabul; kaşe istisnası", "Kod"),
    (49, "Firma ve yetkili e-postası biçime uyuyor; kaşe istisnası", "Kod"),
    (50, "Çalışan sayısı sıfırdan büyük (yazıyla da olabilir)", "Yapay zeka"),
    (51, "Mühendis sayısı sıfırdan büyük ve alanı yazılmış", "Yapay zeka"),
    (52, "Yurt dışı, cumartesi ve ücret alanları E, H, Evet ya da Hayır", "Kod"),
    (53, "Yetkili adı harflerden oluşuyor (unvan ve noktalı baş harf kabul), görev unvanı dolu", "Kod"),
    (54, "Onay tarihi yazılmış, yükleme tarihinden sonra değil; yükleme staj başlangıcından en az 20 gün önce",
     "Kod"),
    (55, "\"Yapacağı Staj Türü ve Gün Sayısı\" alanında 20 gün yazıyor", "Kod"),
]

# no -> (yeni açıklama, yeni kararı veren, eski açıklama, eski kararı veren)
DEGISEN = {
    1: ("Geçerli form sürümü kullanılmış, başlık kutusu değiştirilmemiş (EK-1'de iki sürüm geçerli)",
        "Yapay zeka okur, kod karar verir", "Güncel form kullanılmış", "Kod"),
    20: ("Yaz stajı güz dersleri başlamadan bitiyor", "Kod",
         "Yaz stajı güz dersleri başlamadan bitiyor", "Kod"),
    24: ("İşyeri imzası ve kaşesi var, ıslak, resim olarak yapıştırılmamış", "Yapay zeka ve PDF incelemesi",
         "İşyeri imzası ve kaşesi var", "Yapay zeka"),
    25: ("Öğrencinin imzası ve tarihi var; imza ıslak, resim olarak yapıştırılmamış",
         "Yapay zeka ve PDF incelemesi", "Öğrencinin imzası ve tarihi var", "Yapay zeka"),
}

maddeler = sa.table(
    "kontrol_maddeleri",
    sa.column("donem_id", sa.Integer), sa.column("no", sa.Integer), sa.column("belge", sa.String),
    sa.column("aciklama", sa.String), sa.column("karar_veren", sa.String), sa.column("sorun_olursa", sa.String),
    sa.column("sabit", sa.Boolean), sa.column("acik", sa.Boolean),
)


def upgrade() -> None:
    baglanti = op.get_bind()
    donemler = [r[0] for r in baglanti.execute(sa.text("SELECT id FROM donemler"))]
    for donem_id in donemler:
        mevcut = {r[0] for r in baglanti.execute(
            sa.text("SELECT no FROM kontrol_maddeleri WHERE donem_id = :d"), {"d": donem_id})}
        satirlar = [
            {"donem_id": donem_id, "no": no, "belge": "EK-1", "aciklama": aciklama, "karar_veren": karar,
             "sorun_olursa": "mesaj", "sabit": False, "acik": True}
            for no, aciklama, karar in YENI if no not in mevcut
        ]
        if satirlar:
            op.bulk_insert(maddeler, satirlar)
        ayar_var = baglanti.execute(sa.text(
            "SELECT 1 FROM ayarlar WHERE donem_id = :d AND ad = 'teslim_en_az_gun_once'"), {"d": donem_id}).first()
        if not ayar_var:
            baglanti.execute(sa.text(
                "INSERT INTO ayarlar (donem_id, ad, deger, acik) VALUES (:d, 'teslim_en_az_gun_once', CAST(:v AS json), true)"
            ), {"d": donem_id, "v": json.dumps(20)})
    for no, (aciklama, karar, _, _) in DEGISEN.items():
        baglanti.execute(sa.text(
            "UPDATE kontrol_maddeleri SET aciklama = :a, karar_veren = :k WHERE no = :n"
        ), {"a": aciklama, "k": karar, "n": no})
    baglanti.execute(sa.text(
        "UPDATE kontrol_maddeleri SET sorun_olursa = 'mesaj' WHERE no = 20 AND sorun_olursa = 'hocaya_duser'"
    ))


def downgrade() -> None:
    baglanti = op.get_bind()
    baglanti.execute(sa.text("DELETE FROM kontrol_maddeleri WHERE no BETWEEN 44 AND 55"))
    baglanti.execute(sa.text("DELETE FROM ayarlar WHERE ad = 'teslim_en_az_gun_once'"))
    for no, (_, _, aciklama, karar) in DEGISEN.items():
        baglanti.execute(sa.text(
            "UPDATE kontrol_maddeleri SET aciklama = :a, karar_veren = :k WHERE no = :n"
        ), {"a": aciklama, "k": karar, "n": no})
    baglanti.execute(sa.text(
        "UPDATE kontrol_maddeleri SET sorun_olursa = 'hocaya_duser' WHERE no = 20 AND sorun_olursa = 'mesaj'"
    ))
