"""Sunucuda hoca hesabı açar ya da rolünü değiştirir (panelde hesap yönetimi yok).

    docker compose -f docker-compose.prod.yml exec backend python -m app.hesap_ekle uye ad.soyad@balikesir.edu.tr "Ad Soyad"

Roller: baskan, uye, danisman, buro. Öğrenci hesabı ilk girişte kendiliğinden açılır.
Hesap sahibi e-postasına gelen kodla girer; parola yoktur. Adres her alan adından olabilir (kişisel adres de):
IZINLI_ALAN_ADLARI dışındaki bir adresle ancak bu komutla açılmış hesap girebilir.
"""

import sys

from sqlalchemy import select

from app.giris import alan_adi_izinli
from app.modeller import Kullanici, Rol
from app.veritabani import OturumYap

ROLLER = {"baskan": Rol.baskan, "uye": Rol.uye, "danisman": Rol.danisman, "buro": Rol.buro}


def hesap_ekle(rol: str, eposta: str, ad: str | None) -> str:
    if rol not in ROLLER:
        raise ValueError(f"Rol {', '.join(ROLLER)} olmalı.")
    eposta = eposta.strip().lower()
    if "@" not in eposta:
        raise ValueError("Geçerli bir e-posta adresi yazın.")
    with OturumYap() as db:
        if db.scalar(select(Kullanici.id).where(Kullanici.kisisel_eposta == eposta)) is not None:
            raise ValueError("Bu adres bir öğrencinin kişisel e-postası olarak kayıtlı; başka bir adres yazın.")
        kullanici = db.scalar(select(Kullanici).where(Kullanici.eposta == eposta))
        if kullanici is None:
            db.add(Kullanici(eposta=eposta, ad_soyad=ad, rol=ROLLER[rol]))
            sonuc = "açıldı"
        else:
            kullanici.rol = ROLLER[rol]
            kullanici.ad_soyad = ad or kullanici.ad_soyad
            sonuc = "güncellendi"
        db.commit()
    not_ = "" if alan_adi_izinli(eposta) else " Alan adı izinli listede değil; bu hesap yine de bu adresle girebilir."
    return f"{eposta} hesabı {sonuc} ({rol}).{not_}"


if __name__ == "__main__":
    if len(sys.argv) not in (3, 4):
        print(__doc__)
        sys.exit(2)
    try:
        print(hesap_ekle(sys.argv[1], sys.argv[2], sys.argv[3] if len(sys.argv) == 4 else None))
    except ValueError as e:
        print(e)
        sys.exit(1)
