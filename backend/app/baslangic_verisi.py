"""Başlangıç verisi: takvim, tatiller, 2027 yaz dönemi, ayarlar ve uydurma kullanıcılar.

Kaç kez çalıştırılırsa çalıştırılsın aynı sonucu verir: var olan kaydı tekrar eklemez.
Geliştirmede bütün kullanıcılar uydurmadır; başkan dışındakiler @ornek.test adresindedir.
Üretimde (ORTAM=uretim) uydurma hesap açılmaz; yalnızca BASKAN_EPOSTA'daki gerçek adres açılır.

Çalıştırma: python -m app.baslangic_verisi
"""

from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import ayarlar
from app.kontrol_listesi import maddeleri_yaz
from app.modeller import (
    AkademikTakvim,
    Donem,
    Kullanici,
    Rol,
    StajTuru,
    Tatil,
    TatilTuru,
)
from app.takvim_verisi import (
    AKADEMIK_TAKVIM_2026_2027,
    GUZ_YARIYILI_2027_2028,
    SONRAKI_AKADEMIK_YIL,
    AKADEMIK_YIL,
    TAM_TATILLER_2027,
    YARIM_GUNLER_2027,
)
from app.veritabani import OturumYap
from app.yapilandirma import uydurma_adres_mi, yapilandirma

# ornek_formlar/beklenen.json'daki formların kişileri (ogrenci9-20: 10-21 numaralı vakalar). Ad ve numara formdakiyle aynı
# olmalı; yoksa 6 numaralı kontrol (hesapla aynı mı) hep hata verir.
UYDURMA_OGRENCILER = [
    ("ogrenci1@ornek.test", "Deniz Uydurma", "202313709001", "0555 000 00 01"),
    ("ogrenci2@ornek.test", "Ege Örnekçi", "202313709002", "0555 000 00 02"),
    ("ogrenci3@ornek.test", "Ceren Denemeci", "202313709003", "0555 000 00 03"),
    ("ogrenci4@ornek.test", "Barış Hayalioğlu", "202313709004", "0555 000 00 04"),
    ("ogrenci5@ornek.test", "İrem Testsoy", "202313709005", "0555 000 00 05"),
    ("ogrenci6@ornek.test", "Kaan Sahteoğlu", "202313709006", "0555 000 00 06"),
    ("ogrenci7@ornek.test", "Melis Kurgu", "202313709007", "0555 000 00 07"),
    ("ogrenci8@ornek.test", "Onur Yapmacık", "202313709008", "0555 000 00 08"),
    ("ogrenci9@ornek.test", "Tuna Kurmaca", "202313709009", "0555 000 00 09"),
    ("ogrenci10@ornek.test", "Ada Sözdeoğlu", "202313709010", "0555 000 00 10"),
    ("ogrenci11@ornek.test", "Mert Örneklem", "202313709011", "0555 000 00 11"),
    ("ogrenci12@ornek.test", "Defne Numune", "202313709012", "0555 000 00 12"),
    ("ogrenci13@ornek.test", "Arda Denektaş", "202313709013", "0555 000 00 13"),
    ("ogrenci14@ornek.test", "Elvan Modeloğlu", "202313709014", "0555 000 00 14"),
    ("ogrenci15@ornek.test", "Cem Provacı", "202313709015", "0555 000 00 15"),
    ("ogrenci16@ornek.test", "Nil Taslakçı", "202313709016", "0555 000 00 16"),
    ("ogrenci17@ornek.test", "Emir Varsayım", "202313709017", "0555 000 00 17"),
    ("ogrenci18@ornek.test", "Derya Simgesel", "202313709018", "0555 000 00 18"),
    ("ogrenci19@ornek.test", "Poyraz Yapayer", "202313709019", "0555 000 00 19"),
    ("ogrenci20@ornek.test", "Lale Şablonoğlu", "202313709020", "0555 000 00 20"),
]


def _kullanici(
    db: Session, eposta: str, ad: str, rol: Rol, ogrenci_no: str | None = None, telefon: str | None = None
) -> None:
    """Hesap yoksa açar. Uydurma öğrenci hesabı varsa adını, numarasını ve telefonunu
    örnek formlara göre günceller (yerelde önceden açılmış hesaplar için)."""
    eposta = eposta.lower()
    kullanici = db.scalar(select(Kullanici).where(Kullanici.eposta == eposta))
    if kullanici is None:
        db.add(Kullanici(eposta=eposta, ad_soyad=ad, rol=rol, ogrenci_no=ogrenci_no, telefon=telefon))
    elif rol == Rol.ogrenci:
        kullanici.ad_soyad, kullanici.ogrenci_no = ad, ogrenci_no
        kullanici.telefon = kullanici.telefon or telefon


def yukle(db: Session) -> None:
    for olay, bas, son in AKADEMIK_TAKVIM_2026_2027:
        if db.scalar(select(AkademikTakvim).where(
            AkademikTakvim.akademik_yil == AKADEMIK_YIL, AkademikTakvim.olay == olay
        )) is None:
            db.add(AkademikTakvim(akademik_yil=AKADEMIK_YIL, olay=olay, baslangic=bas, bitis=son))
    olay, bas, son = GUZ_YARIYILI_2027_2028
    if db.scalar(select(AkademikTakvim).where(
        AkademikTakvim.akademik_yil == SONRAKI_AKADEMIK_YIL, AkademikTakvim.olay == olay
    )) is None:
        db.add(AkademikTakvim(akademik_yil=SONRAKI_AKADEMIK_YIL, olay=olay, baslangic=bas, bitis=son))

    mevcut_tatiller = set(db.scalars(select(Tatil.tarih)))
    for liste, tur in ((TAM_TATILLER_2027, TatilTuru.tam), (YARIM_GUNLER_2027, TatilTuru.yarim)):
        for tarih, ad in liste:
            if tarih not in mevcut_tatiller:
                db.add(Tatil(tarih=tarih, tur=tur, ad=ad))
    db.flush()

    # 2027 yaz dönemi: ilan edilen tarihler 1 Haziran - 15 Temmuz (güncel_ayarlar 3. bölüm). Sistem
    # "basvuru_ek_sure_gun" ayarı kadar gün daha açık kalır. Başkan panelden değiştirebilir.
    donem = db.scalar(select(Donem).where(Donem.yil == 2027, Donem.staj_turu == StajTuru.yaz))
    if donem is None:
        donem = Donem(yil=2027, staj_turu=StajTuru.yaz, acilis=date(2027, 6, 1), kapanis=date(2027, 7, 15))
        db.add(donem)
        db.flush()
    ayarlar.varsayilanlari_yaz(db, donem)
    maddeleri_yaz(db, donem)

    ayar = yapilandirma()
    if not ayar.gelistirme:
        # Üretim: uydurma hesap açılmaz. Yalnızca BASKAN_EPOSTA (gerçek bir adresse) açılır;
        # diğer hoca hesapları "python -m app.hesap_ekle" ile eklenir.
        baskan = ayar.baskan_eposta.strip()
        if baskan and not uydurma_adres_mi(baskan):
            _kullanici(db, baskan, "Komisyon Başkanı", Rol.baskan)
        else:
            print("UYARI: BASKAN_EPOSTA boş ya da uydurma; başkan hesabı açılmadı.")
        return
    if ayar.baskan_eposta.strip():
        _kullanici(db, ayar.baskan_eposta, "Komisyon Başkanı (deneme)", Rol.baskan)
    _kullanici(db, "uye@ornek.test", "Komisyon Üyesi (deneme)", Rol.uye)
    _kullanici(db, "danisman@ornek.test", "Danışman Hoca (deneme)", Rol.danisman)
    _kullanici(db, "buro@ornek.test", "Staj Bürosu (deneme)", Rol.buro)
    for eposta, ad, no, telefon in UYDURMA_OGRENCILER:
        _kullanici(db, eposta, ad, Rol.ogrenci, no, telefon)


def main() -> None:
    with OturumYap() as db:
        yukle(db)
        db.commit()
    print("Başlangıç verisi hazır.")
    if not yapilandirma().gelistirme:
        # Açılışı durdurmaz; yalnızca unutulan ayarları günlüğe yazar
        from app.uretim_denetimi import denetle, yazdir

        yazdir(denetle())


if __name__ == "__main__":
    main()
