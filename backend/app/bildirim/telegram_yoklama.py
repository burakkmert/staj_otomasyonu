"""Bota gelen mesajları getUpdates ile yoklar (yerelde dışarıdan adres olmadığı için webhook yok).

Site açıkken ayrı bir iş parçacığında çalışır; yalnızca BILDIRIM_TELEGRAM=telegram iken başlar.
Her istek yeni mesaj gelene kadar en çok 25 saniye bekler. Aynı botu aynı anda tek yer yoklayabilir;
ikincisine Telegram 409 hatası verir.
"""

import logging
import threading

from app.bildirim.saglayici import GonderimHatasi, Mesaj, telegram_gercek_mi, telegram_gondericisi, telegram_hazir
from app.bildirim.telegram_bagla import guncelleme_isle
from app.veritabani import OturumYap
from app.yapilandirma import yapilandirma

log = logging.getLogger("uvicorn.error")

BEKLE_SN = 25
HATA_BEKLEME_SN = (5, 15, 60)

_is: threading.Thread | None = None
_dur = threading.Event()


def isle(gonderici, guncelleme: dict) -> None:
    """Bir olayı işler, veritabanına yazar, sonra bottan cevap verir."""
    with OturumYap() as db:
        cevap = guncelleme_isle(db, guncelleme)
        db.commit()
    if cevap:
        try:
            gonderici.gonder(Mesaj(str(cevap[0]), "", cevap[1]))
        except GonderimHatasi as e:      # bağlantı yine de kaydedildi
            log.warning("Telegram cevabı gönderilemedi: %s", e)


def bir_yoklama(gonderici, baslangic: int | None, bekle_sn: int = BEKLE_SN) -> int | None:
    """Yeni olayları alıp işler; bir sonraki yoklamanın başlangıcını döndürür."""
    for g in gonderici.guncellemeler(baslangic, bekle_sn):
        try:
            isle(gonderici, g)
        except Exception as e:           # tek bozuk olay yoklamayı durdurmasın
            log.error("Telegram olayı işlenemedi: %s", type(e).__name__)
        baslangic = g["update_id"] + 1
    return baslangic


def _dongu(dur: threading.Event) -> None:
    gonderici, baslangic, hata_sayisi = telegram_gondericisi(), None, 0
    while not dur.is_set():
        try:
            baslangic = bir_yoklama(gonderici, baslangic)
            hata_sayisi = 0
        except Exception as e:
            if hata_sayisi == 0:         # sürekli hatada günlük dolmasın
                log.warning("Telegram yoklanamadı, yeniden denenecek: %s",
                            e if isinstance(e, GonderimHatasi) else type(e).__name__)
            dur.wait(HATA_BEKLEME_SN[min(hata_sayisi, len(HATA_BEKLEME_SN) - 1)])
            hata_sayisi += 1


def baslat() -> None:
    global _is, _dur
    if _is is not None or not telegram_gercek_mi():
        return
    ayar = yapilandirma()
    if ayar.telegram_yontemi == "webhook" or ayar.istekte_calisir:
        return                           # mesajlar /api/telegram/webhook'a gelir (app.sunucusuz_api)
    if not telegram_hazir():
        log.warning("BILDIRIM_TELEGRAM=telegram ama TELEGRAM_BOT_TOKEN ya da TELEGRAM_BOT_ADI boş; "
                    "bildirimler e-postayla gidecek.")
        return
    _dur = threading.Event()
    _is = threading.Thread(target=_dongu, args=(_dur,), name="telegram-yoklama", daemon=True)
    _is.start()


def durdur() -> None:
    global _is
    if _is is not None:
        _dur.set()                       # bekleyen istek varsa iş parçacığı uygulamayla birlikte kapanır
        _is.join(timeout=1)
        _is = None
