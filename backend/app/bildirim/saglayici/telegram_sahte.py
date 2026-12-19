"""Sahte Telegram: internete çıkmaz. Giden mesajlar sahte.GIDENLER["telegram"] içinde durur.

Öğrencinin bota yazması ve botu engellemesi mesaj_guncellemesi / engel_guncellemesi ile taklit edilir;
bunlar Telegram'ın gönderdiği verinin aynı biçimindedir.
"""

from app.bildirim.saglayici.sahte import ENGELLEYENLER, SahteGonderici
from app.bildirim.saglayici.temel import AliciUlasilamaz, Mesaj

# Gerçek bir bota gitmesin diye sahte bağlantı ".invalid" adresindedir (bu ad hiçbir siteye verilmez)
SAHTE_ADRES = "https://telegram.invalid/sahte_bot"


class SahteTelegram(SahteGonderici):
    def __init__(self):
        super().__init__("telegram")

    def gonder(self, mesaj: Mesaj) -> None:
        if mesaj.alici in ENGELLEYENLER:
            raise AliciUlasilamaz("Telegram sohbetine ulaşılamıyor: bot was blocked by the user")
        super().gonder(mesaj)


def mesaj_guncellemesi(chat_id: int, metin: str, tur: str = "private", no: int = 1) -> dict:
    return {"update_id": no, "message": {"message_id": no, "chat": {"id": chat_id, "type": tur}, "text": metin}}


def engel_guncellemesi(chat_id: int, no: int = 1) -> dict:
    return {"update_id": no, "my_chat_member": {
        "chat": {"id": chat_id, "type": "private"}, "new_chat_member": {"status": "kicked"}}}
