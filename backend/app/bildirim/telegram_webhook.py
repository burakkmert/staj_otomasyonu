"""Telegram webhook'unu kurar, siler ya da durumunu gösterir (Vercel'de yoklama yerine; docs/vercel.md).

    python -m app.bildirim.telegram_webhook kur      # SITE_ADRESI/api/telegram/webhook adresini Telegram'a bildirir
    python -m app.bildirim.telegram_webhook durum
    python -m app.bildirim.telegram_webhook sil      # Docker'daki yoklamaya dönmek için

Gerekenler: TELEGRAM_BOT_TOKEN, TELEGRAM_WEBHOOK_GIZLI (Vercel'deki değerle aynı), SITE_ADRESI (https).
Telegram'a giden bir çağrıdır; jeton ekrana yazılmaz.
"""

import sys

from app.bildirim.saglayici import GonderimHatasi
from app.bildirim.saglayici.telegram import TelegramGonderici
from app.yapilandirma import yapilandirma

YOL = "/api/telegram/webhook"


def calistir(komut: str) -> tuple[int, str]:
    ayar = yapilandirma()
    jeton = ayar.telegram_bot_token.get_secret_value().strip()
    if not jeton:
        return 1, "TELEGRAM_BOT_TOKEN boş."
    g = TelegramGonderici(jeton)
    try:
        if komut == "kur":
            gizli = ayar.telegram_webhook_gizli.get_secret_value()
            if len(gizli) < 16:
                return 1, "TELEGRAM_WEBHOOK_GIZLI en az 16 karakter olmalı (Vercel'deki değerle aynı)."
            site = ayar.site_adresi.rstrip("/")
            if not site.startswith("https://"):
                return 1, "SITE_ADRESI https:// ile başlamalı (Telegram yalnızca HTTPS adrese gönderir)."
            g.webhook_kur(site + YOL, gizli)
            return 0, f"Webhook kuruldu: {site}{YOL}"
        if komut == "sil":
            g.webhook_sil()
            return 0, "Webhook silindi; Docker'daki yoklama yeniden çalışabilir."
        if komut == "durum":
            d = g.webhook_durumu()
            return 0, (f"Adres: {d.get('url') or '(yok)'}\nBekleyen olay: {d.get('pending_update_count', 0)}\n"
                       f"Son hata: {d.get('last_error_message') or '(yok)'}")
    except GonderimHatasi as e:
        return 1, str(e)
    return 1, "Kullanım: python -m app.bildirim.telegram_webhook kur|durum|sil"


if __name__ == "__main__":
    kod, yazi = calistir(sys.argv[1] if len(sys.argv) > 1 else "")
    print(yazi)
    sys.exit(kod)
