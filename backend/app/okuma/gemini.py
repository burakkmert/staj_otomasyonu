"""Google Gemini okuyucusu (Interactions API, bedava katman).

Belge ve alan listesi gönderilir, cevap sabit JSON şemasıyla istenir.
Kaynak: aistudio.google.com/docs (interactions, structured-output, document-processing,
image-understanding, thinking, api-errors), 16 Aralık 2026'da okundu.

Gemini'ye yalnızca uydurma belge gönderilir.
"""

import base64
import json
import time
from collections.abc import Callable

import httpx

from app.okuma.alanlar import BelgeTanimi
from app.okuma.sema import TALIMAT, alan_listesi_metni, cevabi_dogrula, json_semasi
from app.okuma.temel import Belge, GunlukSinirDoldu, OkumaHatasi, OkumaSonucu

ADRES = "https://generativelanguage.googleapis.com/v1beta/interactions"
EN_COK_YENIDEN_DENEME = 3
# 429 gelince beklenecek süreler (saniye). Sunucu Retry-After verirse o kullanılır.
BEKLEMELER = (20.0, 40.0, 60.0)
# 429'un günlük kota anlamına gelen kodu (docs/api-errors)
GUNLUK_KOTA_KODU = "quota_exceeded"


def istek_govdesi(belge: Belge, tanim: BelgeTanimi, model: str, dusunme: str | None) -> dict:
    """Gönderilecek gövde. Yalnızca belge, alan listesi ve talimat; dosya adı yok."""
    tur = "document" if belge.mime_turu == "application/pdf" else "image"
    govde = {
        "model": model,
        "system_instruction": TALIMAT,
        "input": [
            {"type": "text", "text": alan_listesi_metni(tanim)},
            {
                "type": tur,
                "data": base64.b64encode(belge.icerik).decode("ascii"),
                "mime_type": belge.mime_turu,
            },
        ],
        "response_format": {
            "type": "text",
            "mime_type": "application/json",
            "schema": json_semasi(tanim),
        },
        "store": False,
    }
    if dusunme:
        govde["generation_config"] = {"thinking_level": dusunme}
    return govde


def cevap_metni(cevap: dict) -> str:
    """Cevaptaki model çıktısının metnini bulur.

    Belgelerdeki örnekte metin steps[-1].content[].text içinde. Biçim değişirse diye
    outputs ve output_text de denenir.
    """
    for anahtar in ("steps", "outputs"):
        adimlar = cevap.get(anahtar)
        if isinstance(adimlar, list):
            for adim in reversed(adimlar):
                if not isinstance(adim, dict) or adim.get("type") == "thought":
                    continue
                icerik = adim.get("content", [adim])
                parcalar = [
                    p.get("text", "") for p in icerik
                    if isinstance(p, dict) and p.get("type") == "text"
                ]
                if any(parcalar):
                    return "".join(parcalar)
    if isinstance(cevap.get("output_text"), str):
        return cevap["output_text"]
    raise OkumaHatasi("Cevapta model çıktısı bulunamadı.")


def _hata_kodu(yanit: httpx.Response) -> tuple[str, str]:
    try:
        hata = yanit.json().get("error", {})
    except ValueError:
        return "", yanit.text[:300]
    return str(hata.get("code", "") or hata.get("status", "")), str(hata.get("message", ""))[:300]


class GeminiOkuyucu:
    saglayici = "gemini"

    def __init__(
        self,
        anahtar: str,
        model: str,
        dusunme: str | None = None,
        istemci: httpx.Client | None = None,
        uyu: Callable[[float], None] = time.sleep,
        zaman_asimi: float = 180.0,
    ):
        if not anahtar:
            raise OkumaHatasi(
                "STAJ_GEMINI_KEY boş. Anahtarı .env dosyasına yazın (bkz. .env.example)."
            )
        self.model = model
        self.dusunme = dusunme or None
        self._anahtar = anahtar
        self._istemci = istemci or httpx.Client(timeout=zaman_asimi)
        self._uyu = uyu

    def __repr__(self) -> str:  # anahtar hiçbir yerde görünmesin
        return f"GeminiOkuyucu(model={self.model!r})"

    def oku(self, belge: Belge, tanim: BelgeTanimi) -> OkumaSonucu:
        govde = istek_govdesi(belge, tanim, self.model, self.dusunme)
        basliklar = {"x-goog-api-key": self._anahtar, "Content-Type": "application/json"}

        deneme = 0
        baslangic = time.monotonic()
        while True:
            deneme += 1
            try:
                yanit = self._istemci.post(ADRES, json=govde, headers=basliklar)
            except httpx.HTTPError as e:
                # İstisna metni isteği (ve başlıkları) içermez; yalnızca türünü yazıyoruz.
                raise OkumaHatasi(f"Bağlantı hatası: {type(e).__name__}") from None

            if yanit.status_code == 200:
                break

            kod, mesaj = _hata_kodu(yanit)
            if yanit.status_code == 429:
                if kod == GUNLUK_KOTA_KODU or "daily" in mesaj.lower() or "per day" in mesaj.lower():
                    raise GunlukSinirDoldu(f"Gemini günlük kotası doldu ({kod}): {mesaj}")
                if deneme > EN_COK_YENIDEN_DENEME:
                    raise OkumaHatasi(
                        f"429 hatası {EN_COK_YENIDEN_DENEME} yeniden denemede de sürdü ({kod}). "
                        "Dakikalık sınır aşılıyor olabilir ya da günlük kota dolmuş olabilir."
                    )
                self._uyu(self._bekleme(yanit, deneme))
                continue
            raise OkumaHatasi(f"Gemini {yanit.status_code} döndü ({kod}): {mesaj}")

        sure = time.monotonic() - baslangic
        ham = yanit.json()
        metin = cevap_metni(ham)
        try:
            veri = json.loads(metin)
        except ValueError:
            raise OkumaHatasi(f"Cevap JSON değil: {metin[:200]}") from None
        sorunlar = cevabi_dogrula(veri, tanim)
        if sorunlar:
            raise OkumaHatasi("Cevap şemaya uymuyor: " + "; ".join(sorunlar[:5]))

        kullanim = ham.get("usage") or {}
        return OkumaSonucu(
            veri=veri,
            saglayici=self.saglayici,
            model=self.model,
            sure_sn=sure,
            giris_token=int(kullanim.get("total_input_tokens") or 0),
            cikis_token=int(kullanim.get("total_output_tokens") or 0),
            dusunme_token=int(kullanim.get("total_thought_tokens") or 0),
            deneme_sayisi=deneme,
            ham_cevap=ham,
        )

    @staticmethod
    def _bekleme(yanit: httpx.Response, deneme: int) -> float:
        try:
            return max(1.0, float(yanit.headers.get("retry-after", "")))
        except ValueError:
            return BEKLEMELER[min(deneme, len(BEKLEMELER)) - 1]
