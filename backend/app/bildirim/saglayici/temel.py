"""Sağlayıcıların ortak tanımları."""

from dataclasses import dataclass
from typing import Protocol


class GonderimHatasi(Exception):
    """Mesaj gönderilemedi (bağlantı, sunucu, yanlış adres). Mesaj kaybolmaz, yeniden denenir."""


@dataclass(frozen=True)
class Mesaj:
    alici: str          # e-posta adresi ya da telefon numarası
    konu: str
    metin: str


class Gonderici(Protocol):
    kanal: str          # "eposta" ya da "whatsapp"

    def gonder(self, mesaj: Mesaj) -> None:
        """Gönderir; olmazsa GonderimHatasi fırlatır."""
