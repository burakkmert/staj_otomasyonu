"""Anthropic ve OpenRouter ile soru-cevap. İsteğin ve cevabın biçimi okuma modülündeki
okuyuculardan gelir (aynı anahtar ve model ayarı); yalnızca metin gider, belge gitmez.

Kullanıcı cevabı beklediği için yeniden deneme yapılmaz; hata olursa soru komisyona düşer.
"""

import httpx

from app.okuma.mesajli import MesajliOkuyucu, Parca
from app.okuma.temel import OkumaHatasi
from app.sohbet.saglayici.temel import JsonCevaplayici, Kullanim, SohbetServisHatasi

ZAMAN_ASIMI_SN = 30.0


class MesajliCevaplayici(JsonCevaplayici):
    def __init__(self, okuyucu: MesajliOkuyucu, istemci: httpx.Client | None = None):
        self._ok = okuyucu
        self._istemci = istemci or httpx.Client(timeout=ZAMAN_ASIMI_SN)
        self.saglayici, self.model = okuyucu.saglayici, okuyucu.model

    def __repr__(self) -> str:
        return f"MesajliCevaplayici({self.saglayici}, model={self.model!r})"

    def _json(self, sistem: str, metin: str, sema: dict) -> tuple[object, Kullanim, dict]:
        govde = self._ok._govde(sistem, [Parca(metin=metin)], sema)
        try:
            yanit = self._istemci.post(self._ok.adres, json=govde, headers=self._ok._basliklar())
        except (httpx.TimeoutException, httpx.TransportError) as e:
            raise SohbetServisHatasi(f"{self.saglayici} servisine ulaşılamadı ({type(e).__name__}).") from None
        if yanit.status_code != 200:
            raise SohbetServisHatasi(f"{self.saglayici} {yanit.status_code} döndü.")
        ham = yanit.json()
        try:
            veri, k = self._ok._cevap(ham)
        except OkumaHatasi as e:
            raise SohbetServisHatasi(str(e)) from None
        return veri, Kullanim(self.saglayici, self.model, k.giris, k.cikis), ham
