"""Acil durum giriş kodu: e-posta ulaşmıyorsa sunucuda bir hesap için kod üretir ve ekrana yazar.

    ./sunucu/staj.sh kod-uret ad.soyad@balikesir.edu.tr
    docker compose -f docker-compose.prod.yml exec backend python -m app.kod_uret <eposta>

Kod 30 dakika geçerli ve tek kullanımlıktır; e-posta gönderilmez. Üretildiği işlem kaydına yazılır (kodun kendisi
değil). Adres bir hesabın e-postası ya da bir öğrencinin bağlı kişisel e-postası olmalı. Kişi giriş ekranında her
zamanki gibi "Doğrulama kodu gönder"e basar (geçerli acil durum kodu varsa yeni kod gitmez) ve bu kodu yazar.
"""

import secrets
import sys
from datetime import timedelta

from sqlalchemy import or_, select, update

from app import saat
from app.giris import KOD_HANE, kod_ozeti
from app.modeller import GirisKodu, IslemKaydi, Kullanici, Rol
from app.veritabani import OturumYap

GECERLILIK = timedelta(minutes=30)


def kod_uret(eposta: str) -> tuple[str, str]:
    """(kod, açıklama). Hesap bulunamazsa ValueError."""
    eposta = eposta.strip().lower()
    with OturumYap() as db:
        kullanici = db.scalar(select(Kullanici).where(
            or_(Kullanici.eposta == eposta, Kullanici.kisisel_eposta == eposta)).limit(1))
        if kullanici is None:
            raise ValueError(f"{eposta} adresiyle kayıtlı hesap yok.")
        kisisel = kullanici.eposta != eposta     # öğrencinin bağlı kişisel e-postası
        numara = kullanici.ogrenci_no if kisisel else None
        simdi = saat.simdi()
        db.execute(update(GirisKodu).where(GirisKodu.eposta == eposta, GirisKodu.kullanildi.is_(False))
                   .values(iptal=True))
        kod = f"{secrets.randbelow(10**KOD_HANE):0{KOD_HANE}d}"
        db.add(GirisKodu(eposta=eposta, ogrenci_no=numara, kod_ozeti=kod_ozeti(kod), olusturma=simdi,
                         son_gecerlilik=simdi + GECERLILIK, kaynak="komut"))
        db.add(IslemKaydi(kullanici_id=None, islem="acil_giris_kodu", yeni=eposta[:100],
                          neden="Sunucuda kod-uret komutuyla üretildi; e-posta gönderilmedi.",
                          ayrinti={"kullanici_id": kullanici.id, "gecerlilik_dk": int(GECERLILIK.total_seconds() // 60)}))
        db.commit()
        if kullanici.rol == Rol.ogrenci:
            nasil = (f"Öğrenci numarası {kullanici.ogrenci_no} yazılır, "
                     + ("\"Kişisel e-postam\" seçilip bu adres yazılır" if kisisel else "\"Okul e-postam\" seçilir"))
        else:
            nasil = "\"Akademik / İdari personel\" seçilip bu adres yazılır"
    bitis = (simdi + GECERLILIK).astimezone().strftime("%H.%M")
    return kod, (f"{nasil}, \"Doğrulama kodu gönder\"e basılır ve kod girilir. "
                 f"Kod {bitis}'e kadar (30 dakika) geçerli, tek kullanımlık. E-posta gönderilmedi.")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print(__doc__)
        sys.exit(2)
    try:
        kod, aciklama = kod_uret(sys.argv[1])
    except ValueError as e:
        print(e)
        sys.exit(1)
    print(f"Giriş kodu: {kod}")
    print(aciklama)
