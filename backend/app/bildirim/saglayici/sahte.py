"""Sahte gönderici: hiçbir yere bağlanmaz, mesajı bellekte tutar.

Testler bununla internetsiz çalışır. Telegram'ın sahtesi telegram_sahte.py'dedir.
WhatsApp'ın yalnızca sahtesi vardır ve yeni mesajlarda seçilmez (kanal Telegram, 19 Aralık 2026 kararı).
Günlüğe mesajın metni değil yalnızca kanalı ve konusu yazılır."""

import logging

from app.bildirim.saglayici.temel import GonderimHatasi, Mesaj

log = logging.getLogger("uvicorn.error")

# Gönderilen mesajlar (testler bakar). Kanal adına göre.
GIDENLER: dict[str, list[Mesaj]] = {"eposta": [], "telegram": [], "whatsapp": []}
# Testler bir kanalın hata vermesini isteyebilir
HATALI_KANALLAR: set[str] = set()
# Sahte Telegram'da botu engellemiş sohbetler
ENGELLEYENLER: set[str] = set()


def sifirla() -> None:
    for liste in GIDENLER.values():
        liste.clear()
    HATALI_KANALLAR.clear()
    ENGELLEYENLER.clear()


class SahteGonderici:
    def __init__(self, kanal: str):
        self.kanal = kanal

    def gonder(self, mesaj: Mesaj) -> None:
        if self.kanal in HATALI_KANALLAR:
            raise GonderimHatasi(f"Sahte {self.kanal} hata verdi.")
        GIDENLER[self.kanal].append(mesaj)
        log.info("[SAHTE %s] %s", self.kanal.upper(), mesaj.konu)
