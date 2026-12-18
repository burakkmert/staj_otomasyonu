"""TC kimlik no ve IBAN şifreleme

Var olan kayıtlardaki TC ve IBAN değerlerini şifreler (app.sifreleme):
- okumalar.veri ve okumalar.duzeltmeler içindeki tc_kimlik_no ve iban,
- onaylar.bilgiler içindeki C ve U sütunları,
- islem_kaydi: bu iki alanın düzeltme kayıtlarında eski/yeni/okunan gizlenir, tam değer
  ayrinti.sifreli içinde şifreli saklanır (geri dönüşte buradan geri yazılır).

Şema değişmez, yalnızca veri değişir. Anahtar .env'deki STAJ_SIFRELEME_ANAHTARI'dır;
şifrelenecek kayıt varken anahtar yoksa göç durur, hiçbir şey düz kalmaz ya da bozulmaz.
Geri dönüş (downgrade) aynı anahtarla değerleri düz hale getirir.

Revision ID: e4f7a9c1b250
Revises: c3d5f8e2a614
Create Date: 2026-12-18 18:00:00
"""
from alembic import op
import sqlalchemy as sa

from app import sifreleme

revision = 'e4f7a9c1b250'
down_revision = 'c3d5f8e2a614'
branch_labels = None
depends_on = None

# (tablo, sütun, dönüştürücü)
SUTUNLAR = [
    ("okumalar", "veri", "okuma_verisi"),
    ("okumalar", "duzeltmeler", "duzeltmeler"),
    ("onaylar", "bilgiler", "ek3_ozeti"),
]
DUZELTME_ISLEMLERI = ("duzeltme", "duzeltme_geri_alindi")


def _json_guncelle(baglanti, tablo: str, sutun: str, kimlik: int, deger) -> None:
    baglanti.execute(
        sa.text(f"UPDATE {tablo} SET {sutun} = :deger WHERE id = :id").bindparams(
            sa.bindparam("deger", type_=sa.JSON)),
        {"deger": deger, "id": kimlik},
    )


def _sutunlari_donustur(islem) -> None:
    baglanti = op.get_bind()
    for tablo, sutun, ad in SUTUNLAR:
        donustur = sifreleme.DONUSTURUCULER[ad]
        for kimlik, deger in baglanti.execute(sa.text(f"SELECT id, {sutun} FROM {tablo}")).all():
            yeni = donustur(deger, islem)
            if yeni != deger:
                _json_guncelle(baglanti, tablo, sutun, kimlik, yeni)


def _duzeltme_kayitlari():
    return op.get_bind().execute(sa.text(
        "SELECT id, eski, yeni, ayrinti FROM islem_kaydi WHERE islem IN :islemler"
    ).bindparams(sa.bindparam("islemler", expanding=True)), {"islemler": list(DUZELTME_ISLEMLERI)}).all()


def upgrade() -> None:
    _sutunlari_donustur(sifreleme.sifrele)
    baglanti = op.get_bind()
    for kimlik, eski, yeni, ayrinti in _duzeltme_kayitlari():
        if not isinstance(ayrinti, dict) or not sifreleme.hassas_mi(ayrinti.get("alan", "")):
            continue
        if "sifreli" in ayrinti:
            continue
        alan = ayrinti["alan"]
        ayrinti = {**ayrinti, "sifreli": {
            "eski": sifreleme.sifrele(eski), "yeni": sifreleme.sifrele(yeni),
            "okunan": sifreleme.sifrele(ayrinti.get("okunan")),
        }, "okunan": sifreleme.gizle(alan, ayrinti.get("okunan"))}
        baglanti.execute(
            sa.text("UPDATE islem_kaydi SET eski = :eski, yeni = :yeni, ayrinti = :ayrinti WHERE id = :id")
            .bindparams(sa.bindparam("ayrinti", type_=sa.JSON)),
            {"eski": sifreleme.gizle(alan, eski), "yeni": sifreleme.gizle(alan, yeni), "ayrinti": ayrinti,
             "id": kimlik},
        )


def downgrade() -> None:
    _sutunlari_donustur(sifreleme.coz)
    baglanti = op.get_bind()
    for kimlik, _eski, _yeni, ayrinti in _duzeltme_kayitlari():
        if not isinstance(ayrinti, dict) or "sifreli" not in ayrinti:
            continue
        sifreli = ayrinti["sifreli"]
        ayrinti = {k: v for k, v in ayrinti.items() if k != "sifreli"}
        ayrinti["okunan"] = sifreleme.coz(sifreli.get("okunan"))
        baglanti.execute(
            sa.text("UPDATE islem_kaydi SET eski = :eski, yeni = :yeni, ayrinti = :ayrinti WHERE id = :id")
            .bindparams(sa.bindparam("ayrinti", type_=sa.JSON)),
            {"eski": sifreleme.coz(sifreli.get("eski")), "yeni": sifreleme.coz(sifreli.get("yeni")),
             "ayrinti": ayrinti, "id": kimlik},
        )
