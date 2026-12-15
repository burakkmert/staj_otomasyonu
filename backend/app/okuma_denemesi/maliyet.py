"""Ücretli katman fiyatları (1 milyon token başına dolar), maliyet tahmini için.

Bedava katmanda gerçek maliyet 0'dır; rapor "ücretli katmanda olsaydı" tutarını da gösterir.
Kaynak: aistudio.google.com/docs/pricing, 16 Aralık 2026'da okundu. Düşünme token'ları
çıkış fiyatından ücretlenir.
"""

from datetime import date

# model: [(geçerlilik başlangıcı, giriş fiyatı, çıkış fiyatı), ...] eskiden yeniye
FIYATLAR: dict[str, list[tuple[date, float, float]]] = {
    "gemini-3.5-flash-lite": [(date(2000, 1, 1), 0.30, 2.50)],
    "gemini-3.8-flash": [
        (date(2000, 1, 1), 0.75, 3.75),
        (date(2027, 1, 1), 1.50, 7.50),
    ],
}


def fiyat(model: str, gun: date) -> tuple[float, float] | None:
    gecerli = None
    for baslangic, giris, cikis in FIYATLAR.get(model, []):
        if baslangic <= gun:
            gecerli = (giris, cikis)
    return gecerli


def tahmini_maliyet(model: str, gun: date, giris: int, cikis: int, dusunme: int) -> float | None:
    f = fiyat(model, gun)
    if f is None:
        return None
    return (giris * f[0] + (cikis + dusunme) * f[1]) / 1_000_000
