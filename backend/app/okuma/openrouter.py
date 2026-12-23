"""OpenRouter okuyucusu: OpenAI uyumlu chat completions ucu.

Anahtar STAJ_OPENROUTER_KEY'den, model OKUMA_MODELI'nden okunur (ör. bir sağlayıcı/model adı).
Cevap response_format json_schema (strict) ile istenir. PDF "file" parçası olarak gider; dosya adı
yerine sabit "belge.pdf" yazılır, gerçek dosya adı gönderilmez. Görüntü data: adresiyle gider.
"""

import base64

from app.okuma.mesajli import Kullanim, MesajliOkuyucu, Parca, json_coz
from app.okuma.temel import OkumaHatasi

SABIT_DOSYA_ADI = "belge.pdf"


class OpenRouterOkuyucu(MesajliOkuyucu):
    saglayici = "openrouter"
    adres = "https://openrouter.ai/api/v1/chat/completions"
    anahtar_degiskeni = "STAJ_OPENROUTER_KEY"

    def _basliklar(self) -> dict:
        return {"Authorization": f"Bearer {self._anahtar}", "Content-Type": "application/json"}

    def _govde(self, sistem: str, parcalar: list[Parca], sema: dict) -> dict:
        icerik = []
        for p in parcalar:
            if p.metin is not None:
                icerik.append({"type": "text", "text": p.metin})
                continue
            veri = f"data:{p.mime_turu};base64,{base64.b64encode(p.icerik).decode('ascii')}"
            if p.mime_turu == "application/pdf":
                icerik.append({"type": "file", "file": {"filename": SABIT_DOSYA_ADI, "file_data": veri}})
            else:
                icerik.append({"type": "image_url", "image_url": {"url": veri}})
        return {
            "model": self.model,
            "messages": [{"role": "system", "content": sistem}, {"role": "user", "content": icerik}],
            "response_format": {"type": "json_schema",
                                "json_schema": {"name": "okuma", "strict": True, "schema": sema}},
        }

    def _cevap(self, ham: dict) -> tuple[object, Kullanim]:
        try:
            metin = ham["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError):
            raise OkumaHatasi("Cevapta model çıktısı bulunamadı.") from None
        if isinstance(metin, list):          # bazı modeller parçalı metin döndürür
            metin = "".join(p.get("text", "") for p in metin if isinstance(p, dict))
        k = ham.get("usage") or {}
        ayrinti = k.get("completion_tokens_details") or {}
        return json_coz(metin or ""), Kullanim(giris=int(k.get("prompt_tokens") or 0),
                                               cikis=int(k.get("completion_tokens") or 0),
                                               dusunme=int(ayrinti.get("reasoning_tokens") or 0))
