"""Günlüğe yazan e-posta göndericisi (geliştirme).

E-posta dışarı gönderilmez: alıcı, konu ve metin terminale (docker compose logs backend) yazılır;
mesajın kendisi zaten bildirimler tablosunda kayıtlıdır. SMTP sunucusu girilmemişse de bu kullanılır.
Mesaj metinlerinde T.C. kimlik numarası ve belge içeriği bulunmaz (bildirim/metinler.py)."""

import logging

from app.bildirim.saglayici.temel import Mesaj

log = logging.getLogger("uvicorn.error")


class GunlukGonderici:
    kanal = "eposta"

    def gonder(self, mesaj: Mesaj) -> None:
        log.info("[E-POSTA GÖNDERİLMEDİ, geliştirme] Alıcı: %s | Konu: %s\n%s", mesaj.alici, mesaj.konu, mesaj.metin)
