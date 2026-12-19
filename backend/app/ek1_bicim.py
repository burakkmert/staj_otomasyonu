"""EK-1 denetim kurallarının ortak tanımları (docs/denetim_kurallari.html, "Ortak tanımlar").

Hepsi kesin kurallardır ("Kuralla karar"): model değeri okur, karar burada verilir.
Bu modül veritabanına ve okuma sonucuna bakmaz; yalnızca metinleri değerlendirir.
"""

import re
from datetime import date

from app.metin import tr_kucuk

# --- boş sayılan değer ------------------------------------------------------------

# Hiçbir şey yazılmamışsa ya da yalnızca bunlardan biri yazılmışsa alan boş sayılır.
BOS_SAYILANLAR = {"-", "—", "yok"}


def bos_sayilir(deger: str | None) -> bool:
    metin = tr_kucuk((deger or "").strip())
    return metin == "" or metin in BOS_SAYILANLAR


# --- E/H alanı ------------------------------------------------------------------------

_EVET = {"e", "evet"}
_HAYIR = {"h", "hayır", "hayir"}


def eh_coz(deger: str | None) -> bool | None:
    """E, H, Evet ve Hayır doğrudur (büyük küçük harf fark etmez). Başka her şey None."""
    metin = tr_kucuk((deger or "").strip())
    if metin in _EVET:
        return True
    if metin in _HAYIR:
        return False
    return None


# --- tarih biçimi ---------------------------------------------------------------------

AYLAR = {
    "ocak": 1, "şubat": 2, "mart": 3, "nisan": 4, "mayıs": 5, "haziran": 6,
    "temmuz": 7, "ağustos": 8, "eylül": 9, "ekim": 10, "kasım": 11, "aralık": 12,
}


def tarih_bicimi_coz(deger: str | None) -> date | None:
    """Gün, ay, yıl sırası; ayraç nokta, eğik çizgi ya da tire; ay yazıyla da olabilir.

    03.08.2026, 03/08/2026, 03-08-2026 ve 3 Ağustos 2026 doğrudur. Tarih takvimde yoksa None.
    """
    metin = (deger or "").strip()
    m = re.fullmatch(r"(\d{1,2})\s*([./-])\s*(\d{1,2})\s*\2\s*(\d{4})", metin)
    if m:
        gun, ay, yil = int(m.group(1)), int(m.group(3)), int(m.group(4))
    else:
        m = re.fullmatch(r"(\d{1,2})\s+([^\W\d_]+)\s+(\d{4})", metin)
        if not m or tr_kucuk(m.group(2)) not in AYLAR:
            return None
        gun, ay, yil = int(m.group(1)), AYLAR[tr_kucuk(m.group(2))], int(m.group(3))
    try:
        return date(yil, ay, gun)
    except ValueError:
        return None


# --- e-posta biçimi -------------------------------------------------------------------


def eposta_gecerli(deger: str | None) -> bool:
    """Tek @; @'den önce bir şey var; alan adında en az bir nokta; boşluk yok."""
    return re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", (deger or "").strip()) is not None


# Bir yazının içindeki e-posta adresi; sonuna rakam yapışmışsa ("ornek.test0555") adres sayılmaz.
_ADRES = re.compile(r"[\w.+%'\-]+@(?:[\w\-]+\.)+[^\W\d_]{2,}(?![\w\-])")
# Adresin yanında durabilecek, adresle karışmayan yazı: telefon numarası, ayraç ve alan adı
_ADRES_DISI = re.compile(r"(?:[\d\s/|,;:.()+\-]|e-?posta|e-?mail|adresi|telefon|tel|gsm|cep|no)*", re.IGNORECASE)


def eposta_ayikla(deger: str | None) -> str | None:
    """Okunan e-posta alanından yalnızca adresi alır ("a@b.test / 0555 000 00 00" -> "a@b.test").

    Yazı tek parçaysa olduğu gibi döner: bozuk bir adres formun kendi hatasıdır, ona kontroller
    (8, 49) bakar. Fazladan yazı var ama hangi adres olduğu kesin değilse None."""
    metin = (deger or "").strip()
    if not re.search(r"[\s/|,;]", metin):
        return metin
    adresler = set(_ADRES.findall(metin))
    if len(adresler) != 1:
        return None
    adres = adresler.pop()
    return adres if _ADRES_DISI.fullmatch(metin.replace(adres, " ")) else None


# --- telefon biçimi -------------------------------------------------------------------


def telefon_rakamlari(deger: str | None) -> str:
    """Boşluk, tire, parantez atılır; baştaki +90, 90 ya da 0 atılır."""
    metin = re.sub(r"[\s\-().]", "", deger or "")
    if metin.startswith("+90"):
        metin = metin[3:]
    elif metin.startswith("90") and len(metin) == 12:
        metin = metin[2:]
    elif metin.startswith("0"):
        metin = metin[1:]
    return metin


def telefon_gecerli(deger: str | None) -> bool:
    """10 hane (sabit hat 2, 3, 4; cep 5; ya da 850 ile başlar) ya da 444 ile başlayan 7 hane."""
    rakam = telefon_rakamlari(deger)
    if not rakam.isdigit():
        return False
    if len(rakam) == 10:
        return rakam[0] in "2345" or rakam.startswith("850")
    return len(rakam) == 7 and rakam.startswith("444")


def cep_telefonu_mu(deger: str | None) -> bool:
    rakam = telefon_rakamlari(deger)
    return rakam.isdigit() and len(rakam) == 10 and rakam.startswith("5")


def numaralar(deger: str | None) -> list[str]:
    """Alana birden fazla numara yazılmışsa ayırır ('/', ',', ';', 'veya' ile)."""
    parcalar = re.split(r"[/,;|\n]|\bveya\b", deger or "")
    return [p.strip() for p in parcalar if p.strip()]


def dahili_mi(deger: str | None) -> bool:
    """Dahili numara: 'dahili', 'dah.' gibi bir ön ek olabilir; 1-6 rakam."""
    metin = re.sub(r"^\s*(dahili|dah\.?)\s*:?\s*", "", tr_kucuk(deger or "")).strip()
    return re.fullmatch(r"\d{1,6}", metin.replace(" ", "")) is not None


# --- öğrenci numarası ve adlar --------------------------------------------------------

# Hane 5: birinci öğretim (1); 6-7: Mühendislik Fakültesi (37); 8-9: Bilgisayar Mühendisliği (09)
OGRENCI_NO_ORTASI = "13709"
BOLUMUN_ILK_YILI = 2015


def ogrenci_no_sorunu(deger: str | None, bu_yil: int) -> str | None:
    """Doğruysa None; yanlışsa nedeni."""
    metin = (deger or "").strip()
    if not re.fullmatch(r"\d{12}", metin):
        return "12 haneli olmalı ve yalnızca rakamdan oluşmalı"
    if metin[4:9] != OGRENCI_NO_ORTASI:
        return f"YYYY{OGRENCI_NO_ORTASI}NNN düzenine uymalı"
    if not BOLUMUN_ILK_YILI <= int(metin[:4]) <= bu_yil:
        return f"giriş yılı {BOLUMUN_ILK_YILI} ile {bu_yil} arasında olmalı"
    return None


def _harf_mi(sozcuk: str) -> bool:
    return sozcuk.isalpha()


def ad_soyad_gecerli(deger: str | None) -> bool:
    """Yalnızca harf ve boşluk; en az iki sözcük; her sözcük en az iki harf."""
    sozcukler = (deger or "").split()
    return len(sozcukler) >= 2 and all(_harf_mi(s) and len(s) >= 2 for s in sozcukler)


def yetkili_adi_gecerli(deger: str | None) -> bool:
    """Ad soyad kuralı; ayrıca unvanlar (Doç. Dr.) ve noktalı tek harf (H. Alper) kabul edilir.

    Noktayla biten sözcük unvan ya da baş harftir; tek harfli olan (baş harf) ad sayılır.
    En az iki ad sözcüğü, en az biri noktasız (soyad) olmalı.
    """
    ad_sozcukleri = 0
    noktasiz = 0
    for s in (deger or "").split():
        if s.endswith("."):
            govde = s[:-1]
            if not (govde and _harf_mi(govde)):
                return False
            if len(govde) == 1:
                ad_sozcukleri += 1
        else:
            if not (_harf_mi(s) and len(s) >= 2):
                return False
            ad_sozcukleri += 1
            noktasiz += 1
    return ad_sozcukleri >= 2 and noktasiz >= 1
