"""2026-2027 akademik takvimi ve 2027 tatilleri (güncel_ayarlar 14. bölüm).

Başlangıç verisi bu listeden veritabanına yazılır, testler de aynı listeyi kullanır.
Sonraki yıllar yönetim panelinden girilecek.
"""

from datetime import date, timedelta


def _aralik(bas: date, son: date) -> list[date]:
    return [bas + timedelta(days=i) for i in range((son - bas).days + 1)]


AKADEMIK_YIL = "2026-2027"

# (olay adı, başlangıç, bitiş)
AKADEMIK_TAKVIM_2026_2027 = [
    ("guz_finalleri", date(2027, 1, 4), date(2027, 1, 15)),
    ("guz_butunlemesi", date(2027, 1, 25), date(2027, 1, 29)),
    ("bahar_yariyili", date(2027, 2, 8), date(2027, 6, 9)),
    ("bahar_finalleri", date(2027, 6, 10), date(2027, 6, 18)),
    ("bahar_butunlemesi", date(2027, 6, 28), date(2027, 7, 2)),
    ("yaz_ogretimi", date(2027, 7, 19), date(2027, 8, 20)),
]

# 2027-2028 güz yarıyılı: ÖRNEK tarih (resmî takvim henüz yok). Yaz stajında defter, sicil fişi ve vlogun
# son teslim günü bu günden sayılır. Komisyon başkanı yönetim panelinin "Takvim ve formlar" bölümünden değiştirir.
SONRAKI_AKADEMIK_YIL = "2027-2028"
GUZ_YARIYILI_2027_2028 = ("guz_yariyili", date(2027, 9, 27), date(2028, 1, 14))

# (tarih, ad)
TAM_TATILLER_2027 = [
    (date(2027, 1, 1), "Yılbaşı"),
    *[(g, "Ramazan Bayramı") for g in _aralik(date(2027, 3, 9), date(2027, 3, 11))],
    (date(2027, 4, 23), "Ulusal Egemenlik ve Çocuk Bayramı"),
    (date(2027, 5, 1), "Emek ve Dayanışma Günü"),
    *[(g, "Kurban Bayramı") for g in _aralik(date(2027, 5, 16), date(2027, 5, 18))],
    (date(2027, 5, 19), "Gençlik ve Spor Bayramı"),
    (date(2027, 7, 15), "Demokrasi ve Milli Birlik Günü"),
    (date(2027, 8, 30), "Zafer Bayramı"),
    (date(2027, 10, 29), "Cumhuriyet Bayramı"),
]

YARIM_GUNLER_2027 = [
    (date(2027, 3, 8), "Ramazan Bayramı arifesi"),
    (date(2027, 5, 15), "Kurban Bayramı arifesi"),
    (date(2027, 10, 28), "Cumhuriyet Bayramı arifesi"),
]
