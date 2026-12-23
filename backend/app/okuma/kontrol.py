"""Okuma sonucunun güvenilirlik kontrolü. Sağlayıcıdan bağımsızdır, kararı kod verir.

Modelin "emin" demesine tek başına güvenilmez (güncel_ayarlar 9. bölüm).

Belge kontrolü: şunlardan biri varsa belge "okunamadı" sayılır:
  - model belge_okunuyor "hayir" dedi,
  - doküman no okunamadı ya da emin değil,
  - alanların eşikten (varsayılan %20) fazlası okunamadı ya da emin değil.
  O zaman okunan hiçbir değer kullanılmaz, EK-3'e geçmez, öğrenciden net bir dosya istenir.
  Doküman no net okunmuş ama tanınmıyorsa bu "okunamadı" değildir; 1 numaralı kontroldür.

Kaşe kontrolü: model kaşe "var" dediği halde kaşede okunan metin boşsa ya da firma adıyla
  uyuşmuyorsa kod bunu "emin değil" sayar; karar hocaya düşer.

Alan kontrolü: emin değil ya da okunamadı denen alan EK-3'te boş ve sarı gelir, öğrenci yazar.
  Modelin okuduğu değer ayrıca saklanır, hoca görür. Biçimi tutmayan değer (SGK no 26 hane
  değil; TC, IBAN ya da vergi no kontrolü geçmiyor) model "evet" dese bile emin değil sayılır.
  E-posta alanına yanındaki telefon da yazıldıysa yalnızca adres alınır; ayıklanamazsa emin değil.

İmza ve kaşe: ilk okuma ile ikinci bakış (app.okuma.ikinci_bakis) uyuşmazsa "emin değil".
"""

from dataclasses import dataclass, field

from app.dogrulama import BICIM_KONTROLLERI
from app.ek1_bicim import eposta_ayikla
from app.metin import kase_firmayla_uyusuyor
from app.okuma.alanlar import BelgeTanimi, kaseler

VARSAYILAN_ESIK_YUZDE = 20
EPOSTA_ALANLARI = {"eposta", "isyeri_eposta", "yetkili_eposta"}

# Alanın neden emin değil sayıldığı
OKUNAMADI = "okunamadi"
MODEL_EMIN_DEGIL = "model_emin_degil"
BICIM_TUTMUYOR = "bicim_tutmuyor"

OGRENCIYE_MESAJ = (
    "Yüklediğiniz {belge} okunamadı. Lütfen belgenin tamamının göründüğü, net ve düz "
    "bir tarama ya da PDF yükleyin."
)


@dataclass
class AlanSonucu:
    anahtar: str
    model_durumu: str           # dolu / bos / okunamadi
    model_degeri: str | None    # her zaman saklanır, hoca görür
    model_emin: bool
    neden: str | None = None    # emin değilse neden: okunamadi / model_emin_degil / bicim_tutmuyor
    ayiklanan: str | None = None    # e-posta alanında fazladan yazı varsa yalnızca adres

    @property
    def emin(self) -> bool:
        return self.neden is None

    @property
    def deger(self) -> str | None:
        """Kontrollerde kullanılacak değer."""
        return self.ayiklanan or self.model_degeri

    @property
    def sari(self) -> bool:
        """EK-3'te sarı ve boş gelir; öğrenci kendisi yazar."""
        return not self.emin

    @property
    def ek3_degeri(self) -> str | None:
        """EK-3'e geçecek değer: yalnızca emin olunan dolu alanlar."""
        return self.deger if self.emin and self.model_durumu == "dolu" else None


@dataclass
class BelgeKontrolu:
    belge: str
    okunuyor: bool
    nedenler: list[str] = field(default_factory=list)
    belirsiz_alan: int = 0
    toplam_alan: int = 0
    esik_yuzde: float = VARSAYILAN_ESIK_YUZDE
    # Belge okunamadıysa boştur: okunan hiçbir değer kullanılmaz.
    alanlar: list[AlanSonucu] = field(default_factory=list)

    @property
    def belirsiz_oran(self) -> float:
        return 100 * self.belirsiz_alan / self.toplam_alan if self.toplam_alan else 0.0

    @property
    def ogrenciye_mesaj(self) -> str | None:
        return None if self.okunuyor else OGRENCIYE_MESAJ.format(belge=self.belge)


# Şema genişlemeden önce kaydedilmiş okumalarda yeni alanlar yoktur; sorulmamış alan boş sayılır.
SORULMAMIS = {"durum": "bos", "deger": None, "emin": "evet"}


def alan_cevabi(veri: dict, anahtar: str) -> dict:
    return (veri.get("alanlar") or {}).get(anahtar) or SORULMAMIS


def alani_degerlendir(anahtar: str, okunan: dict) -> AlanSonucu:
    durum = okunan.get("durum")
    deger = okunan.get("deger")
    model_emin = okunan.get("emin") == "evet"
    sonuc = AlanSonucu(anahtar, durum, deger, model_emin)

    if durum == OKUNAMADI:
        sonuc.neden = OKUNAMADI
    elif not model_emin:
        sonuc.neden = MODEL_EMIN_DEGIL
    elif durum == "dolu" and anahtar in BICIM_KONTROLLERI and not BICIM_KONTROLLERI[anahtar](deger or ""):
        sonuc.neden = BICIM_TUTMUYOR
    elif durum == "dolu" and anahtar in EPOSTA_ALANLARI:
        adres = eposta_ayikla(deger)
        if adres is None:
            sonuc.neden = BICIM_TUTMUYOR
        elif adres != deger:
            sonuc.ayiklanan = adres
    return sonuc


def dogrulama_mi(veri: dict) -> bool:
    """Okuma, sistemde girilen bilgilerle doğrulama mı (yeni akış)?"""
    return isinstance(veri, dict) and isinstance(veri.get("dogrulama"), dict)


def belge_kontrolu(veri: dict, tanim: BelgeTanimi, esik_yuzde: float = VARSAYILAN_ESIK_YUZDE) -> BelgeKontrolu:
    """Doğrulamada (veri["dogrulama"]) okunan alanlar başlık kutusu ve onay tarihidir; doğrulanan
    alanlardan "emin_degil" denenler de belirsiz sayılır."""
    if dogrulama_mi(veri):
        okunan = {a.anahtar for a in tanim.alanlar} & set(veri.get("alanlar") or {})
        alanlar = [alani_degerlendir(a.anahtar, alan_cevabi(veri, a.anahtar)) for a in tanim.alanlar
                   if a.anahtar in okunan]
        dogrulanan = [d for k, d in veri["dogrulama"].items() if k not in okunan]
        belirsiz = sum(not a.emin for a in alanlar) + sum(
            not isinstance(d, dict) or d.get("ayni") == "emin_degil" for d in dogrulanan)
        toplam = len(alanlar) + len(dogrulanan)
    else:
        alanlar = [alani_degerlendir(a.anahtar, alan_cevabi(veri, a.anahtar)) for a in tanim.alanlar]
        belirsiz = sum(not a.emin for a in alanlar)
        toplam = len(alanlar)
    kontrol = BelgeKontrolu(
        belge=tanim.belge,
        okunuyor=True,
        belirsiz_alan=belirsiz,
        toplam_alan=toplam,
        esik_yuzde=esik_yuzde,
    )

    if veri.get("belge_okunuyor") != "evet":
        kontrol.nedenler.append("Model belgenin okunmadığını söyledi.")
    # Sicil fişinde doküman no yoktur; orada bu koşul aranmaz
    dokuman_no = next((a for a in alanlar if a.anahtar == "dokuman_no"), None)
    if dokuman_no is not None and (dokuman_no.model_durumu != "dolu" or not dokuman_no.emin):
        kontrol.nedenler.append("Doküman no okunamadı ya da emin değil.")
    if kontrol.belirsiz_oran > esik_yuzde:
        kontrol.nedenler.append(
            f"Alanların %{kontrol.belirsiz_oran:.0f}'i okunamadı ya da emin değil (eşik %{esik_yuzde:g})."
        )

    if kontrol.nedenler:
        kontrol.okunuyor = False
    else:
        kontrol.alanlar = alanlar
    return kontrol


# Firma adının okunduğu alan, belge türüne göre
FIRMA_ADI_ALANI = {"EK-1": "isyeri_adi", "EK-1A": "isyeri_adi", "EK-2": "firma_adi", "SICIL": "isletme_adi"}


def isaret_degerlendir(anahtar: str, veri: dict, tanim: BelgeTanimi, firma_adi: str | None = None) -> str:
    """İşaretin kod kontrolünden sonraki değeri: var / yok / emin_degil.

    İkinci bakış yapıldıysa iki cevap aynı olmalı; değilse "emin_degil".

    firma_adi verilmezse belgede okunan firma adı kullanılır.
    """
    deger = (veri.get("isaretler") or {}).get(anahtar, "emin_degil")
    ikinci = ((veri.get("ikinci_bakis") or {}).get("isaretler") or {}).get(anahtar)
    if ikinci is not None and ikinci != deger:
        return "emin_degil"
    if deger != "var" or anahtar not in kaseler(tanim):
        return deger
    if firma_adi is None:
        alan = (veri.get("alanlar") or {}).get(FIRMA_ADI_ALANI.get(tanim.belge, ""), {})
        firma_adi = alan.get("deger")
    metin = (veri.get("kase_metinleri") or {}).get(anahtar)
    return deger if kase_firmayla_uyusuyor(metin, firma_adi) else "emin_degil"
