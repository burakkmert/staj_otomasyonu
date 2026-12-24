"""Sunucuda hoca hesabı açar ya da rolünü değiştirir (panelde hesap yönetimi yok).

    docker compose -f docker-compose.prod.yml exec backend python -m app.hesap_ekle uye ad.soyad@balikesir.edu.tr "Ad Soyad" [kişisel_eposta]

Roller: baskan, uye, danisman, buro. Öğrenci hesabı ilk girişte kendiliğinden açılır.
Hesap sahibi e-postasına gelen kodla girer; parola yoktur. Adres her alan adından olabilir (yalnızca Gmail adresi
olan hesap da açılır): IZINLI_ALAN_ADLARI dışındaki bir adresle ancak bu komutla açılmış hesap girebilir.
İsteğe bağlı kişisel e-posta yazılırsa hesap iki adresle de girer; kod giriş ekranına yazılan adrese gider.
Sonradan eklemek ya da silmek için: python -m app.personel_eposta <eposta> <kişisel|->
"""

import sys

from sqlalchemy import func, select

from app.giris import alan_adi_izinli
from app.modeller import Kullanici, Rol
from app.personel_eposta import kisisel_eposta_degistir
from app.veritabani import OturumYap

ROLLER = {"baskan": Rol.baskan, "uye": Rol.uye, "danisman": Rol.danisman, "buro": Rol.buro}


def hesap_ekle(rol: str, eposta: str, ad: str | None, kisisel: str | None = None) -> str:
    if rol not in ROLLER:
        raise ValueError(f"Rol {', '.join(ROLLER)} olmalı.")
    eposta = eposta.strip().lower()
    if "@" not in eposta:
        raise ValueError("Geçerli bir e-posta adresi yazın.")
    with OturumYap() as db:
        sahibi = db.scalar(select(Kullanici).where(func.lower(Kullanici.kisisel_eposta) == eposta).limit(1))
        if sahibi is not None:
            kimin = "bir öğrencinin" if sahibi.rol == Rol.ogrenci else "başka bir hesabın"
            raise ValueError(f"Bu adres {kimin} kişisel e-postası olarak kayıtlı; başka bir adres yazın.")
        kullanici = db.scalar(select(Kullanici).where(func.lower(Kullanici.eposta) == eposta))
        if kullanici is None:
            kullanici = Kullanici(eposta=eposta, ad_soyad=ad, rol=ROLLER[rol])
            db.add(kullanici)
            db.flush()
            sonuc = "açıldı"
        else:
            kullanici.rol = ROLLER[rol]
            kullanici.ad_soyad = ad or kullanici.ad_soyad
            sonuc = "güncellendi"
        if kisisel:
            kisisel_eposta_degistir(db, kullanici, kisisel, None)    # geçersizse ValueError; hiçbir şey yazılmaz
        db.commit()
        kisisel_not = f" Kişisel e-posta: {kullanici.kisisel_eposta}." if kisisel else ""
    not_ = "" if alan_adi_izinli(eposta) else " Alan adı izinli listede değil; bu hesap yine de bu adresle girebilir."
    return f"{eposta} hesabı {sonuc} ({rol}).{kisisel_not}{not_}"


if __name__ == "__main__":
    if len(sys.argv) not in (3, 4, 5):
        print(__doc__)
        sys.exit(2)
    try:
        print(hesap_ekle(sys.argv[1], sys.argv[2], (sys.argv[3] if len(sys.argv) >= 4 else "") or None,
                         sys.argv[4] if len(sys.argv) == 5 else None))
    except ValueError as e:
        print(e)
        sys.exit(1)
