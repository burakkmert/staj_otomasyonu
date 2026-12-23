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

from app.okuma import defter, ikinci_bakis
from app.okuma.alanlar import BelgeTanimi
from app.okuma.sema import alan_listesi_metni, cevabi_dogrula, json_semasi, talimat
from app.okuma.temel import Belge, GunlukSinirDoldu, OkumaHatasi, OkumaSonucu, ServisHatasi

ADRES = "https://generativelanguage.googleapis.com/v1beta/interactions"
EN_COK_YENIDEN_DENEME = 3
# 429 gelince beklenecek süreler (saniye). Sunucu Retry-After verirse o kullanılır.
BEKLEMELER = (20.0, 40.0, 60.0)
# Sunucu hatası (500, 502, 503, 504) ve zaman aşımında artan bekleme.
SUNUCU_HATALARI = {500, 502, 503, 504}
SUNUCU_BEKLEMELERI = (5.0, 15.0, 30.0)
# 429'un günlük kota anlamına gelen kodu (docs/api-errors)
GUNLUK_KOTA_KODU = "quota_exceeded"
# Görüntü çözünürlüğü, her belge parçasına ayrı yazılır (docs/media-resolution).
# Görüntü: low 280, medium 560, high 1120, ultra_high 2240 token.
# PDF sayfası: low 280, medium 560, high 1120 token; PDF'te ultra_high yok.
COZUNURLUKLER = ("low", "medium", "high", "ultra_high")
# Kırpılmış kutular hep yüksek çözünürlükle gider: bütün sayfaya düşen token tek kutuya düşer.
IKINCI_BAKIS_COZUNURLUGU = "high"


def belge_cozunurlugu(cozunurluk: str | None, tur: str) -> str | None:
    if not cozunurluk:
        return None
    if cozunurluk not in COZUNURLUKLER:
        raise OkumaHatasi(f"Geçersiz OKUMA_COZUNURLUGU: {cozunurluk!r} ({', '.join(COZUNURLUKLER)}).")
    if tur == "document" and cozunurluk == "ultra_high":
        return "high"          # PDF için en yüksek seviye
    return cozunurluk


def istek_govdesi(
    belge: Belge,
    tanim: BelgeTanimi,
    model: str,
    dusunme: str | None,
    cozunurluk: str | None = "high",
) -> dict:
    """Gönderilecek gövde. Yalnızca belge, alan listesi (doğrulamada girilen değerlerle) ve talimat; dosya adı yok."""
    tur = "document" if belge.mime_turu == "application/pdf" else "image"
    parca = {
        "type": tur,
        "data": base64.b64encode(belge.icerik).decode("ascii"),
        "mime_type": belge.mime_turu,
    }
    seviye = belge_cozunurlugu(cozunurluk, tur)
    if seviye:
        parca["resolution"] = seviye
    govde = {
        "model": model,
        "system_instruction": talimat(tanim),
        "input": [
            {"type": "text", "text": alan_listesi_metni(tanim)},
            parca,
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


def ikinci_istek_govdesi(
    parcalar: list[tuple[ikinci_bakis.Kutu, bytes]], tanim: BelgeTanimi, model: str, dusunme: str | None,
) -> dict:
    """İmza ve kaşe kutularının parçaları tek istekte gider. İlk okumanın cevabı söylenmez."""
    girdi = []
    for sira, (kutu, jpeg) in enumerate(parcalar, start=1):
        girdi += [
            {"type": "text", "text": ikinci_bakis.kutu_metni(sira, kutu)},
            {"type": "image", "data": base64.b64encode(jpeg).decode("ascii"), "mime_type": "image/jpeg",
             "resolution": IKINCI_BAKIS_COZUNURLUGU},
        ]
    govde = {
        "model": model,
        "system_instruction": ikinci_bakis.TALIMAT,
        "input": girdi,
        "response_format": {"type": "text", "mime_type": "application/json", "schema": ikinci_bakis.semasi(tanim)},
        "store": False,
    }
    if dusunme:
        govde["generation_config"] = {"thinking_level": dusunme}
    return govde


def defter_istek_govdesi(
    parca: Belge, sayfa_sayisi: int, model: str, dusunme: str | None, cozunurluk: str | None = "high",
) -> dict:
    """Defterin bir parçası (en çok 10 sayfa). Öğrencinin adı, dosya adı ve beklenen günler gönderilmez."""
    belge = {"type": "document", "data": base64.b64encode(parca.icerik).decode("ascii"),
             "mime_type": "application/pdf"}
    seviye = belge_cozunurlugu(cozunurluk, "document")
    if seviye:
        belge["resolution"] = seviye
    govde = {
        "model": model,
        "system_instruction": defter.TALIMAT,
        "input": [{"type": "text", "text": defter.parca_metni(sayfa_sayisi)}, belge],
        "response_format": {"type": "text", "mime_type": "application/json", "schema": defter.SEMA},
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
        cozunurluk: str | None = "high",
    ):
        if not anahtar:
            raise OkumaHatasi(
                "STAJ_GEMINI_KEY boş. Anahtarı .env dosyasına yazın (bkz. .env.example)."
            )
        self.model = model
        self.dusunme = dusunme or None
        self.cozunurluk = cozunurluk or None
        belge_cozunurlugu(self.cozunurluk, "image")      # geçersiz değer baştan yakalansın
        self._anahtar = anahtar
        self._istemci = istemci or httpx.Client(timeout=zaman_asimi)
        self._uyu = uyu

    def __repr__(self) -> str:  # anahtar hiçbir yerde görünmesin
        return f"GeminiOkuyucu(model={self.model!r})"

    def oku(self, belge: Belge, tanim: BelgeTanimi) -> OkumaSonucu:
        govde = istek_govdesi(belge, tanim, self.model, self.dusunme, self.cozunurluk)
        return self._sor(govde, lambda veri: cevabi_dogrula(veri, tanim))

    def isaretlere_bak(self, belge: Belge, tanim: BelgeTanimi) -> OkumaSonucu:
        govde = ikinci_istek_govdesi(ikinci_bakis.parcalar(belge, tanim), tanim, self.model, self.dusunme)
        return self._sor(govde, lambda veri: ikinci_bakis.cevabi_dogrula(veri, tanim))

    def defter_oku(self, belge: Belge) -> OkumaSonucu:
        def sor(parca: Belge, adet: int) -> OkumaSonucu:
            govde = defter_istek_govdesi(parca, adet, self.model, self.dusunme, self.cozunurluk)
            return self._sor(govde, lambda veri: defter.cevabi_dogrula(veri, adet))
        return defter.parcalari_oku(belge, sor)

    def _sor(self, govde: dict, dogrula: Callable[[object], list[str]]) -> OkumaSonucu:
        """İsteği gönderir (gerekirse bekleyip yeniden dener), cevabı doğrular."""
        basliklar = {"x-goog-api-key": self._anahtar, "Content-Type": "application/json"}

        deneme = 0
        baslangic = time.monotonic()
        while True:
            deneme += 1
            son_deneme = deneme > EN_COK_YENIDEN_DENEME
            try:
                yanit = self._istemci.post(ADRES, json=govde, headers=basliklar)
            except (httpx.TimeoutException, httpx.TransportError) as e:
                # Zaman aşımı ya da bağlantı kopması: servis sorunu, belge sorunu değil.
                # İstisna metni isteği (ve başlıkları) içermez; yalnızca türünü yazıyoruz.
                if son_deneme:
                    raise ServisHatasi(
                        f"Gemini'ye ulaşılamadı ({type(e).__name__}), "
                        f"{EN_COK_YENIDEN_DENEME} yeniden denemede de sürdü."
                    ) from None
                self._uyu(SUNUCU_BEKLEMELERI[deneme - 1])
                continue

            if yanit.status_code == 200:
                break

            kod, mesaj = _hata_kodu(yanit)
            if yanit.status_code == 429:
                if kod == GUNLUK_KOTA_KODU or "daily" in mesaj.lower() or "per day" in mesaj.lower():
                    raise GunlukSinirDoldu(f"Gemini günlük kotası doldu ({kod}): {mesaj}")
                if son_deneme:
                    raise OkumaHatasi(
                        f"429 hatası {EN_COK_YENIDEN_DENEME} yeniden denemede de sürdü ({kod}). "
                        "Dakikalık sınır aşılıyor olabilir ya da günlük kota dolmuş olabilir."
                    )
                self._uyu(self._bekleme(yanit, BEKLEMELER[deneme - 1]))
                continue
            if yanit.status_code in SUNUCU_HATALARI:
                if son_deneme:
                    raise ServisHatasi(
                        f"Gemini {yanit.status_code} döndü ({kod}), "
                        f"{EN_COK_YENIDEN_DENEME} yeniden denemede de sürdü: {mesaj}"
                    )
                self._uyu(self._bekleme(yanit, SUNUCU_BEKLEMELERI[deneme - 1]))
                continue
            raise OkumaHatasi(f"Gemini {yanit.status_code} döndü ({kod}): {mesaj}")

        sure = time.monotonic() - baslangic
        ham = yanit.json()
        metin = cevap_metni(ham)
        try:
            veri = json.loads(metin)
        except ValueError:
            raise OkumaHatasi(f"Cevap JSON değil: {metin[:200]}") from None
        sorunlar = dogrula(veri)
        if sorunlar:
            raise OkumaHatasi("Cevap şemaya uymuyor: " + "; ".join(sorunlar[:5]))

        kullanim = ham.get("usage") or {}
        goruntu = sum(
            int(m.get("tokens") or 0)
            for m in kullanim.get("input_tokens_by_modality") or []
            if isinstance(m, dict) and m.get("modality") == "image"
        )
        return OkumaSonucu(
            veri=veri,
            saglayici=self.saglayici,
            model=self.model,
            sure_sn=sure,
            giris_token=int(kullanim.get("total_input_tokens") or 0),
            cikis_token=int(kullanim.get("total_output_tokens") or 0),
            dusunme_token=int(kullanim.get("total_thought_tokens") or 0),
            goruntu_token=goruntu,
            deneme_sayisi=deneme,
            ham_cevap=ham,
        )

    @staticmethod
    def _bekleme(yanit: httpx.Response, varsayilan: float) -> float:
        """Sunucu Retry-After verdiyse ona uyulur, yoksa artan bekleme kullanılır."""
        try:
            return max(1.0, float(yanit.headers.get("retry-after", "")))
        except ValueError:
            return varsayilan
