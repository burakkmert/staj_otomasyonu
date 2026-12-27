"""Tarayıcıdan Vercel Blob'a doğrudan yükleme için kısa ömürlü izin (fiş).

Vercel'de istek gövdesi en çok 4,5 MB olabildiği için büyük belgeler (10 MB, defter 50 MB) arka uçtan geçmez:
1. Ön yüz POST /api/yukleme/hazirla ile izin ister. Arka uç oturumu ve iş kurallarını (bu öğrenci bu belgeyi
   şimdi yükleyebilir mi) denetler, rastgele bir geçici ad ("gelen/…") ve imzalı bir fiş verir.
2. Ön yüz dosyayı @vercel/blob/client ile yükler. Kütüphane yükleme jetonunu POST /api/yukleme/jeton'dan
   ister; arka uç jetonu yalnızca oturumdaki kullanıcının geçerli fişi için, fişteki adla, fişteki boyut
   sınırıyla ve izin verilen dosya türleriyle üretir (istemci_jetonu).
3. Ön yüz POST /api/yukleme/tamamla ile fişi geri gönderir. Arka uç dosyayı Blob'dan okur, bugünkü
   denetimlerden geçirir (tür imzası, boyut, form kimliği), kalıcı adıyla saklar, geçici dosyayı siler.

Fiş: base64url(JSON) + "." + HMAC-SHA256 (onaltılık). Anahtar JWT_GIZLI_ANAHTAR'dan türetilir. Fiş içinde kişisel bilgi yoktur (kullanıcı numarası,
başvuru numarası, belge türü, sınır, bitiş zamanı).
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import time
from dataclasses import dataclass

from app.yapilandirma import yapilandirma

GELEN_KLASORU = "gelen"
# Yükleme bitince "tamamla" için fişin bitiş zamanından sonra tanınan ek süre (büyük dosya yavaş yüklenebilir)
TAMAMLAMA_PAYI_SN = 30 * 60


class FisHatasi(Exception):
    pass


@dataclass(frozen=True)
class Fis:
    yol: str
    kullanici_id: int
    hedef: str
    basvuru_id: int | None
    tur: str | None
    en_cok_bayt: int
    bitis: int

    def sozluk(self) -> dict:
        return {"y": self.yol, "k": self.kullanici_id, "h": self.hedef, "b": self.basvuru_id, "t": self.tur,
                "m": self.en_cok_bayt, "s": self.bitis}


def _anahtar() -> bytes:
    gizli = yapilandirma().jwt_gizli_anahtar
    return hashlib.sha256(f"yukleme-izni:{gizli}".encode()).digest()


def _b64(veri: bytes) -> str:
    return base64.urlsafe_b64encode(veri).rstrip(b"=").decode()


def _imza(govde: str) -> str:
    return hmac.new(_anahtar(), govde.encode(), hashlib.sha256).hexdigest()


def gecici_ad() -> str:
    return f"{GELEN_KLASORU}/{secrets.token_hex(16)}"


def olustur(kullanici_id: int, hedef: str, basvuru_id: int | None, tur: str | None, en_cok_bayt: int,
            simdi: float | None = None) -> tuple[Fis, str]:
    simdi = time.time() if simdi is None else simdi
    fis = Fis(gecici_ad(), kullanici_id, hedef, basvuru_id, tur, en_cok_bayt,
              int(simdi) + yapilandirma().yukleme_izni_dk * 60)
    govde = _b64(json.dumps(fis.sozluk(), separators=(",", ":")).encode())
    return fis, f"{govde}.{_imza(govde)}"


def coz(metin: str, kullanici_id: int, simdi: float | None = None, pay_sn: int = TAMAMLAMA_PAYI_SN) -> Fis:
    """İmzayı, bitiş zamanını (pay_sn ek süreyle) ve fişin bu kullanıcıya verildiğini denetler."""
    simdi = time.time() if simdi is None else simdi
    try:
        govde, imza = metin.split(".", 1)
    except (AttributeError, ValueError):
        raise FisHatasi("Yükleme izni geçersiz.") from None
    if not hmac.compare_digest(imza, _imza(govde)):
        raise FisHatasi("Yükleme izni geçersiz.")
    try:
        v = json.loads(base64.urlsafe_b64decode(govde + "=" * (-len(govde) % 4)))
        fis = Fis(str(v["y"]), int(v["k"]), str(v["h"]), v.get("b"), v.get("t"), int(v["m"]), int(v["s"]))
    except (ValueError, KeyError, TypeError):
        raise FisHatasi("Yükleme izni geçersiz.") from None
    if fis.kullanici_id != kullanici_id:
        raise FisHatasi("Yükleme izni bu hesaba verilmemiş.")
    if simdi > fis.bitis + pay_sn:
        raise FisHatasi("Yükleme izninin süresi doldu; dosyayı yeniden seçin.")
    if not fis.yol.startswith(GELEN_KLASORU + "/") or "/" in fis.yol[len(GELEN_KLASORU) + 1:]:
        raise FisHatasi("Yükleme izni geçersiz.")
    return fis


# --- Blob istemci yükleme jetonu ----------------------------------------------------------------------
# Python SDK'da istemci jetonu üreten işlev yok. Jeton @vercel/blob'un generateClientTokenFromReadWriteToken
# işleviyle aynı biçimde üretilir: "vercel_blob_client_<depo>_" + base64("<imza>.<yük>"); yük base64(JSON),
# imza yükün BLOB_READ_WRITE_TOKEN ile HMAC-SHA256'sı (onaltılık). Biçim frontend/testler/blob_jeton.test.ts
# ile kütüphanenin kendisine karşı denetlenir; @vercel/blob yükseltilince o test yeniden çalıştırılmalı.

TURLER: dict[str, list[str]] = {
    "belge": ["application/pdf", "image/jpeg", "image/png"],
    "sicil": ["application/pdf", "image/jpeg", "image/png"],
    "kaynak": [
        "application/pdf",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "text/plain",
        "text/markdown",
        "application/octet-stream",
    ],
}
JETON_EN_COK_SN = 60 * 60


class JetonHatasi(Exception):
    """Sunucu ayarı eksik (Blob deposu bağlı değil)."""


def istemci_jetonu(okuma_yazma: str, yol: str, turler: list[str], en_cok_bayt: int, gecerlilik_ms: int) -> str:
    parcalar = okuma_yazma.split("_")
    if len(parcalar) < 5 or not okuma_yazma.startswith("vercel_blob_rw_") or not parcalar[3]:
        raise JetonHatasi("BLOB_READ_WRITE_TOKEN yok ya da biçimi tanınmadı.")
    # Alanların sırası kütüphanedekiyle aynı (test için; Blob yalnız imzayı denetler)
    yuk = json.dumps({"allowedContentTypes": turler, "maximumSizeInBytes": en_cok_bayt,
                      "addRandomSuffix": False, "allowOverwrite": False, "validUntil": gecerlilik_ms,
                      "pathname": yol}, separators=(",", ":"), ensure_ascii=False)
    yuk64 = base64.b64encode(yuk.encode()).decode()
    imza = hmac.new(okuma_yazma.encode(), yuk64.encode(), hashlib.sha256).hexdigest()
    return f"vercel_blob_client_{parcalar[3]}_" + base64.b64encode(f"{imza}.{yuk64}".encode()).decode()


def fis_icin_jeton(fis: Fis, okuma_yazma: str, simdi: float | None = None) -> str:
    simdi = time.time() if simdi is None else simdi
    gecerlilik = min(fis.bitis, int(simdi) + JETON_EN_COK_SN) * 1000
    return istemci_jetonu(okuma_yazma, fis.yol, TURLER[fis.hedef], fis.en_cok_bayt, gecerlilik)
