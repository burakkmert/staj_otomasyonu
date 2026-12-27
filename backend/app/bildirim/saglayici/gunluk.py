"""Günlüğe yazan e-posta göndericisi (geliştirme).

E-posta dışarı gönderilmez: alıcı, konu ve metin terminale (docker compose logs backend) yazılır;
mesajın kendisi zaten bildirimler tablosunda kayıtlıdır. SMTP sunucusu girilmemişse de bu kullanılır.
Mesaj metinlerinde T.C. kimlik numarası ve belge içeriği bulunmaz (bildirim/metinler.py).

Üretimde (ORTAM=uretim) metin terminale yazılmaz: giriş kodu yalnızca e-postayla gidebilir. E-posta
ayarlanmamışsa gönderim hata sayılır ve kayda öyle geçer."""

import logging

from app.bildirim.saglayici.temel import GonderimHatasi, Mesaj, demo_adresine_gonderme

log = logging.getLogger("uvicorn.error")


class GunlukGonderici:
    kanal = "eposta"

    def __init__(self, metni_yaz: bool = True):
        self.metni_yaz = metni_yaz

    @demo_adresine_gonderme
    def gonder(self, mesaj: Mesaj) -> None:
        if not self.metni_yaz:
            log.error("E-posta ayarlı değil, mesaj gönderilmedi (BILDIRIM_EPOSTA=smtp ve SMTP_* değerleri gerekli).")
            raise GonderimHatasi("E-posta ayarlı değil (BILDIRIM_EPOSTA=smtp ve SMTP_* değerleri gerekli).")
        log.info("[E-POSTA GÖNDERİLMEDİ, geliştirme] Alıcı: %s | Konu: %s\n%s", mesaj.alici, mesaj.konu, mesaj.metin)
