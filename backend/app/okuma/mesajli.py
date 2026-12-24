"""Mesaj tabanlı sağlayıcıların (Anthropic, OpenRouter) ortak okuyucusu.

Gemini okuyucusuyla aynı talimatı (okuma ya da doğrulama), alan listesini, JSON şemasını ve doğrulamayı kullanır; yalnızca
isteğin ve cevabın biçimi sağlayıcıya göre değişir (alt sınıflar). Gönderilen: talimat, alan listesi
ve belgenin kendisi. Dosya adı, beklenen.json ve BENI_OKU.md gönderilmez.

Yeniden deneme kuralları Gemini'yle aynı: 429'da artan bekleme (Retry-After varsa ona uyulur),
500/502/503/504 ve zaman aşımında servis hatası, günlük kota mesajında GunlukSinirDoldu.
"""

import json
import time
from collections.abc import Callable
from dataclasses import dataclass

import httpx

from app.okuma import defter, ikinci_bakis
from app.okuma.alanlar import BelgeTanimi
from app.okuma.sema import alan_listesi_metni, cevabi_dogrula, json_semasi, talimat
from app.okuma.temel import Belge, GunlukSinirDoldu, OkumaHatasi, OkumaSonucu, ServisHatasi

EN_COK_YENIDEN_DENEME = 3
BEKLEMELER = (20.0, 40.0, 60.0)
SUNUCU_HATALARI = {500, 502, 503, 504, 529}
SUNUCU_BEKLEMELERI = (5.0, 15.0, 30.0)


@dataclass
class Parca:
    """İsteğin bir parçası: metin ya da belge (PDF veya görüntü)."""

    metin: str | None = None
    icerik: bytes | None = None
    mime_turu: str | None = None


@dataclass
class Kullanim:
    giris: int = 0
    cikis: int = 0
    dusunme: int = 0


class MesajliOkuyucu:
    saglayici = ""
    adres = ""
    anahtar_degiskeni = ""
    # Yeniden deneme sayısı ve zaman aşımında yeniden denenip denenmeyeceği (yerel modelde uzun
    # süren bir okuma hemen yinelenmez; belge "okuma bekliyor"a geçer, zamanlayıcı sonra dener).
    en_cok_yeniden_deneme = EN_COK_YENIDEN_DENEME
    zaman_asiminda_yeniden_dene = True

    def __init__(self, anahtar: str, model: str, istemci: httpx.Client | None = None,
                 uyu: Callable[[float], None] = time.sleep, zaman_asimi: float = 180.0):
        if not anahtar:
            raise OkumaHatasi(f"{self.anahtar_degiskeni} boş. Anahtarı .env dosyasına yazın (bkz. .env.example).")
        if not model:
            raise OkumaHatasi("OKUMA_MODELI boş. Model adını .env dosyasına yazın.")
        self.model = model
        self._anahtar = anahtar
        self._istemci = istemci or httpx.Client(timeout=zaman_asimi)
        self._uyu = uyu

    def __repr__(self) -> str:  # anahtar hiçbir yerde görünmesin
        return f"{type(self).__name__}(model={self.model!r})"

    # --- alt sınıfların yazdığı kısımlar ---

    def _basliklar(self) -> dict:
        raise NotImplementedError

    def _govde(self, sistem: str, parcalar: list[Parca], sema: dict) -> dict:
        raise NotImplementedError

    def _cevap(self, ham: dict) -> tuple[object, Kullanim]:
        """Cevaptan JSON verisini ve kullanımı çıkarır."""
        raise NotImplementedError

    def _hata_denetle(self, durum: int, mesaj: str) -> None:
        """Sağlayıcıya özgü hata durumları (ör. yerel modelin indirilmemiş olması). Varsayılan: yok."""

    # --- okuma ---

    def oku(self, belge: Belge, tanim: BelgeTanimi) -> OkumaSonucu:
        parcalar = [Parca(metin=alan_listesi_metni(tanim)), Parca(icerik=belge.icerik, mime_turu=belge.mime_turu)]
        return self._sor(talimat(tanim), parcalar, json_semasi(tanim), lambda veri: cevabi_dogrula(veri, tanim))

    def isaretlere_bak(self, belge: Belge, tanim: BelgeTanimi) -> OkumaSonucu:
        parcalar = []
        for sira, (kutu, jpeg) in enumerate(ikinci_bakis.parcalar(belge, tanim), start=1):
            parcalar += [Parca(metin=ikinci_bakis.kutu_metni(sira, kutu)), Parca(icerik=jpeg, mime_turu="image/jpeg")]
        return self._sor(ikinci_bakis.TALIMAT, parcalar, ikinci_bakis.semasi(tanim),
                         lambda veri: ikinci_bakis.cevabi_dogrula(veri, tanim))

    def defter_oku(self, belge: Belge) -> OkumaSonucu:
        def sor(parca: Belge, adet: int) -> OkumaSonucu:
            parcalar = [Parca(metin=defter.parca_metni(adet)), Parca(icerik=parca.icerik, mime_turu="application/pdf")]
            return self._sor(defter.TALIMAT, parcalar, defter.SEMA, lambda veri: defter.cevabi_dogrula(veri, adet))
        return defter.parcalari_oku(belge, sor)

    def _sor(self, sistem: str, parcalar: list[Parca], sema: dict,
             dogrula: Callable[[object], list[str]]) -> OkumaSonucu:
        govde = self._govde(sistem, parcalar, sema)
        deneme, baslangic = 0, time.monotonic()
        en_cok = self.en_cok_yeniden_deneme
        while True:
            deneme += 1
            son_deneme = deneme > en_cok
            try:
                yanit = self._istemci.post(self.adres, json=govde, headers=self._basliklar())
            except httpx.TimeoutException as e:
                if son_deneme or not self.zaman_asiminda_yeniden_dene:
                    raise ServisHatasi(f"{self.saglayici} servisi zamanında cevap vermedi ({type(e).__name__}); "
                                       "belge daha sonra yeniden okunacak.") from None
                self._uyu(SUNUCU_BEKLEMELERI[deneme - 1])
                continue
            except httpx.TransportError as e:
                if son_deneme:
                    raise ServisHatasi(f"{self.saglayici} servisine ulaşılamadı ({type(e).__name__}), "
                                       f"{en_cok} yeniden denemede de sürdü.") from None
                self._uyu(SUNUCU_BEKLEMELERI[deneme - 1])
                continue
            if yanit.status_code == 200:
                break
            mesaj = _hata_mesaji(yanit)
            self._hata_denetle(yanit.status_code, mesaj)
            if yanit.status_code == 429:
                if "daily" in mesaj.lower() or "per day" in mesaj.lower():
                    raise GunlukSinirDoldu(f"{self.saglayici} günlük kotası doldu: {mesaj}")
                if son_deneme:
                    raise OkumaHatasi(f"429 hatası {en_cok} yeniden denemede de sürdü: {mesaj}")
                self._uyu(_bekleme(yanit, BEKLEMELER[deneme - 1]))
                continue
            if yanit.status_code in SUNUCU_HATALARI:
                if son_deneme:
                    raise ServisHatasi(f"{self.saglayici} {yanit.status_code} döndü, "
                                       f"{en_cok} yeniden denemede de sürdü: {mesaj}")
                self._uyu(_bekleme(yanit, SUNUCU_BEKLEMELERI[deneme - 1]))
                continue
            raise OkumaHatasi(f"{self.saglayici} {yanit.status_code} döndü: {mesaj}")

        sure = time.monotonic() - baslangic
        ham = yanit.json()
        veri, kullanim = self._cevap(ham)
        sorunlar = dogrula(veri)
        if sorunlar:
            raise OkumaHatasi("Cevap şemaya uymuyor: " + "; ".join(sorunlar[:5]))
        return OkumaSonucu(veri=veri, saglayici=self.saglayici, model=self.model, sure_sn=sure,
                           giris_token=kullanim.giris, cikis_token=kullanim.cikis, dusunme_token=kullanim.dusunme,
                           deneme_sayisi=deneme, ham_cevap=ham)


def json_coz(metin: str) -> object:
    try:
        return json.loads(metin)
    except ValueError:
        raise OkumaHatasi(f"Cevap JSON değil: {metin[:200]}") from None


def _hata_mesaji(yanit: httpx.Response) -> str:
    try:
        hata = yanit.json().get("error", {})
    except ValueError:
        return yanit.text[:300]
    if isinstance(hata, dict):
        return str(hata.get("message", ""))[:300]
    return str(hata)[:300]


def _bekleme(yanit: httpx.Response, varsayilan: float) -> float:
    try:
        return max(1.0, float(yanit.headers.get("retry-after", "")))
    except ValueError:
        return varsayilan
