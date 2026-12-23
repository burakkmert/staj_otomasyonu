"""TC kimlik no ve IBAN'ın veritabanında şifreli saklanması ve ekranda gizlenmesi.

Şifreleme Fernet ile yapılır (AES-128 + HMAC, `cryptography` paketi). Anahtar `.env` içindeki
STAJ_SIFRELEME_ANAHTARI değişkeninden okunur; koda ve git'e girmez. Anahtar üretmek için:
    python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"

Nerede şifreli durur:
- okumalar.veri: modelin okuduğu tc_kimlik_no ve iban değeri (doğrulamada belgede okunan değer),
- form_taslaklari.degerler ve indirilen_formlar.degerler: öğrencinin sistemde girdiği TC ve IBAN,
- okumalar.duzeltmeler: öğrencinin bu iki alana yazdığı düzeltme,
- onaylar.bilgiler: EK-3 onayındaki C (TC) ve U (IBAN) sütunu,
- islem_kaydi: bu iki alanın düzeltmesinde eski/yeni değer gizlenmiş yazılır, tam değer
  ayrinti.sifreli içinde şifreli durur.

Şifreleme veritabanına yazarken, çözme okurken kendiliğinden olur (aşağıdaki sütun türleri);
uygulamanın geri kalanı düz değerle çalışır. Anahtar yoksa ya da yanlışsa şifreli değer
yazılamaz ve okunamaz: düz yazmak yerine hata verilir.

Ekranlara (API cevaplarına) yalnızca gizlenmiş değer gider: TC'nin ilk 3 ve son 2 hanesi,
IBAN'ın son 4 hanesi.
"""

from __future__ import annotations

import copy
import re
from typing import Any

from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy import JSON
from sqlalchemy.types import TypeDecorator

from app.yapilandirma import yapilandirma

ONEK = "sifreli:v1:"
HASSAS_ALANLAR = ("tc_kimlik_no", "iban")
# EK-3 sütunları: C = T.C. kimlik no, U = IBAN
HASSAS_SUTUNLAR = {"C": "tc_kimlik_no", "U": "iban"}
GIZLI = "•"


class SifrelemeHatasi(RuntimeError):
    """Anahtar yok, geçersiz ya da şifreli değer bu anahtarla çözülemiyor."""


def _fernet(anahtar: str | None = None) -> Fernet:
    anahtar = anahtar if anahtar is not None else yapilandirma().staj_sifreleme_anahtari.get_secret_value()
    if not anahtar:
        raise SifrelemeHatasi(
            "TC ve IBAN için şifreleme anahtarı tanımlı değil. .env dosyasına STAJ_SIFRELEME_ANAHTARI ekleyin."
        )
    try:
        return Fernet(anahtar.encode())
    except (ValueError, TypeError):
        raise SifrelemeHatasi("STAJ_SIFRELEME_ANAHTARI geçerli bir anahtar değil (32 baytlık base64 olmalı).") from None


def anahtar_denetle() -> None:
    """Anahtar yoksa ya da geçersizse SifrelemeHatasi verir (belge okunmadan önce bakılır)."""
    _fernet()


def sifreli_mi(deger: Any) -> bool:
    return isinstance(deger, str) and deger.startswith(ONEK)


def sifrele(deger: Any, anahtar: str | None = None) -> Any:
    """Metni şifreler. None ve zaten şifreli değer olduğu gibi döner."""
    if deger is None or sifreli_mi(deger):
        return deger
    return ONEK + _fernet(anahtar).encrypt(str(deger).encode()).decode()


def coz(deger: Any, anahtar: str | None = None) -> Any:
    """Şifreli değeri çözer; şifreli değilse olduğu gibi döner."""
    if not sifreli_mi(deger):
        return deger
    try:
        return _fernet(anahtar).decrypt(deger[len(ONEK):].encode()).decode()
    except InvalidToken:
        raise SifrelemeHatasi("Şifreli TC/IBAN bu anahtarla çözülemedi; anahtar değişmiş olabilir.") from None


# --- JSON içindeki hassas değerler -------------------------------------------------


def _okuma_verisi(veri: Any, islem) -> Any:
    """Modelin cevabı: {"alanlar": {"tc_kimlik_no": {"deger": ...}, ...}, ...}"""
    if not isinstance(veri, dict) or not isinstance(veri.get("alanlar"), dict):
        return veri
    veri = copy.deepcopy(veri)
    for ad in HASSAS_ALANLAR:
        alan = veri["alanlar"].get(ad)
        if isinstance(alan, dict) and alan.get("deger") is not None:
            alan["deger"] = islem(alan["deger"])
        # Doğrulama okuması (formlar sistemde doldurulur): belgede okunan değer
        d = (veri.get("dogrulama") or {}).get(ad)
        if isinstance(d, dict) and d.get("belgede") is not None:
            d["belgede"] = islem(d["belgede"])
    return veri


def _duzeltmeler(veri: Any, islem) -> Any:
    """Öğrencinin düzeltmeleri: {"tc_kimlik_no": {"deger": ..., "zaman": ...}, ...}"""
    if not isinstance(veri, dict):
        return veri
    veri = copy.deepcopy(veri)
    for ad in HASSAS_ALANLAR:
        alan = veri.get(ad)
        if isinstance(alan, dict) and alan.get("deger") is not None:
            alan["deger"] = islem(alan["deger"])
    return veri


def _ek3_ozeti(veri: Any, islem) -> Any:
    """EK-3 onayı: [["B", "Ad Soyad"], ["C", "12345678901"], ...]"""
    if not isinstance(veri, list):
        return veri
    return [[s[0], islem(s[1])] if isinstance(s, list) and len(s) == 2 and s[0] in HASSAS_SUTUNLAR else s
            for s in veri]


def _form_degerleri(veri: Any, islem) -> Any:
    """Öğrencinin sistemde girdiği form bilgileri: {"tc_kimlik_no": "...", "iban": "...", ...}"""
    if not isinstance(veri, dict):
        return veri
    veri = dict(veri)
    for ad in HASSAS_ALANLAR:
        if veri.get(ad) not in (None, ""):
            veri[ad] = islem(veri[ad])
    return veri


DONUSTURUCULER = {"okuma_verisi": _okuma_verisi, "duzeltmeler": _duzeltmeler, "ek3_ozeti": _ek3_ozeti,
                  "form_degerleri": _form_degerleri}


class _SifreliJSON(TypeDecorator):
    """JSON sütunu; içindeki TC ve IBAN yazılırken şifrelenir, okunurken çözülür."""

    impl = JSON
    cache_ok = True
    donusturucu = staticmethod(lambda veri, islem: veri)

    def process_bind_param(self, value, dialect):
        return type(self).donusturucu(value, sifrele)

    def process_result_value(self, value, dialect):
        return type(self).donusturucu(value, coz)


class SifreliOkumaVerisi(_SifreliJSON):
    donusturucu = staticmethod(_okuma_verisi)


class SifreliDuzeltmeler(_SifreliJSON):
    donusturucu = staticmethod(_duzeltmeler)


class SifreliEk3Ozeti(_SifreliJSON):
    donusturucu = staticmethod(_ek3_ozeti)


class SifreliFormDegerleri(_SifreliJSON):
    donusturucu = staticmethod(_form_degerleri)


# --- ekranda gizleme ---------------------------------------------------------------


def tc_gizle(deger: str | None) -> str | None:
    """12345678901 -> 123••••••01"""
    if deger is None:
        return None
    rakam = re.sub(r"\s", "", str(deger))
    if len(rakam) <= 5:
        return GIZLI * len(rakam)
    return rakam[:3] + GIZLI * (len(rakam) - 5) + rakam[-2:]


def iban_gizle(deger: str | None) -> str | None:
    """TR33 0006 1005 1978 6457 8413 26 -> •••• 1326"""
    if deger is None:
        return None
    sade = re.sub(r"\s", "", str(deger))
    if len(sade) <= 4:
        return GIZLI * len(sade)
    return GIZLI * 4 + " " + sade[-4:]


def gizle(alan: str, deger: Any) -> Any:
    """Alan TC ya da IBAN ise gizlenmiş değeri, değilse değeri olduğu gibi döndürür."""
    if deger is None or alan not in HASSAS_ALANLAR:
        return deger
    return tc_gizle(deger) if alan == "tc_kimlik_no" else iban_gizle(deger)


def hassas_mi(alan: str) -> bool:
    return alan in HASSAS_ALANLAR
