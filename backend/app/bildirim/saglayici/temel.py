"""Sağlayıcıların ortak tanımları."""

import functools
import logging
from dataclasses import dataclass
from typing import Protocol

from app.demo import demo_adresi_mi

log = logging.getLogger("uvicorn.error")


class GonderimHatasi(Exception):
    """Mesaj gönderilemedi (bağlantı, sunucu, yanlış adres). Mesaj kaybolmaz, yeniden denenir."""


class AliciUlasilamaz(GonderimHatasi):
    """Bu alıcıya artık gönderilemez (bot engellenmiş, sohbet silinmiş). Telegram bağlantısı kaldırılır."""


@dataclass(frozen=True)
class Mesaj:
    alici: str          # e-posta adresi ya da Telegram sohbet numarası
    konu: str
    metin: str


def demo_adresine_gonderme(gonder):
    """Göndericilerin gonder'ine: demo-*@ornek.test alıcısına hiçbir şey gönderilmez, gitmiş sayılır
    (gerçek SMTP hesabı olmayan adreslere posta atıp itibarını bozmasın)."""

    @functools.wraps(gonder)
    def suzulmus(self, mesaj: "Mesaj") -> None:
        if demo_adresi_mi(mesaj.alici):
            log.info("Deneme adresine e-posta gönderilmedi: %s", mesaj.konu)
            return
        gonder(self, mesaj)

    return suzulmus


class Gonderici(Protocol):
    kanal: str          # "eposta" ya da "telegram"

    def gonder(self, mesaj: Mesaj) -> None:
        """Gönderir; olmazsa GonderimHatasi fırlatır."""
