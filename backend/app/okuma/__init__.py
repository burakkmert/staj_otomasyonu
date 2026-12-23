"""Belge okuma modülü. Sağlayıcıya bağlanan bütün kod bu klasördedir.

Hangi sağlayıcı ve model kullanılacağı .env'den gelir:
OKUMA_SAGLAYICI (gemini / anthropic / openrouter / sahte) ve OKUMA_MODELI. "claude", "anthropic"in
eski adıdır. Yerel model yok.
"""

from app.okuma.temel import Okuyucu, OkumaHatasi
from app.yapilandirma import Yapilandirma, yapilandirma


def okuyucu_olustur(ayar: Yapilandirma | None = None) -> Okuyucu:
    ayar = ayar or yapilandirma()
    saglayici = ayar.okuma_saglayici.strip().lower()
    if saglayici == "gemini":
        from app.okuma.gemini import GeminiOkuyucu

        return GeminiOkuyucu(
            ayar.staj_gemini_key.get_secret_value(),
            ayar.okuma_modeli,
            ayar.okuma_dusunme_seviyesi,
            cozunurluk=ayar.okuma_cozunurlugu,
        )
    if saglayici in ("anthropic", "claude"):
        from app.okuma.anthropic import AnthropicOkuyucu

        return AnthropicOkuyucu(ayar.staj_claude_key.get_secret_value(), ayar.okuma_modeli)
    if saglayici == "openrouter":
        from app.okuma.openrouter import OpenRouterOkuyucu

        return OpenRouterOkuyucu(ayar.staj_openrouter_key.get_secret_value(), ayar.okuma_modeli)
    if saglayici == "sahte":
        from app.okuma.sahte import SahteOkuyucu, ornek_defter_cevaplayici, ornek_form_cevaplayici

        return SahteOkuyucu(ornek_form_cevaplayici(ayar.ornek_formlar_klasoru),
                            defterci=ornek_defter_cevaplayici(ayar.ornek_formlar_klasoru))
    raise OkumaHatasi(f"Bilinmeyen okuma sağlayıcısı: {saglayici!r} (gemini, anthropic, openrouter ya da sahte olmalı).")
