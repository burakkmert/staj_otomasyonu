"""Anthropic (Claude) okuyucusu: Messages API.

Anahtar STAJ_CLAUDE_KEY'den, model OKUMA_MODELI'nden okunur. Cevabın şemaya uyması için tek bir araç
(kaydet) tanımlanır ve model o aracı çağırmaya zorlanır; aracın girdisi okunan veridir.
PDF "document", görüntü "image" bloğu olarak base64 gider; dosya adı gönderilmez.
"""

import base64

from app.okuma.mesajli import Kullanim, MesajliOkuyucu, Parca
from app.okuma.temel import OkumaHatasi

ARAC = "kaydet"
EN_COK_CIKTI = 8192


class AnthropicOkuyucu(MesajliOkuyucu):
    saglayici = "anthropic"
    adres = "https://api.anthropic.com/v1/messages"
    anahtar_degiskeni = "STAJ_CLAUDE_KEY"

    def _basliklar(self) -> dict:
        return {"x-api-key": self._anahtar, "anthropic-version": "2023-06-01", "content-type": "application/json"}

    def _govde(self, sistem: str, parcalar: list[Parca], sema: dict) -> dict:
        icerik = []
        for p in parcalar:
            if p.metin is not None:
                icerik.append({"type": "text", "text": p.metin})
                continue
            tur = "document" if p.mime_turu == "application/pdf" else "image"
            icerik.append({"type": tur, "source": {"type": "base64", "media_type": p.mime_turu,
                                                   "data": base64.b64encode(p.icerik).decode("ascii")}})
        return {
            "model": self.model,
            "max_tokens": EN_COK_CIKTI,
            "system": sistem,
            "messages": [{"role": "user", "content": icerik}],
            "tools": [{"name": ARAC, "description": "Belgeden okunanları şemaya uygun kaydeder.", "input_schema": sema}],
            "tool_choice": {"type": "tool", "name": ARAC},
        }

    def _cevap(self, ham: dict) -> tuple[object, Kullanim]:
        veri = next((b.get("input") for b in ham.get("content") or []
                     if isinstance(b, dict) and b.get("type") == "tool_use" and b.get("name") == ARAC), None)
        if veri is None:
            raise OkumaHatasi("Cevapta okunan veri bulunamadı.")
        k = ham.get("usage") or {}
        return veri, Kullanim(giris=int(k.get("input_tokens") or 0), cikis=int(k.get("output_tokens") or 0))
