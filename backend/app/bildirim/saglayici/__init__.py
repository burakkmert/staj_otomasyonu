"""Göndericiyi .env'e göre seçer: BILDIRIM_EPOSTA (smtp, sahte), BILDIRIM_TELEGRAM (telegram,
sahte), BILDIRIM_WHATSAPP (sahte; yeni mesajlarda kullanılmaz)."""

from app.bildirim.saglayici.sahte import SahteGonderici
from app.bildirim.saglayici.smtp import SmtpGonderici
from app.bildirim.saglayici.telegram import TelegramGonderici
from app.bildirim.saglayici.telegram_sahte import SAHTE_ADRES, SahteTelegram
from app.bildirim.saglayici.temel import AliciUlasilamaz, Gonderici, GonderimHatasi, Mesaj
from app.yapilandirma import Yapilandirma, yapilandirma

__all__ = ["AliciUlasilamaz", "Gonderici", "GonderimHatasi", "Mesaj", "eposta_gondericisi", "telegram_adresi",
           "telegram_gercek_mi", "telegram_gondericisi", "telegram_hazir", "whatsapp_gondericisi"]


def eposta_gondericisi(ayar: Yapilandirma | None = None) -> Gonderici:
    ayar = ayar or yapilandirma()
    secim = ayar.bildirim_eposta.strip().lower()
    if secim == "sahte":
        return SahteGonderici("eposta")
    if secim == "smtp":
        return SmtpGonderici(ayar.smtp_sunucu, ayar.smtp_port, ayar.bildirim_gonderen, ayar.smtp_kullanici,
                             ayar.smtp_sifre.get_secret_value(), ayar.smtp_tls)
    raise ValueError(f"Bilinmeyen e-posta sağlayıcısı: {ayar.bildirim_eposta} (smtp ya da sahte olmalı)")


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


def whatsapp_gondericisi(ayar: Yapilandirma | None = None) -> Gonderici:
    ayar = ayar or yapilandirma()
    secim = ayar.bildirim_whatsapp.strip().lower()
    if secim == "sahte":
        return SahteGonderici("whatsapp")
    raise ValueError(f"Bilinmeyen WhatsApp sağlayıcısı: {ayar.bildirim_whatsapp} (şimdilik yalnızca sahte)")
