"""Sahte okuyucu: hiçbir servise bağlanmadan hazır cevap döndürür.

Testler bununla ücretsiz ve internetsiz çalışır. Sunumda internet kesilirse de kullanılır.
"""

from collections.abc import Callable

from app.okuma.alanlar import BelgeTanimi
from app.okuma.sema import cevabi_dogrula
from app.okuma.temel import Belge, OkumaHatasi, OkumaSonucu

Cevaplayici = Callable[[Belge, BelgeTanimi], dict]


def hepsi_bos(_: Belge, tanim: BelgeTanimi) -> dict:
    return {
        "belge_okunuyor": "evet",
        "alanlar": {a.anahtar: {"durum": "bos", "deger": None, "emin": "evet"} for a in tanim.alanlar},
        "isaretler": {a.anahtar: "yok" for a in tanim.isaretler},
    }


class SahteOkuyucu:
    saglayici = "sahte"

    def __init__(self, cevaplayici: Cevaplayici = hepsi_bos, model: str = "sahte"):
        self.model = model
        self._cevaplayici = cevaplayici
        self.okunanlar: list[Belge] = []

    def oku(self, belge: Belge, tanim: BelgeTanimi) -> OkumaSonucu:
        self.okunanlar.append(belge)
        veri = self._cevaplayici(belge, tanim)
        sorunlar = cevabi_dogrula(veri, tanim)
        if sorunlar:
            raise OkumaHatasi("Sahte cevap şemaya uymuyor: " + "; ".join(sorunlar[:5]))
        return OkumaSonucu(veri=veri, saglayici=self.saglayici, model=self.model)
