"""Staj tarih hesapları.

Bu modül veritabanına bağlı değildir: takvimi (tatiller, yarım günler) dışarıdan alır,
yalnızca hesap yapar. Böylece her kural tek başına test edilebilir.

Kurallar docs/güncel_ayarlar.md dosyasındaki 1. ve 2. bölümlerden gelir.
"""

from __future__ import annotations

import calendar
from dataclasses import dataclass, field
from datetime import date, timedelta

# Haftanın günleri, Python'daki gibi: pazartesi 0, pazar 6
PAZARTESI, SALI, CARSAMBA, PERSEMBE, CUMA, CUMARTESI, PAZAR = range(7)

HAFTA_ICI = frozenset({PAZARTESI, SALI, CARSAMBA, PERSEMBE, CUMA})
HAFTA_ICI_VE_CUMARTESI = HAFTA_ICI | {CUMARTESI}


class TakvimEksikHatasi(Exception):
    """Tatilleri girilmemiş bir yıl için hesap yapılamaz (güncel_ayarlar 14. bölüm)."""

    def __init__(self, yil: int):
        self.yil = yil
        super().__init__(
            f"{yil} yılının resmi tatilleri girilmemiş. Tarih hesaplanamaz; "
            "önce yönetim panelinden takvimi girin."
        )


@dataclass(frozen=True)
class Takvim:
    """Hesapta kullanılan tatil bilgisi."""

    tam_tatiller: frozenset[date]
    yarim_gunler: frozenset[date]
    girilen_yillar: frozenset[int]

    def yili_kontrol_et(self, gun: date) -> None:
        if gun.year not in self.girilen_yillar:
            raise TakvimEksikHatasi(gun.year)

    def tatil_mi(self, gun: date) -> bool:
        """Resmi tatil ya da tatil öncesi yarım gün mü? İkisi de sayılmaz."""
        self.yili_kontrol_et(gun)
        return gun in self.tam_tatiller or gun in self.yarim_gunler


def sayilir_mi(gun: date, takvim: Takvim, sayilan_gunler: frozenset[int]) -> bool:
    """Bu gün staj gününden sayılır mı?

    Pazar hiçbir zaman sayılmaz. Resmi tatil ve yarım gün sayılmaz.
    Geri kalanı, sayılan haftanın günleri içindeyse sayılır.
    """
    if gun.weekday() == PAZAR:
        return False
    if takvim.tatil_mi(gun):
        return False
    return gun.weekday() in sayilan_gunler


def bitis_hesapla(
    baslangic: date,
    takvim: Takvim,
    sayilan_gunler: frozenset[int] = HAFTA_ICI,
    gun_sayisi: int = 20,
) -> date:
    """Başlangıçtan itibaren gun_sayisi kadar staj günü sayar, son günü döndürür.

    sayilan_gunler:
      - yaz stajı: HAFTA_ICI, cumartesi çalışılıyorsa HAFTA_ICI_VE_CUMARTESI
      - dönem içi staj: EK-1A'da işaretli günler
    """
    if gun_sayisi < 1:
        raise ValueError("Gün sayısı en az 1 olmalı.")
    if not (sayilan_gunler - {PAZAR}):
        raise ValueError("Sayılacak en az bir gün seçilmeli.")

    sayilan = 0
    gun = baslangic
    while True:
        if sayilir_mi(gun, takvim, sayilan_gunler):
            sayilan += 1
            if sayilan == gun_sayisi:
                return gun
        gun += timedelta(days=1)


def en_erken_baslangic(butunleme_son_gun: date) -> date:
    """Bütünleme bittikten sonraki ilk pazartesi (sabit kural 2)."""
    gun = butunleme_son_gun + timedelta(days=1)
    while gun.weekday() != PAZARTESI:
        gun += timedelta(days=1)
    return gun


def _geri_say(gun: date, adet: int, takvim: Takvim) -> date:
    """gun'den önceki adet'inci hafta içi iş gününü bulur (gun'ün kendisi sayılmaz)."""
    sayilan = 0
    while sayilan < adet:
        gun -= timedelta(days=1)
        if sayilir_mi(gun, takvim, HAFTA_ICI):
            sayilan += 1
    return gun


def basvuru_donemi_oner(
    en_erken: date,
    takvim: Takvim,
    acilis_is_gunu: int = 30,
    kapanis_is_gunu: int = 15,
) -> tuple[date, date]:
    """En erken başlangıçtan geriye iş günü sayarak başvuru dönemini önerir.

    Sayılan günler: hafta içi; resmi tatiller ve yarım günler hariç (güncel_ayarlar 3. bölüm).
    """
    return (
        _geri_say(en_erken, acilis_is_gunu, takvim),
        _geri_say(en_erken, kapanis_is_gunu, takvim),
    )


def ay_ekle(gun: date, ay: int) -> date:
    """Tarihe ay ekler. Ayın o günü yoksa (ör. 31 Kasım) ayın son günü alınır."""
    toplam = gun.month - 1 + ay
    yil, ay_no = gun.year + toplam // 12, toplam % 12 + 1
    son_gun = calendar.monthrange(yil, ay_no)[1]
    return date(yil, ay_no, min(gun.day, son_gun))


def son_teslim(bitis: date, teslim_suresi_ay: int = 2) -> date:
    """Defter ve sicil fişinin son teslim günü: bitişten sonra teslim süresi kadar ay."""
    return ay_ekle(bitis, teslim_suresi_ay)


# --- Başlangıç kontrolleri ---------------------------------------------------


@dataclass(frozen=True)
class Sorun:
    kod: str
    mesaj: str
    basvuru_durur: bool = True


@dataclass
class KontrolSonucu:
    sorunlar: list[Sorun] = field(default_factory=list)

    @property
    def uygun(self) -> bool:
        return not self.sorunlar

    @property
    def basvuru_durur(self) -> bool:
        return any(s.basvuru_durur for s in self.sorunlar)

    def kodlar(self) -> set[str]:
        return {s.kod for s in self.sorunlar}


def _gun_kurallari(baslangic: date, takvim: Takvim, hoca_izni: bool) -> list[Sorun]:
    """Sabit kural 2 ve 3: pazartesi başlar; başka hafta içi gün yalnızca hoca onayıyla."""
    sorunlar: list[Sorun] = []
    gun = baslangic.weekday()
    if gun in (CUMARTESI, PAZAR):
        sorunlar.append(Sorun("hafta_sonu", "Staj hafta sonu başlayamaz; hoca izni de bunu değiştirmez."))
    elif gun == PAZARTESI:
        if takvim.tatil_mi(baslangic):
            sorunlar.append(Sorun(
                "tatil_pazartesi",
                "Bu pazartesi resmi tatil, o gün başlanamaz. Başka bir pazartesi seçin "
                "ya da hocadan izin isteyin.",
            ))
    elif not hoca_izni:
        sorunlar.append(Sorun(
            "izin_gerekli",
            "Staj pazartesi başlar. Başka bir gün için önce hocadan izin isteyin.",
        ))
    return sorunlar


def yaz_baslangic_kontrol(
    baslangic: date,
    butunleme_son_gun: date,
    takvim: Takvim,
    hoca_izni: bool = False,
) -> KontrolSonucu:
    """Yaz stajının başlangıç gününü sabit kurallara göre kontrol eder (kontrol 15 ve 19)."""
    sonuc = KontrolSonucu()
    if baslangic <= butunleme_son_gun:
        sonuc.sorunlar.append(Sorun(
            "butunleme_bitmedi",
            "Yaz stajı bahar bütünlemesi bitmeden başlayamaz; hoca izni de bunu değiştirmez.",
        ))
    sonuc.sorunlar.extend(_gun_kurallari(baslangic, takvim, hoca_izni))
    return sonuc


def donem_ici_baslangic_kontrol(
    baslangic: date,
    takvim: Takvim,
    hoca_izni: bool = False,
) -> KontrolSonucu:
    """Dönem içi staj bütünleme kuralının dışındadır; pazartesi ve izin kuralı geçerlidir."""
    return KontrolSonucu(_gun_kurallari(baslangic, takvim, hoca_izni))


def basvuru_zamani_kontrol(
    gonderim: date,
    acilis: date,
    kapanis: date,
    ozel_izin: bool = False,
) -> KontrolSonucu:
    """Başvuru dönemin içinde mi yapıldı? Açılış ve kapanış günleri dahildir (kontrol 18)."""
    if acilis <= gonderim <= kapanis or ozel_izin:
        return KontrolSonucu()
    return KontrolSonucu([Sorun(
        "donem_kapali",
        "Başvuru dönemi dışında gönderildi. Hoca özel izin açarsa başvurabilirsiniz.",
    )])
