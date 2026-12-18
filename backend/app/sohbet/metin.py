"""Türkçe metni aramaya ve karşılaştırmaya hazırlayan küçük yardımcılar.

Türkçede sözcüğün sonuna ek gelir ("staj", "stajı", "stajıma"). Bu yüzden arama sözcüğün
başına bakar: sorudaki her sözcüğün ilk BAS_UZUNLUGU harfi bir "terim" olur ve parçada o
harflerle başlayan bir sözcük varsa terim bulunmuş sayılır. Sayılar ise tam eşleşmelidir
(2 ile 20 aynı şey değildir).

PostgreSQL'in Türkçe kök bulucusu kısa sözcükleri bozduğu için ("günü" -> "g")
kullanılmadı; arama 'simple' yapılandırmasıyla bu terimlerin ön ekleriyle yapılır.
"""

import re
import unicodedata

# Sorudaki bir sözcüğün kaç harfi terim olur. "başvurusu" -> "başvu", "staj" -> "staj"
BAS_UZUNLUGU = 5

_SOZCUK = re.compile(r"[0-9a-zçğıöşüâîû]+")

# Soru sözcükleri ve bağlaçlar: aramada anlam taşımaz.
DURAK_SOZCUKLERI = frozenset("""
acaba ama bana beni benim ben bir biri bu buna bunu şu şuna şunu o ona onu da de
den dan ile için gibi ve veya ya yada hem mi mı mu mü miyim mıyım muyum müyüm misin
mısın musun müsün midir mıdır mudur müdür ne neden nedir nasıl niçin nerede nereye
neler hangi hangisi kaç kim kime kimin kimden zaman zamana ise eğer olur olursa olacak
oluyor var yok mu çok daha en sen siz biz lütfen merhaba selam acil
""".split())


def kucuk_harf(metin: str) -> str:
    """Türkçeye uygun küçük harf: I -> ı, İ -> i."""
    metin = metin.replace("I", "ı").replace("İ", "i").lower()
    # "i̇" gibi birleşik noktaları temizle
    return unicodedata.normalize("NFC", metin.replace("\u0307", ""))


def sozcukler(metin: str) -> list[str]:
    """Metnin küçük harfli sözcükleri. Kesme işareti, tire ve noktalama sözcükleri ayırır."""
    return _SOZCUK.findall(kucuk_harf(metin))


def arama_metni(metin: str) -> str:
    """Veritabanındaki arama sütunu için: yalnızca sözcükler, boşlukla ayrılmış."""
    return " ".join(sozcukler(metin))


def _sayi_mi(s: str) -> bool:
    return s.isdigit()


def terimler(soru: str) -> list[str]:
    """Sorudaki anlamlı sözcüklerin başları, tekrarsız ve sırasıyla."""
    sonuc: list[str] = []
    for s in sozcukler(soru):
        if s in DURAK_SOZCUKLERI or (len(s) < 2 and not _sayi_mi(s)):
            continue
        terim = s if _sayi_mi(s) else s[:BAS_UZUNLUGU]
        if terim not in sonuc:
            sonuc.append(terim)
    return sonuc


def terim_uyar(terim: str, sozcuk: str) -> bool:
    """Sayı tam eşleşir; sözcük, terimle başlıyorsa uyar (ekler serbest)."""
    return sozcuk == terim if _sayi_mi(terim) else sozcuk.startswith(terim)


def kapsama(terim_listesi: list[str], metin: str) -> float:
    """Terimlerin yüzde kaçı metinde geçiyor (0 ile 1 arası)."""
    if not terim_listesi:
        return 0.0
    metin_sozcukleri = set(sozcukler(metin))
    bulunan = sum(1 for t in terim_listesi if any(terim_uyar(t, s) for s in metin_sozcukleri))
    return bulunan / len(terim_listesi)


def deger_geciyor(metin: str, beklenen: str) -> bool:
    """Beklenen değer metinde geçiyor mu? Küçük harfle ve eklere dayanıklı karşılaştırılır.

    Beklenen değerin sözcükleri metinde aynı sırayla, art arda geçmelidir. Her sözcüğün
    sonuna ek gelebilir ("20 iş günü" -> "20 iş günüdür" geçer, "hoca onay" -> "hoca onayıyla"
    geçer). Sayılar tam eşleşir ("2 ay", "20 ay" içinde geçmez).
    """
    aranan = sozcukler(beklenen)
    if not aranan:
        return False
    sira = sozcukler(metin)
    for i in range(len(sira) - len(aranan) + 1):
        if all(terim_uyar(a, sira[i + j]) for j, a in enumerate(aranan)):
            return True
    return False
