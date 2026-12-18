"""Bütün chatbot sağlayıcılarının uyduğu ortak arayüz.

Uygulamanın geri kalanı yalnızca bunu bilir. Yerel modele geçerken bu klasöre yeni bir dosya
eklenir ve saglayici/__init__.py'deki seçime bir satır yazılır; başka hiçbir yer değişmez.
"""

from dataclasses import dataclass, field
from typing import Protocol


class SohbetServisHatasi(Exception):
    """Model cevap veremedi (bağlantı, kota, zaman aşımı, bozuk cevap). Soru hocaya düşer.
    Mesaj hiçbir zaman API anahtarını içermez."""


@dataclass
class ParcaGirdisi:
    """Modele giden bir kaynak parçası. no: istemdeki numarası (1'den başlar)."""

    no: int
    kaynak: str          # ayarlar, duyuru, hoca_cevabi
    bolum: str
    metin: str


@dataclass
class ModelCevabi:
    cevap_var: bool
    cevap: str
    kaynak_nolari: list[int]
    saglayici: str
    model: str
    giris_token: int = 0
    cikis_token: int = 0
    ham: dict = field(default_factory=dict)


class Cevaplayici(Protocol):
    saglayici: str
    model: str

    def cevapla(self, soru: str, parcalar: list[ParcaGirdisi]) -> ModelCevabi: ...
