"""Metin karşılaştırma yardımcıları: Türkçe küçük harf, bölüm adı, firma adı ile kaşe metni."""

import re


def tr_kucuk(metin: str) -> str:
    """Türkçe küçük harf: İ -> i, I -> ı (Python'un lower() fonksiyonu bunu yanlış yapar)."""
    return metin.replace("İ", "i").replace("I", "ı").lower()


def tr_buyuk(metin: str) -> str:
    """Türkçe büyük harf: i -> İ, ı -> I."""
    return metin.replace("i", "İ").replace("ı", "I").upper()


def sade(metin: str | None) -> str:
    """Küçük harf, noktalama yerine boşluk, tek boşluk."""
    metin = tr_kucuk(metin or "")
    metin = re.sub(r"[^\wçğıöşü]+", " ", metin)
    return re.sub(r"\s+", " ", metin).strip()


def ayni_metin(a: str | None, b: str | None) -> bool:
    """Büyük/küçük harf, boşluk ve noktalama farkı gözetmeden aynı mı?"""
    return sade(a) == sade(b)


# "Bilgisayar" ile "Bilgisayar Mühendisliği" aynı bölümdür.
_BOLUM_EKLERI = {"mühendisliği", "muhendisligi", "müh", "muh", "mühendislik", "bölümü", "bolumu"}


def bolum_sade(metin: str | None) -> str:
    return " ".join(k for k in sade(metin).split() if k not in _BOLUM_EKLERI)


def bolum_ayni(a: str | None, b: str | None) -> bool:
    return bool(bolum_sade(a)) and bolum_sade(a) == bolum_sade(b)


# Firma adında ayırt edici olmayan kelimeler
_SIRKET_EKLERI = {
    "a", "ş", "as", "aş", "ltd", "şti", "sti", "limited", "şirketi", "sirketi", "anonim",
    "ve", "tic", "san", "ticaret", "sanayi",
}


def firma_kelimeleri(firma: str | None) -> list[str]:
    return [k for k in sade(firma).split() if k not in _SIRKET_EKLERI and len(k) > 1]


def kase_firmayla_uyusuyor(kase_metni: str | None, firma: str | None) -> bool:
    """Kaşe metninde firma adının ayırt edici kelimelerinin en az yarısı geçiyor mu?

    Kaşe metni boşsa ya da firma adı bilinmiyorsa uyuşmuyor sayılır.
    """
    # Kaşelerde büyük harf yazılır; İ/I karışıklığı eşleşmeyi bozmasın diye ı ile i bir sayılır.
    kelimeler = [k.replace("ı", "i") for k in firma_kelimeleri(firma)]
    metin = sade(kase_metni).replace("ı", "i")
    if not kelimeler or not metin:
        return False
    gecen = sum(k in metin for k in kelimeler)
    return gecen * 2 >= len(kelimeler)
