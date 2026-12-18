"""Chatbot sağlayıcısının seçimi. Hangisi kullanılacağı .env'den gelir: SOHBET_SAGLAYICI
(gemini / sahte) ve SOHBET_MODELI. Anahtar STAJ_GEMINI_KEY'den okunur."""

from app.sohbet.saglayici.temel import Cevaplayici, ModelCevabi, ParcaGirdisi, SohbetServisHatasi
from app.yapilandirma import Yapilandirma, yapilandirma

__all__ = ["Cevaplayici", "ModelCevabi", "ParcaGirdisi", "SohbetServisHatasi", "cevaplayici_olustur"]


def cevaplayici_olustur(ayar: Yapilandirma | None = None) -> Cevaplayici:
    ayar = ayar or yapilandirma()
    saglayici = ayar.sohbet_saglayici.strip().lower()
    if saglayici == "gemini":
        from app.sohbet.saglayici.gemini import GeminiCevaplayici

        return GeminiCevaplayici(ayar.staj_gemini_key.get_secret_value(), ayar.sohbet_modeli)
    if saglayici == "sahte":
        from app.sohbet.saglayici.sahte import SahteCevaplayici

        return SahteCevaplayici()
    raise SohbetServisHatasi(f"Bilinmeyen sohbet sağlayıcısı: {saglayici!r} (gemini ya da sahte olmalı).")
