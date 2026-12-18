"""Google Gemini ile cevap (Interactions API, bedava katman; okumadaki istek biçimi).

Kaynak: aistudio.google.com/docs (interactions, structured-output, api-errors), 16 Aralık 2026'da okundu.
Kullanıcı cevabı beklediği için yeniden deneme yapılmaz: 429, sunucu hatası ya da zaman aşımında
SohbetServisHatasi verilir ve soru hocaya düşer, kaybolmaz.
"""

import json

import httpx

from app.okuma.gemini import ADRES, cevap_metni
from app.okuma.temel import OkumaHatasi
from app.sohbet.istem import JSON_SEMASI, TALIMAT, cevabi_coz, istem_metni
from app.sohbet.saglayici.temel import ModelCevabi, ParcaGirdisi, SohbetServisHatasi

ZAMAN_ASIMI_SN = 30.0


def istek_govdesi(soru: str, parcalar: list[ParcaGirdisi], model: str) -> dict:
    return {
        "model": model,
        "system_instruction": TALIMAT,
        "input": [{"type": "text", "text": istem_metni(soru, parcalar)}],
        "response_format": {"type": "text", "mime_type": "application/json", "schema": JSON_SEMASI},
        "store": False,
    }


class GeminiCevaplayici:
    saglayici = "gemini"

    def __init__(self, anahtar: str, model: str, istemci: httpx.Client | None = None):
        if not anahtar:
            raise SohbetServisHatasi("STAJ_GEMINI_KEY boş. Anahtarı .env dosyasına yazın (bkz. .env.example).")
        self.model = model
        self._anahtar = anahtar
        self._istemci = istemci or httpx.Client(timeout=ZAMAN_ASIMI_SN)

    def __repr__(self) -> str:  # anahtar hiçbir yerde görünmesin
        return f"GeminiCevaplayici(model={self.model!r})"

    def cevapla(self, soru: str, parcalar: list[ParcaGirdisi]) -> ModelCevabi:
        basliklar = {"x-goog-api-key": self._anahtar, "Content-Type": "application/json"}
        try:
            yanit = self._istemci.post(ADRES, json=istek_govdesi(soru, parcalar, self.model), headers=basliklar)
        except (httpx.TimeoutException, httpx.TransportError) as e:
            raise SohbetServisHatasi(f"Gemini'ye ulaşılamadı ({type(e).__name__}).") from None
        if yanit.status_code != 200:
            kod = ""
            try:
                hata = yanit.json().get("error", {})
                kod = str(hata.get("code", "") or hata.get("status", ""))
            except ValueError:
                pass
            raise SohbetServisHatasi(f"Gemini {yanit.status_code} döndü ({kod}).")
        ham = yanit.json()
        try:
            veri = json.loads(cevap_metni(ham))
        except (OkumaHatasi, ValueError):
            raise SohbetServisHatasi("Gemini'nin cevabı JSON değil.") from None
        cozulen = cevabi_coz(veri)
        if cozulen is None:
            raise SohbetServisHatasi("Gemini'nin cevabı şemaya uymuyor.")
        cevap_var, cevap, nolar = cozulen
        kullanim = ham.get("usage") or {}
        return ModelCevabi(
            cevap_var=cevap_var, cevap=cevap, kaynak_nolari=nolar, saglayici=self.saglayici, model=self.model,
            giris_token=int(kullanim.get("total_input_tokens") or 0),
            cikis_token=int(kullanim.get("total_output_tokens") or 0),
            ham=ham,
        )
