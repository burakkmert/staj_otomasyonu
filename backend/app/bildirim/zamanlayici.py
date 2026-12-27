"""Bildirimlerin zamanlayıcısı (APScheduler). Uygulama açıkken çalışır; testlerde kapalı.

Her turda kurallar çalışır (eksikle çıkanlar, hatırlatmalar, takvim), ardından bekleyen mesajlar
gönderilir. "Bugün" app.saat'ten okunur: geliştirmede SAHTE_BUGUN ve PUT /api/gelistirme/bugun geçerlidir.
"""

import logging

from app import saat
from app.bildirim.gonderim import bekleyenleri_gonder
from app.bildirim.kurallar import tur_calistir
from app.veritabani import OturumYap
from app.yapilandirma import yapilandirma

log = logging.getLogger("uvicorn.error")

_zamanlayici = None


def bir_tur() -> dict:
    with OturumYap() as db:
        sonuc = tur_calistir(db)
        sonuc["gonderilen"] = bekleyenleri_gonder(db)
    if any(sonuc.values()):
        log.info("Bildirim turu: %s", sonuc)
    return sonuc


def gonderimi_calistir() -> None:
    with OturumYap() as db:
        bekleyenleri_gonder(db)


def baslat() -> None:
    global _zamanlayici
    ayar = yapilandirma()
    if not ayar.bildirim_zamanlayici or ayar.istekte_calisir or _zamanlayici is not None:
        return
    from apscheduler.schedulers.background import BackgroundScheduler

    _zamanlayici = BackgroundScheduler(timezone="UTC")
    _zamanlayici.add_job(bir_tur, "interval", minutes=ayar.bildirim_aralik_dk, id="bildirim_turu",
                         max_instances=1, coalesce=True, next_run_time=saat.simdi())
    _zamanlayici.start()


def durdur() -> None:
    global _zamanlayici
    if _zamanlayici is not None:
        _zamanlayici.shutdown(wait=False)
        _zamanlayici = None


def hemen_gonder() -> None:
    """Yeni mesaj yazılınca turu beklemeden gönderir (zamanlayıcı açıksa). ARKA_PLAN=istek ise (sunucusuz)
    gönderim bu çağrının içinde yapılır; kurallar günde bir kez /api/zamanlanmis/gunluk ile çalışır."""
    if yapilandirma().istekte_calisir:
        try:
            gonderimi_calistir()
        except Exception:               # gönderilemeyen mesaj kayıtta kalır, günlük işte yeniden denenir
            log.exception("Bekleyen mesajlar gönderilemedi")
        return
    if _zamanlayici is not None:
        _zamanlayici.add_job(gonderimi_calistir, id="bildirim_hemen", replace_existing=True,
                             max_instances=1, next_run_time=saat.simdi())
