"""Bütün okuyucuların uyduğu ortak arayüz.

Uygulamanın geri kalanı yalnızca bu arayüzü bilir. Sağlayıcı değişirse (Gemini, Claude,
yerel model) yalnızca okuma/ klasöründeki ilgili dosya değişir.
"""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

from app.okuma.alanlar import BelgeTanimi

DOSYA_TURLERI = {
    ".pdf": "application/pdf",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
}


class OkumaHatasi(Exception):
    """Okuma yapılamadı. Mesaj hiçbir zaman API anahtarını içermez."""


class AnahtarYok(OkumaHatasi):
    pass


class GunlukSinirDoldu(OkumaHatasi):
    """Sağlayıcının günlük kotası doldu; bugün başka istek gönderilmemeli."""


class ServisHatasi(OkumaHatasi):
    """Sağlayıcıya ulaşılamadı (500, 502, 503, 504 ya da zaman aşımı), yeniden denemeler de olmadı.

    Bu "belge okunamadı" değildir: belge saklanır, başvuru "okuma bekliyor" durumuna geçer,
    öğrenciden yeni dosya istenmez. Daha sonra yeniden okunur (zamanlayıcı 3. aşamada).
    """


@dataclass
class Belge:
    """Okunacak belge: yalnızca içerik ve türü. Dosya adı bilerek tutulmaz."""

    icerik: bytes
    mime_turu: str

    @classmethod
    def dosyadan(cls, yol: Path) -> "Belge":
        mime = DOSYA_TURLERI.get(yol.suffix.lower())
        if mime is None:
            raise OkumaHatasi(f"Desteklenmeyen dosya türü: {yol.suffix}")
        return cls(icerik=yol.read_bytes(), mime_turu=mime)


@dataclass
class OkumaSonucu:
    veri: dict                     # {"alanlar": {...}, "isaretler": {...}}
    saglayici: str
    model: str
    sure_sn: float = 0.0
    giris_token: int = 0
    cikis_token: int = 0
    dusunme_token: int = 0
    goruntu_token: int = 0
    deneme_sayisi: int = 1
    ham_cevap: dict = field(default_factory=dict)


class Okuyucu(Protocol):
    saglayici: str
    model: str

    def oku(self, belge: Belge, tanim: BelgeTanimi) -> OkumaSonucu: ...

    def isaretlere_bak(self, belge: Belge, tanim: BelgeTanimi) -> OkumaSonucu:
        """İmza ve kaşe kutularına ikinci bakış (app.okuma.ikinci_bakis). veri: kutu kutu cevap."""
        ...

    def defter_oku(self, belge: Belge) -> OkumaSonucu:
        """Staj defterini sayfa sayfa okur (app.okuma.defter). veri: {"sayfalar": [...]}"""
        ...
