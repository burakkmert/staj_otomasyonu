"""Anthropic, OpenRouter ve Ollama ile soru-cevap. İsteğin ve cevabın biçimi okuma modülündeki
okuyuculardan gelir (aynı anahtar ve model ayarı); yalnızca metin gider, belge gitmez.

Kullanıcı cevabı beklediği için uzun bekleyerek yeniden denenmez; hata olursa soru komisyona düşer.
Yerel modelde (Ollama) bağlantı kopması ya da sunucu hatası bir kez, kısa beklemeyle yinelenir:
model belleğe yüklenirken ilk istek düşebilir. Zaman aşımı yinelenmez.
"""

import time
from collections.abc import Callable

import httpx

from app.okuma.mesajli import MesajliOkuyucu, Parca
from app.okuma.temel import OkumaHatasi
from app.sohbet.saglayici.temel import JsonCevaplayici, Kullanim, SohbetServisHatasi

ZAMAN_ASIMI_SN = 30.0


class MesajliCevaplayici(JsonCevaplayici):
    def __init__(self, okuyucu: MesajliOkuyucu, istemci: httpx.Client | None = None,
                 zaman_asimi: float = ZAMAN_ASIMI_SN, yeniden_deneme: int = 0, bekleme_sn: float = 3.0,
                 uyu: Callable[[float], None] = time.sleep):
        self._ok = okuyucu
        self._istemci = istemci or httpx.Client(timeout=zaman_asimi)
        self._yeniden_deneme = yeniden_deneme
        self._bekleme_sn = bekleme_sn
        self._uyu = uyu
        self.saglayici, self.model = okuyucu.saglayici, okuyucu.model

    def __repr__(self) -> str:
        return f"MesajliCevaplayici({self.saglayici}, model={self.model!r})"

    def _json(self, sistem: str, metin: str, sema: dict) -> tuple[object, Kullanim, dict]:
        govde = self._ok._govde(sistem, [Parca(metin=metin)], sema)
        deneme = 0
        while True:
            deneme += 1
            yinelenebilir = deneme <= self._yeniden_deneme
            try:
                yanit = self._istemci.post(self._ok.adres, json=govde, headers=self._ok._basliklar())
            except httpx.TimeoutException as e:
                raise SohbetServisHatasi(f"{self.saglayici} zamanında cevap vermedi ({type(e).__name__}).") from None
            except httpx.TransportError as e:
                if yinelenebilir:
                    self._uyu(self._bekleme_sn)
                    continue
                raise SohbetServisHatasi(f"{self.saglayici} servisine ulaşılamadı ({type(e).__name__}).") from None
            if yanit.status_code == 200:
                break
            if yanit.status_code >= 500 and yinelenebilir:
                self._uyu(self._bekleme_sn)
                continue
            raise SohbetServisHatasi(f"{self.saglayici} {yanit.status_code} döndü.")
        ham = yanit.json()
        try:
            veri, k = self._ok._cevap(ham)
        except OkumaHatasi as e:
            raise SohbetServisHatasi(str(e)) from None
        return veri, Kullanim(self.saglayici, self.model, k.giris, k.cikis), ham
