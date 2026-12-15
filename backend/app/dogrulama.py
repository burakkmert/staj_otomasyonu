"""Numara biçim kontrolleri: TC kimlik no, IBAN, vergi no, SGK işyeri no.

Belge okumada, okunan değerin güvenilir olup olmadığına karar verirken kullanılır;
5 ve 32 numaralı kontroller de bunları kullanacak. Boşluklar biçim farkı sayılıp atılır.
"""

import re


def _bosluksuz(deger: str) -> str:
    return re.sub(r"\s+", "", deger or "")


def tc_gecerli(deger: str) -> bool:
    """11 hane, ilk hane 0 değil; 10. ve 11. haneler resmi algoritmayla tutmalı."""
    s = _bosluksuz(deger)
    if len(s) != 11 or not s.isdigit() or s[0] == "0":
        return False
    d = [int(c) for c in s]
    onuncu = (sum(d[0:9:2]) * 7 - sum(d[1:8:2])) % 10
    return d[9] == onuncu and d[10] == sum(d[:10]) % 10


def iban_gecerli(deger: str) -> bool:
    """Türkiye IBAN'ı: TR + 24 hane (toplam 26 karakter), mod 97 kontrolü 1 vermeli."""
    s = _bosluksuz(deger).upper()
    if len(s) != 26 or not s.startswith("TR") or not s[2:].isdigit():
        return False
    duzenli = s[4:] + s[:4]
    sayi = "".join(str(int(c, 36)) for c in duzenli)
    return int(sayi) % 97 == 1


def vergi_no_gecerli(deger: str) -> bool:
    """10 haneli vergi kimlik numarası; son hane resmi algoritmayla tutmalı."""
    s = _bosluksuz(deger)
    if len(s) != 10 or not s.isdigit():
        return False
    d = [int(c) for c in s]
    toplam = 0
    for i in range(9):
        gecici = (d[i] + (9 - i)) % 10
        deger_i = (gecici * 2 ** (9 - i)) % 9
        if gecici != 0 and deger_i == 0:
            deger_i = 9
        toplam += deger_i
    return (10 - toplam % 10) % 10 == d[9]


def sgk_no_gecerli(deger: str) -> bool:
    """SGK işyeri sicil numarası 26 hanedir."""
    s = _bosluksuz(deger)
    return len(s) == 26 and s.isdigit()


# Okunan değeri biçimine göre kontrol edilen alanlar
BICIM_KONTROLLERI = {
    "tc_kimlik_no": tc_gecerli,
    "iban": iban_gecerli,
    "vergi_no": vergi_no_gecerli,
    "sgk_no": sgk_no_gecerli,
}
