"""Başlangıç verisi: takvim, tatiller, 2027 yaz dönemi, ayarlar ve uydurma kullanıcılar.

Kaç kez çalıştırılırsa çalıştırılsın aynı sonucu verir: var olan kaydı tekrar eklemez.
Bütün kullanıcılar uydurmadır; başkan dışındakiler @ornek.test adresindedir.

Çalıştırma: python -m app.baslangic_verisi
"""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import ayarlar
from app.modeller import (
    AkademikTakvim,
    Donem,
    Kullanici,
    Rol,
    StajTuru,
    Tatil,
    TatilTuru,
)
from app.takvim import bahar_butunlemesi_son_gun, takvimi_yukle
from app.takvim_verisi import (
    AKADEMIK_TAKVIM_2026_2027,
    AKADEMIK_YIL,
    TAM_TATILLER_2027,
    YARIM_GUNLER_2027,
)
from app.tarih import basvuru_donemi_oner, en_erken_baslangic
from app.veritabani import OturumYap
from app.yapilandirma import yapilandirma

UYDURMA_OGRENCILER = [
    ("ogrenci1@ornek.test", "Deneme Öğrenci Bir", "000000001"),
    ("ogrenci2@ornek.test", "Deneme Öğrenci İki", "000000002"),
]


def _kullanici(db: Session, eposta: str, ad: str, rol: Rol, ogrenci_no: str | None = None) -> None:
    eposta = eposta.lower()
    if db.scalar(select(Kullanici).where(Kullanici.eposta == eposta)) is None:
        db.add(Kullanici(eposta=eposta, ad_soyad=ad, rol=rol, ogrenci_no=ogrenci_no))


def yukle(db: Session) -> None:
    for olay, bas, son in AKADEMIK_TAKVIM_2026_2027:
        if db.scalar(select(AkademikTakvim).where(
            AkademikTakvim.akademik_yil == AKADEMIK_YIL, AkademikTakvim.olay == olay
        )) is None:
            db.add(AkademikTakvim(akademik_yil=AKADEMIK_YIL, olay=olay, baslangic=bas, bitis=son))

    mevcut_tatiller = set(db.scalars(select(Tatil.tarih)))
    for liste, tur in ((TAM_TATILLER_2027, TatilTuru.tam), (YARIM_GUNLER_2027, TatilTuru.yarim)):
        for tarih, ad in liste:
            if tarih not in mevcut_tatiller:
                db.add(Tatil(tarih=tarih, tur=tur, ad=ad))
    db.flush()

    # 2027 yaz dönemi. Tarihler kurala göre hesaplanır (24 Mayıs - 14 Haziran, Geçici).
    donem = db.scalar(select(Donem).where(Donem.yil == 2027, Donem.staj_turu == StajTuru.yaz))
    if donem is None:
        en_erken = en_erken_baslangic(bahar_butunlemesi_son_gun(db, AKADEMIK_YIL))
        acilis, kapanis = basvuru_donemi_oner(en_erken, takvimi_yukle(db))
        donem = Donem(yil=2027, staj_turu=StajTuru.yaz, acilis=acilis, kapanis=kapanis)
        db.add(donem)
        db.flush()
    ayarlar.varsayilanlari_yaz(db, donem)

    _kullanici(db, yapilandirma().baskan_eposta, "Komisyon Başkanı (deneme)", Rol.baskan)
    for eposta, ad, no in UYDURMA_OGRENCILER:
        _kullanici(db, eposta, ad, Rol.ogrenci, no)


def main() -> None:
    with OturumYap() as db:
        yukle(db)
        db.commit()
    print("Başlangıç verisi hazır.")


if __name__ == "__main__":
    main()
