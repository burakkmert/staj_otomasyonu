"""Göndericiyi .env'e göre seçer: BILDIRIM_EPOSTA (gunluk, smtp, sahte), BILDIRIM_TELEGRAM (telegram,
sahte). Bu cihazda bildirim (web push) app/bildirim/push.py'dedir."""

import logging

from app.bildirim.saglayici.gunluk import GunlukGonderici
from app.bildirim.saglayici.sahte import SahteGonderici
from app.bildirim.saglayici.smtp import SmtpGonderici
from app.bildirim.saglayici.telegram import TelegramGonderici
from app.bildirim.saglayici.telegram_sahte import SAHTE_ADRES, SahteTelegram
from app.bildirim.saglayici.temel import AliciUlasilamaz, Gonderici, GonderimHatasi, Mesaj
from app.yapilandirma import Yapilandirma, yapilandirma

log = logging.getLogger(__name__)

__all__ = ["AliciUlasilamaz", "Gonderici", "GonderimHatasi", "Mesaj", "eposta_gondericisi", "telegram_adresi",
           "telegram_gercek_mi", "telegram_gondericisi", "telegram_hazir", "eposta_yontemi"]


def eposta_gondericisi(ayar: Yapilandirma | None = None) -> Gonderici:
    ayar = ayar or yapilandirma()
    secim = ayar.bildirim_eposta.strip().lower()
    if secim == "sahte":
        return SahteGonderici("eposta")
    if secim == "gunluk" or (secim == "smtp" and not ayar.smtp_sunucu.strip()):
        # Üretimde mesaj metni (giriş kodu dahil) terminale yazılmaz; gönderim hata sayılır.
        return GunlukGonderici(metni_yaz=ayar.gelistirme)
    if secim == "smtp":
        if ayar.gonderen_uyarisi:
            log.warning(ayar.gonderen_uyarisi)
        return SmtpGonderici(ayar.smtp_sunucu.strip(), ayar.smtp_port, ayar.gonderen, ayar.smtp_kullanici,
                             ayar.smtp_sifre.get_secret_value(), ayar.smtp_tls, ssl=ayar.smtp_ssl,
                             yanit_adresi=ayar.yanit_adresi, html_ekle=ayar.eposta_html)
    raise ValueError(f"Bilinmeyen e-posta sağlayıcısı: {ayar.bildirim_eposta} (gunluk, smtp ya da sahte olmalı)")


def eposta_yontemi(ayar: Yapilandirma | None = None) -> str:
    """Panelde gösterilen kısa açıklama (parola yazılmaz)."""
    ayar = ayar or yapilandirma()
    g = eposta_gondericisi(ayar)
    if isinstance(g, GunlukGonderici):
        if not g.metni_yaz:
            return "E-posta ayarlı değil: gönderilmiyor (BILDIRIM_EPOSTA=smtp ve SMTP_* gerekli)"
        return "Geliştirme: e-posta gönderilmez, terminale yazılır"
    if isinstance(g, SmtpGonderici):
        return f"SMTP {g.sunucu}:{g.port}" + (" (SSL)" if g.ssl else " (STARTTLS)" if g.tls else "")
    return "Sahte (test)"


def telegram_gercek_mi(ayar: Yapilandirma | None = None) -> bool:
    secim = (ayar or yapilandirma()).bildirim_telegram.strip().lower()
    if secim not in ("telegram", "sahte"):
        raise ValueError(f"Bilinmeyen Telegram sağlayıcısı: {secim} (telegram ya da sahte olmalı)")
    return secim == "telegram"


def _bot_adi(ayar: Yapilandirma) -> str:
    return ayar.telegram_bot_adi.strip().lstrip("@")


def telegram_hazir(ayar: Yapilandirma | None = None) -> bool:
    """Gerçek Telegram seçiliyse jeton ve bot adı da gerekir."""
    ayar = ayar or yapilandirma()
    return not telegram_gercek_mi(ayar) or bool(ayar.telegram_bot_token.get_secret_value().strip() and _bot_adi(ayar))


def telegram_adresi(ayar: Yapilandirma | None = None) -> str:
    """Botun açılış adresi; sonuna ?start=<kod> eklenir."""
    ayar = ayar or yapilandirma()
    return f"https://t.me/{_bot_adi(ayar)}" if telegram_gercek_mi(ayar) else SAHTE_ADRES


def telegram_gondericisi(ayar: Yapilandirma | None = None) -> Gonderici:
    ayar = ayar or yapilandirma()
    if telegram_gercek_mi(ayar):
        return TelegramGonderici(ayar.telegram_bot_token.get_secret_value().strip())
    return SahteTelegram()

