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


def basvuru_acik_mi(bugun: date, acilis: date | None, kapanis: date | None, ek_gun: int = 0) -> bool:
    """Başvuru dönemi bugün açık mı? Açılış ve kapanış günleri dahildir.

    ek_gun: ilan edilen son günden sonra sistemin açık kaldığı gün sayısı. 2027 yaz dönemi
    1 Haziran - 15 Temmuz ilan edilir, sistem 16 Temmuz'u 17 Temmuz'a bağlayan gece kapanır (ek_gun=1).
    """
    if acilis is None or kapanis is None:
        return False
    return acilis <= bugun <= kapanis + timedelta(days=ek_gun)


def gec_basvuru_mu(yukleme: date, baslangic: date, en_az_gun: int) -> bool:
    """Başvuru (EK-1'in yüklendiği gün) staj başlangıcından en az en_az_gun gün önce değilse geçtir.

    Geç başvuru engellenmez; öğrenciye uyarı çıkar, başvuru komisyona işaretli düşer."""
    return (baslangic - yukleme).days < en_az_gun


def sgk_son_gun(baslangic: date) -> date:
    """Staj bürosunun SGK listesini en geç istediği gün: stajın başladığı haftanın pazartesisinden
    önceki çarşamba (pazartesi başlayan staj için 5 gün önce)."""
    pazartesi = baslangic - timedelta(days=baslangic.weekday())
    return pazartesi - timedelta(days=5)


def ay_ekle(gun: date, ay: int) -> date:
    """Tarihe ay ekler. Ayın o günü yoksa (ör. 31 Kasım) ayın son günü alınır."""
    toplam = gun.month - 1 + ay
    yil, ay_no = gun.year + toplam // 12, toplam % 12 + 1
    son_gun = calendar.monthrange(yil, ay_no)[1]
    return date(yil, ay_no, min(gun.day, son_gun))


def son_teslim(baz: date, teslim_suresi_gun: int = 30) -> date:
    """Defter ve sicil fişinin son teslim günü: yaz stajında güz yarıyılının başladığı günden,
    dönem içi stajda stajın bittiği günden teslim süresi kadar gün sonra."""
    return baz + timedelta(days=teslim_suresi_gun)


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


def _baslanabilir_mi(gun: date, takvim: Takvim, sayilan_gunler: frozenset[int], yalniz_pazartesi: bool) -> bool:
    if gun.weekday() in (CUMARTESI, PAZAR):
        return False
    if yalniz_pazartesi and gun.weekday() != PAZARTESI:
        return False
    return sayilir_mi(gun, takvim, sayilan_gunler)


def _pazartesi_mi_aranir(secilen: date) -> bool:
    """Öğrenci pazartesi (ya da hafta sonu) seçtiyse öneri de pazartesi olur; hafta içi başka bir gün
    seçtiyse ilk iş günü önerilir (o gün de pazartesi dışıdır, sebep ister)."""
    return secilen.weekday() in (PAZARTESI, CUMARTESI, PAZAR)


def uygun_ilk_gun(
    baslangic: date,
    takvim: Takvim,
    sayilan_gunler: frozenset[int],
    en_erken: date | None = None,
    yalniz_pazartesi: bool | None = None,
) -> date | None:
    """Seçilen günden sonraki, başlanabilecek ilk gün.

    yalniz_pazartesi verilmezse seçilen güne bakılır (_pazartesi_mi_aranir).
    Bir yıl içinde bulunamazsa ya da takvimi girilmemiş yıla taşarsa None döner.
    """
    if yalniz_pazartesi is None:
        yalniz_pazartesi = _pazartesi_mi_aranir(baslangic)
    gun = baslangic + timedelta(days=1)
    if en_erken is not None and gun < en_erken:
        gun = en_erken
    for _ in range(366):
        try:
            if _baslanabilir_mi(gun, takvim, sayilan_gunler, yalniz_pazartesi):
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
    en_erken: date | None = None,
) -> list[Sorun]:
    """Başlangıç gününün kuralları (sabit kural 2 ve 3).

    - Başlangıç, o stajda iş günü sayılan bir gün olmalıdır. Hafta sonu, resmi tatil, yarım gün
      ve o stajda sayılmayan günler kabul edilmez; başvuru durur.
    - Pazartesi dışında bir gün olabilir: öğrenci uyarılır ve sebep yazar, kararı komisyon verir.
      Bu sorun başvuruyu durdurmaz.
    """
    def sorun(kod: str, mesaj: str) -> Sorun:
        oneri = uygun_ilk_gun(baslangic, takvim, sayilan_gunler, en_erken)
        return Sorun(kod, mesaj + _oneri(oneri), uygun_ilk_gun=oneri)

    if baslangic.weekday() in (CUMARTESI, PAZAR):
        return [sorun("hafta_sonu", "Staj hafta sonu başlayamaz.")]
    if not sayilir_mi(baslangic, takvim, sayilan_gunler):
        return [sorun(
            "is_gunu_degil",
            "Başlangıç günü bu stajda iş günü sayılmıyor (resmi tatil, yarım gün ya da çalışılmayan gün).",
        )]
    if baslangic.weekday() != PAZARTESI:
        return [Sorun(
            "pazartesi_degil",
            "Staj pazartesi başlamıyor. Sebebini yazman gerekiyor; kararı komisyon verir.",
            basvuru_durur=False,
        )]
    return []


def yaz_baslangic_kontrol(
    baslangic: date,
    butunleme_son_gun: date,
    takvim: Takvim,
    sayilan_gunler: frozenset[int] = HAFTA_ICI,
) -> KontrolSonucu:
    """Yaz stajının başlangıç gününü kontrol eder (kontrol 15 ve 19).

    sayilan_gunler: cumartesi çalışılıyorsa HAFTA_ICI_VE_CUMARTESI.
    """
    en_erken = butunleme_son_gun + timedelta(days=1)
    sonuc = KontrolSonucu()
    if baslangic <= butunleme_son_gun:
        oneri = uygun_ilk_gun(baslangic, takvim, sayilan_gunler, en_erken)
        sonuc.sorunlar.append(Sorun(
            "butunleme_bitmedi",
            "Yaz stajı bahar bütünlemesi bitmeden başlayamaz."
            + _oneri(oneri),
            uygun_ilk_gun=oneri,
        ))
    sonuc.sorunlar.extend(_gun_kurallari(baslangic, takvim, sayilan_gunler, en_erken))
    return sonuc


def donem_ici_baslangic_kontrol(
    baslangic: date,
    takvim: Takvim,
    sayilan_gunler: frozenset[int],
) -> KontrolSonucu:
    """Dönem içi staj bütünleme kuralının dışındadır; diğer başlangıç kuralları geçerlidir.

    sayilan_gunler: EK-1A'da işaretli günler.
    """
    return KontrolSonucu(_gun_kurallari(baslangic, takvim, sayilan_gunler))


def basvuru_zamani_kontrol(
    gonderim: date,
    acilis: date,
    kapanis: date,
    ek_gun: int = 0,
) -> KontrolSonucu:
    """Başvuru dönemin içinde mi yapıldı? Açılış ve kapanış günleri dahildir (kontrol 18).
    Dönem dışında başvuru gönderilemez; özel izin yoktur."""
    if basvuru_acik_mi(gonderim, acilis, kapanis, ek_gun):
        return KontrolSonucu()
    return KontrolSonucu([Sorun("donem_kapali", "Başvuru dönemi dışında gönderilemez.")])
