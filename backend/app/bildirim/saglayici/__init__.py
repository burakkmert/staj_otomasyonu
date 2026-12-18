"""Göndericiyi .env'e göre seçer: BILDIRIM_EPOSTA (smtp, sahte), BILDIRIM_WHATSAPP (sahte)."""

from app.bildirim.saglayici.sahte import SahteGonderici
from app.bildirim.saglayici.smtp import SmtpGonderici
from app.bildirim.saglayici.temel import Gonderici, GonderimHatasi, Mesaj
from app.yapilandirma import Yapilandirma, yapilandirma

__all__ = ["Gonderici", "GonderimHatasi", "Mesaj", "eposta_gondericisi", "whatsapp_gondericisi"]


def eposta_gondericisi(ayar: Yapilandirma | None = None) -> Gonderici:
    ayar = ayar or yapilandirma()
    secim = ayar.bildirim_eposta.strip().lower()
    if secim == "sahte":
        return SahteGonderici("eposta")
    if secim == "smtp":
        return SmtpGonderici(ayar.smtp_sunucu, ayar.smtp_port, ayar.bildirim_gonderen, ayar.smtp_kullanici,
                             ayar.smtp_sifre.get_secret_value(), ayar.smtp_tls)
    raise ValueError(f"Bilinmeyen e-posta sağlayıcısı: {ayar.bildirim_eposta} (smtp ya da sahte olmalı)")


def whatsapp_gondericisi(ayar: Yapilandirma | None = None) -> Gonderici:
    ayar = ayar or yapilandirma()
    secim = ayar.bildirim_whatsapp.strip().lower()
    if secim == "sahte":
        return SahteGonderici("whatsapp")
    raise ValueError(f"Bilinmeyen WhatsApp sağlayıcısı: {ayar.bildirim_whatsapp} (şimdilik yalnızca sahte)")
