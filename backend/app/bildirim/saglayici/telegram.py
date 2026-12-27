"""Telegram Bot API: mesaj gönderme (sendMessage) ve gelen mesajları yoklama (getUpdates).

Telegram, bot jetonunu istek adresinin içinde ister. Jeton günlüğe ve hata mesajına düşmesin diye:
- httpx'in istek adresini yazan bilgi satırları kapatılır,
- hatalarda adres ve asıl hata değil, yalnızca hatanın türü ve Telegram'ın açıklaması yazılır.
"""

import logging

import httpx

from app.bildirim.saglayici.temel import AliciUlasilamaz, GonderimHatasi, Mesaj

ADRES = "https://api.telegram.org"
# Telegram bir mesajda en çok 4096 karakter kabul eder; uzun mesaj satır sonundan bölünür
EN_UZUN = 4000

logging.getLogger("httpx").setLevel(logging.WARNING)


def parcala(metin: str, en_uzun: int = EN_UZUN) -> list[str]:
    parcalar = []
    while len(metin) > en_uzun:
        yer = metin.rfind("\n", 1, en_uzun + 1)
        yer = yer if yer > 0 else en_uzun
        parcalar.append(metin[:yer])
        metin = metin[yer:].lstrip("\n")
    return parcalar + ([metin] if metin else [])


class TelegramGonderici:
    kanal = "telegram"

    def __init__(self, jeton: str, istemci: httpx.Client | None = None, zaman_asimi: float = 10.0):
        self._jeton, self.zaman_asimi = jeton, zaman_asimi
        self._istemci = istemci or httpx.Client()

    def __repr__(self) -> str:      # jeton görünmesin
        return "TelegramGonderici()"

    def _cagir(self, yontem: str, govde: dict, zaman_asimi: float):
        if not self._jeton:
            raise GonderimHatasi("TELEGRAM_BOT_TOKEN tanımlı değil")
        hata = None
        try:
            yanit = self._istemci.post(f"{ADRES}/bot{self._jeton}/{yontem}", json=govde, timeout=zaman_asimi)
            veri = yanit.json()
        except (httpx.HTTPError, httpx.InvalidURL, ValueError) as e:
            hata = type(e).__name__
        # Hata except bloğunun dışında fırlatılır: asıl hata (içinde adres olabilir) eklenmez.
        if hata:
            raise GonderimHatasi(f"Telegram'a ulaşılamadı: {hata}")
        if isinstance(veri, dict) and veri.get("ok"):
            return veri.get("result")
        aciklama = str(veri.get("description", "") if isinstance(veri, dict) else "").replace(self._jeton, "***")
        # 403: öğrenci botu engellemiş ya da hesabını kapatmış. 400 "chat not found": sohbet yok.
        if yanit.status_code == 403 or (yanit.status_code == 400 and "chat not found" in aciklama.lower()):
            raise AliciUlasilamaz(f"Telegram sohbetine ulaşılamıyor: {aciklama}"[:200])
        raise GonderimHatasi(f"Telegram hata verdi ({yanit.status_code}): {aciklama}"[:200])

    def gonder(self, mesaj: Mesaj) -> None:
        for parca in parcala(mesaj.metin):
            self._cagir("sendMessage", {
                "chat_id": int(mesaj.alici), "text": parca, "link_preview_options": {"is_disabled": True},
            }, self.zaman_asimi)

    def webhook_kur(self, adres: str, gizli: str) -> None:
        """Telegram bota gelen mesajları bu adrese göndersin (yoklama yerine). gizli, her istekte
        X-Telegram-Bot-Api-Secret-Token başlığında gelir."""
        self._cagir("setWebhook", {"url": adres, "secret_token": gizli,
                                   "allowed_updates": ["message", "my_chat_member"]}, self.zaman_asimi)

    def webhook_sil(self) -> None:
        self._cagir("deleteWebhook", {}, self.zaman_asimi)

    def webhook_durumu(self) -> dict:
        return self._cagir("getWebhookInfo", {}, self.zaman_asimi) or {}

    def guncellemeler(self, baslangic: int | None, bekle_sn: int) -> list[dict]:
        """Yeni mesajları alır; yoksa en çok bekle_sn saniye bekler. baslangic'tan öncekiler okundu sayılır."""
        govde: dict = {"timeout": bekle_sn, "allowed_updates": ["message", "my_chat_member"]}
        if baslangic is not None:
            govde["offset"] = baslangic
        return self._cagir("getUpdates", govde, bekle_sn + self.zaman_asimi) or []
