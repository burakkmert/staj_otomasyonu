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
    uygun_ilk_gun: date | None = None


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


AY_ADLARI = ["Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos",
             "Eylül", "Ekim", "Kasım", "Aralık"]
GUN_ADLARI = ["Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar"]


def okunur_tarih(gun: date) -> str:
    """Örnek: 16 Mart 2027 Salı"""
    return f"{gun.day} {AY_ADLARI[gun.month - 1]} {gun.year} {GUN_ADLARI[gun.weekday()]}"


def _baslanabilir_mi(gun: date, takvim: Takvim, sayilan_gunler: frozenset[int], hoca_izni: bool) -> bool:
    if gun.weekday() in (CUMARTESI, PAZAR):
        return False
    if not sayilir_mi(gun, takvim, sayilan_gunler):
        return False
    return gun.weekday() == PAZARTESI or hoca_izni


def uygun_ilk_gun(
    baslangic: date,
    takvim: Takvim,
    sayilan_gunler: frozenset[int],
    hoca_izni: bool,
    en_erken: date | None = None,
) -> date | None:
    """Seçilen günden sonraki, başlanabilecek ilk gün.

    Bir yıl içinde bulunamazsa ya da takvimi girilmemiş yıla taşarsa None döner.
    """
    gun = baslangic + timedelta(days=1)
    if en_erken is not None and gun < en_erken:
        gun = en_erken
    for _ in range(366):
        try:
            if _baslanabilir_mi(gun, takvim, sayilan_gunler, hoca_izni):
                return gun
        except TakvimEksikHatasi:
            return None
        gun += timedelta(days=1)
    return None


def _oneri(gun: date | None) -> str:
    return f" Uygun ilk gün: {okunur_tarih(gun)}." if gun else ""


def _gun_kurallari(
    baslangic: date,
    takvim: Takvim,
    sayilan_gunler: frozenset[int],
    hoca_izni: bool,
    en_erken: date | None = None,
) -> list[Sorun]:
    """Başlangıç gününün kuralları.

    - Staj pazartesi başlar; başka bir hafta içi gün yalnızca hoca izniyle (sabit kural 2 ve 3).
    - Başlangıç, o stajda iş günü sayılan bir gün olmalıdır. Hafta sonu, resmi tatil, yarım gün
      ve o stajda sayılmayan günler hoca izniyle de kabul edilmez.
    """
    def sorun(kod: str, mesaj: str, izinle: bool) -> Sorun:
        oneri = uygun_ilk_gun(baslangic, takvim, sayilan_gunler, izinle, en_erken)
        return Sorun(kod, mesaj + _oneri(oneri), uygun_ilk_gun=oneri)

    if baslangic.weekday() in (CUMARTESI, PAZAR):
        return [sorun("hafta_sonu", "Staj hafta sonu başlayamaz; hoca izni de bunu değiştirmez.", hoca_izni)]
    if not sayilir_mi(baslangic, takvim, sayilan_gunler):
        return [sorun(
            "is_gunu_degil",
            "Başlangıç günü bu stajda iş günü sayılmıyor (resmi tatil, yarım gün ya da "
            "çalışılmayan gün); hoca izni de bunu değiştirmez.",
            hoca_izni,
        )]
    if baslangic.weekday() != PAZARTESI and not hoca_izni:
        return [sorun(
            "izin_gerekli",
            "Staj pazartesi başlar. Başka bir gün için önce hocadan izin isteyin.",
            False,
        )]
    return []


def yaz_baslangic_kontrol(
    baslangic: date,
    butunleme_son_gun: date,
    takvim: Takvim,
    hoca_izni: bool = False,
    sayilan_gunler: frozenset[int] = HAFTA_ICI,
) -> KontrolSonucu:
    """Yaz stajının başlangıç gününü kontrol eder (kontrol 15 ve 19).

    sayilan_gunler: cumartesi çalışılıyorsa HAFTA_ICI_VE_CUMARTESI.
    """
    en_erken = butunleme_son_gun + timedelta(days=1)
    sonuc = KontrolSonucu()
    if baslangic <= butunleme_son_gun:
        oneri = uygun_ilk_gun(baslangic, takvim, sayilan_gunler, hoca_izni, en_erken)
        sonuc.sorunlar.append(Sorun(
            "butunleme_bitmedi",
            "Yaz stajı bahar bütünlemesi bitmeden başlayamaz; hoca izni de bunu değiştirmez."
            + _oneri(oneri),
            uygun_ilk_gun=oneri,
        ))
    sonuc.sorunlar.extend(_gun_kurallari(baslangic, takvim, sayilan_gunler, hoca_izni, en_erken))
    return sonuc


def donem_ici_baslangic_kontrol(
    baslangic: date,
    takvim: Takvim,
    sayilan_gunler: frozenset[int],
    hoca_izni: bool = False,
) -> KontrolSonucu:
    """Dönem içi staj bütünleme kuralının dışındadır; diğer başlangıç kuralları geçerlidir.

    sayilan_gunler: EK-1A'da işaretli günler.
    """
    return KontrolSonucu(_gun_kurallari(baslangic, takvim, sayilan_gunler, hoca_izni))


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
