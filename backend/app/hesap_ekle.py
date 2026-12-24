"""Sunucuda hoca hesabı açar ya da rolünü değiştirir (panelde hesap yönetimi yok).

    docker compose -f docker-compose.prod.yml exec backend python -m app.hesap_ekle uye ad.soyad@balikesir.edu.tr "Ad Soyad"

Roller: baskan, uye, danisman, buro. Öğrenci hesabı ilk girişte kendiliğinden açılır.
Hesap sahibi e-postasına gelen kodla girer; parola yoktur.
"""

import sys

from sqlalchemy import select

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
        kullanici = db.scalar(select(Kullanici).where(Kullanici.eposta == eposta))
        if kullanici is None:
            db.add(Kullanici(eposta=eposta, ad_soyad=ad, rol=ROLLER[rol]))
            sonuc = "açıldı"
        else:
            kullanici.rol = ROLLER[rol]
            kullanici.ad_soyad = ad or kullanici.ad_soyad
            sonuc = "güncellendi"
        db.commit()
    return f"{eposta} hesabı {sonuc} ({rol})."


if __name__ == "__main__":
    if len(sys.argv) not in (3, 4):
        print(__doc__)
        sys.exit(2)
    try:
        print(hesap_ekle(sys.argv[1], sys.argv[2], sys.argv[3] if len(sys.argv) == 4 else None))
    except ValueError as e:
        print(e)
        sys.exit(1)
