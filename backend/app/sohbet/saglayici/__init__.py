"""Soru-cevap sağlayıcısının seçimi. Belge okuyucusuyla aynı ayardan gelir: OKUMA_SAGLAYICI
(gemini / anthropic / openrouter / sahte) ve OKUMA_MODELI; anahtarlar da aynı (STAJ_GEMINI_KEY,
STAJ_CLAUDE_KEY, STAJ_OPENROUTER_KEY)."""

from app.okuma.temel import OkumaHatasi
from app.sohbet.saglayici.temel import (
    ALAKASIZ, CEVAP, EMIN_DEGIL, BenzerGirdisi, BenzerKarari, Cevaplayici, ModelCevabi, ParcaGirdisi,
    SohbetServisHatasi,
)
from app.yapilandirma import Yapilandirma, yapilandirma

__all__ = ["ALAKASIZ", "CEVAP", "EMIN_DEGIL", "BenzerGirdisi", "BenzerKarari", "Cevaplayici", "ModelCevabi",
           "ParcaGirdisi", "SohbetServisHatasi", "cevaplayici_olustur"]


def cevaplayici_olustur(ayar: Yapilandirma | None = None) -> Cevaplayici:
    ayar = ayar or yapilandirma()
    saglayici = ayar.okuma_saglayici.strip().lower()
    if saglayici == "gemini":
        from app.sohbet.saglayici.gemini import GeminiCevaplayici

        return GeminiCevaplayici(ayar.staj_gemini_key.get_secret_value(), ayar.okuma_modeli)
    if saglayici in ("anthropic", "claude", "openrouter"):
        from app.okuma import okuyucu_olustur
        from app.sohbet.saglayici.mesajli import MesajliCevaplayici

        try:
            return MesajliCevaplayici(okuyucu_olustur(ayar))
        except OkumaHatasi as e:
            raise SohbetServisHatasi(str(e)) from None
    if saglayici == "sahte":
        from app.sohbet.saglayici.sahte import SahteCevaplayici

        return SahteCevaplayici()
    raise SohbetServisHatasi(
        f"Bilinmeyen sağlayıcı: {saglayici!r} (gemini, anthropic, openrouter ya da sahte olmalı).")
