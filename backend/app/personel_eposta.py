"""Personelin (komisyon, danışman, büro) kişisel e-postası.

Okulun e-posta sunucusu otomatik postaları geri çevirebildiği için personel hesabına isteğe bağlı bir kişisel
adres (ör. Gmail) eklenir. Personel giriş ekranına kurum ya da kişisel adresini yazar; kod yazdığı adrese gider.
Öğrencilerin bağlı kişisel e-postasıyla aynı sütun (kullanicilar.kisisel_eposta) kullanılır: bir adres hem bir
öğrencinin hem bir hocanın kişisel adresi olamaz.

Sunucuda:
    docker compose -f docker-compose.prod.yml exec backend python -m app.personel_eposta <eposta> <kişisel|->

"-" kişisel adresi siler. Panelde başkan da değiştirir (yonetim/personel). Her değişiklik işlem kaydına yazılır.
"""

import re
import sys

from sqlalchemy import func, or_, select, update
from sqlalchemy.orm import Session

from app.modeller import GirisKodu, IslemKaydi, Kullanici, Rol
from app.veritabani import OturumYap

EPOSTA_DUZENI = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")


class AdresHatasi(ValueError):
    """Kişisel adres yazılamaz (biçim, okul adresi ya da başka hesapta)."""


def personel_bul(db: Session, eposta: str) -> Kullanici | None:
    """Kurum e-postası (hesap e-postası) bu olan personel hesabı; büyük/küçük harf duyarsız."""
    return db.scalar(select(Kullanici).where(
        func.lower(Kullanici.eposta) == eposta.strip().lower(), Kullanici.rol != Rol.ogrenci).limit(1))


def kisisel_adres_dogrula(db: Session, kullanici: Kullanici, metin: str) -> str:
    """Yazılan adresi küçük harfe çevirip denetler: geçerli, hesabın kendi kurum adresi değil, başka bir hesabın
    e-postası ya da kişisel e-postası değil ve öğrenci okul adresi (OGRENCI_ALAN_ADLARI) değil."""
    from app.giris import ogrenci_alan_adi_mi     # döngüsel içe aktarmayı önlemek için

    adres = metin.strip().lower()
    if not EPOSTA_DUZENI.fullmatch(adres):
        raise AdresHatasi("Geçerli bir e-posta adresi yazın.")
    if adres == kullanici.eposta.lower():
        raise AdresHatasi("Bu adres hesabın kurum e-postası; kişisel e-posta farklı olmalı.")
    baska = db.scalar(select(Kullanici.id).where(
        Kullanici.id != kullanici.id,
        or_(func.lower(Kullanici.eposta) == adres, func.lower(Kullanici.kisisel_eposta) == adres),
    ).limit(1))
    if baska is not None:
        raise AdresHatasi("Bu adres başka bir hesapta kayıtlı; başka bir adres yazın.")
    if ogrenci_alan_adi_mi(adres):
        raise AdresHatasi("Öğrenci okul adresi kişisel e-posta olarak yazılamaz.")
    return adres


def kisisel_eposta_degistir(db: Session, kullanici: Kullanici, metin: str | None,
                            degistiren: Kullanici | None) -> bool:
    """Personelin kişisel e-postasını yazar (metin boş ya da None ise siler). Değişmediyse False.
    Eski adrese gönderilmiş, kullanılmamış giriş kodları iptal olur; değişiklik işlem kaydına yazılır.
    Commit çağırana bırakılır."""
    if kullanici.rol == Rol.ogrenci:
        raise AdresHatasi("Bu hesap bir öğrenci hesabı; öğrencinin kişisel e-postası \"Öğrenci girişi\"nden sıfırlanır.")
    yeni = kisisel_adres_dogrula(db, kullanici, metin) if metin and metin.strip() else None
    eski = kullanici.kisisel_eposta
    if (eski or None) == yeni:
        return False
    if eski:
        db.execute(update(GirisKodu).where(GirisKodu.eposta == eski, GirisKodu.kullanildi.is_(False))
                   .values(iptal=True))
    kullanici.kisisel_eposta = yeni
    db.add(IslemKaydi(
        kullanici_id=degistiren.id if degistiren else None, islem="personel_kisisel_eposta",
        eski=(eski or "")[:100] or None, yeni=(yeni or "")[:100] or None,
        neden=None if degistiren else "Sunucuda komutla değiştirildi.",
        ayrinti={"personel_id": kullanici.id},
    ))
    return True


def komut(eposta: str, kisisel: str) -> str:
    """Sunucu komutu: personel-eposta <eposta> <kişisel|->."""
    with OturumYap() as db:
        kullanici = personel_bul(db, eposta)
        if kullanici is None:
            raise AdresHatasi(f"{eposta.strip().lower()} adresiyle personel hesabı yok.")
        sil = kisisel.strip() == "-"
        degisti = kisisel_eposta_degistir(db, kullanici, None if sil else kisisel, None)
        db.commit()
        if not degisti:
            return f"{kullanici.eposta}: değişiklik yok."
        if sil:
            return f"{kullanici.eposta}: kişisel e-posta silindi."
        return f"{kullanici.eposta}: kişisel e-posta {kullanici.kisisel_eposta} olarak kaydedildi."


if __name__ == "__main__":
    if len(sys.argv) != 3:
        print(__doc__)
        sys.exit(2)
    try:
        print(komut(sys.argv[1], sys.argv[2]))
    except ValueError as e:
        print(e)
        sys.exit(1)
