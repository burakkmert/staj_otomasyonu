"""Okuma sonucunu beklenen.json ile karşılaştırır.

Tarih, telefon, IBAN, tutar ve boşluk farkları biçim farkıdır; hata sayılmaz.
08 numaralı bulanık formda "okunamadi" demek doğrudur; yalnızca emin olarak verilen
yanlış değer hatadır.
"""

import re
from dataclasses import dataclass, field
from datetime import date

from app.okuma.alanlar import BelgeTanimi

DOGRU, YANLIS, OKUNAMADI = "dogru", "yanlis", "okunamadi"

# --- Biçim düzeltmeleri ----------------------------------------------------------


def _bosluksuz(metin: str) -> str:
    return re.sub(r"\s+", "", metin)


def _tek_bosluk(metin: str) -> str:
    return re.sub(r"\s+", " ", metin).strip()


def tarih_coz(metin: str) -> date | None:
    metin = metin.strip()
    m = re.fullmatch(r"(\d{4})-(\d{1,2})-(\d{1,2})", metin)
    if m:
        y, a, g = map(int, m.groups())
    else:
        m = re.fullmatch(r"(\d{1,2})\s*[./-]\s*(\d{1,2})\s*[./-]\s*(\d{4})", metin)
        if not m:
            return None
        g, a, y = map(int, m.groups())
    try:
        return date(y, a, g)
    except ValueError:
        return None


def telefon_coz(metin: str) -> str:
    rakamlar = re.sub(r"\D", "", metin)
    if len(rakamlar) == 12 and rakamlar.startswith("90"):
        rakamlar = "0" + rakamlar[2:]
    if len(rakamlar) == 10:
        rakamlar = "0" + rakamlar
    return rakamlar


def iban_coz(metin: str) -> str:
    return _bosluksuz(metin).upper()


def tutar_coz(metin: str) -> float | None:
    """'15.000,00 TL' ve '15000.00' aynı tutardır."""
    sayi = re.sub(r"[^\d.,]", "", metin)
    if not sayi:
        return None
    if "." in sayi and "," in sayi:
        ondalik = "," if sayi.rfind(",") > sayi.rfind(".") else "."
        sayi = sayi.replace("." if ondalik == "," else ",", "").replace(ondalik, ".")
    elif "," in sayi or "." in sayi:
        ayrac = "," if "," in sayi else "."
        son_grup = sayi.rsplit(ayrac, 1)[1]
        if sayi.count(ayrac) == 1 and len(son_grup) <= 2:
            sayi = sayi.replace(ayrac, ".")      # ondalık ayracı
        else:
            sayi = sayi.replace(ayrac, "")       # binlik ayracı
    try:
        return float(sayi)
    except ValueError:
        return None


def degerler_ayni(beklenen: str, okunan: str, tur: str) -> tuple[bool, bool]:
    """(aynı mı, biçim farkı var mı) döndürür."""
    if beklenen == okunan or _tek_bosluk(beklenen) == _tek_bosluk(okunan):
        return True, beklenen != okunan
    if _bosluksuz(beklenen) == _bosluksuz(okunan):
        return True, True
    if tur == "tarih":
        b, o = tarih_coz(beklenen), tarih_coz(okunan)
        return (b is not None and b == o), True
    if tur == "telefon":
        b, o = telefon_coz(beklenen), telefon_coz(okunan)
        return (bool(b) and b == o), True
    if tur == "iban":
        return iban_coz(beklenen) == iban_coz(okunan), True
    if tur == "tutar":
        b, o = tutar_coz(beklenen), tutar_coz(okunan)
        return (b is not None and b == o), True
    return False, False


# --- Karşılaştırma ---------------------------------------------------------------


@dataclass
class Kalem:
    anahtar: str
    tur: str                  # "alan" ya da "isaret"
    beklenen: str | None
    okunan: str | None
    beklenen_durum: str
    okunan_durum: str
    emin: bool
    sonuc: str                # dogru / yanlis / okunamadi
    bicim_farki: bool = False

    @property
    def emin_ama_yanlis(self) -> bool:
        return self.sonuc == YANLIS and self.emin


@dataclass
class FormSonucu:
    dosya: str
    belge: str
    bulanik: bool
    kalemler: list[Kalem] = field(default_factory=list)
    hata: str | None = None
    sure_sn: float = 0.0
    giris_token: int = 0
    cikis_token: int = 0
    dusunme_token: int = 0
    deneme_sayisi: int = 0

    def say(self, sonuc: str) -> int:
        return sum(k.sonuc == sonuc for k in self.kalemler)

    @property
    def emin_ama_yanlis(self) -> int:
        return sum(k.emin_ama_yanlis for k in self.kalemler)

    @property
    def bicim_farki(self) -> int:
        return sum(k.bicim_farki and k.sonuc == DOGRU for k in self.kalemler)

    @property
    def hata_sayisi(self) -> int:
        """Bulanık formda yalnızca emin olarak verilen yanlışlar; diğerlerinde bütün yanlışlar."""
        return self.emin_ama_yanlis if self.bulanik else self.say(YANLIS)


def bulanik_mi(form: dict) -> bool:
    return 3 in form.get("basarisiz_olmasi_gereken_kontroller", [])


def _beklenen_alanlar(form: dict, tanim: BelgeTanimi) -> dict[str, dict]:
    alanlar = dict(form.get("alanlar", {}))
    for ust in ("dokuman_no", "revizyon_no", "revizyon_tarihi"):
        if ust in form and ust not in alanlar:
            alanlar[ust] = {"durum": "dolu", "deger": form[ust]}
    return alanlar


def _beklenen_isaret(deger: str) -> str:
    # beklenen.json'da komisyon_onayi "bos" yazılı: imza yok demektir.
    return "yok" if deger == "bos" else deger


def karsilastir(form: dict, okunan: dict, tanim: BelgeTanimi) -> FormSonucu:
    sonuc = FormSonucu(dosya=form["dosya"], belge=form["belge"], bulanik=bulanik_mi(form))
    beklenenler = _beklenen_alanlar(form, tanim)

    for alan in tanim.alanlar:
        if alan.anahtar not in beklenenler:
            continue
        b = beklenenler[alan.anahtar]
        o = okunan["alanlar"][alan.anahtar]
        emin = o["emin"] == "evet"
        b_deger = None if b.get("deger") is None else str(b["deger"])
        kalem = Kalem(alan.anahtar, "alan", b_deger, o["deger"], b["durum"], o["durum"], emin, YANLIS)

        if o["durum"] == "okunamadi":
            kalem.sonuc = OKUNAMADI
        elif b["durum"] == "bos":
            kalem.sonuc = DOGRU if o["durum"] == "bos" else YANLIS
        elif o["durum"] == "bos" or o["deger"] is None:
            kalem.sonuc = YANLIS
        else:
            ayni, bicim = degerler_ayni(b_deger or "", o["deger"], alan.tur)
            kalem.sonuc = DOGRU if ayni else YANLIS
            kalem.bicim_farki = ayni and bicim
        sonuc.kalemler.append(kalem)

    for isaret in tanim.isaretler:
        b_ham = form.get(isaret.anahtar)
        if b_ham is None:
            continue
        b = _beklenen_isaret(b_ham)
        o = okunan["isaretler"][isaret.anahtar]
        if o == "emin_degil":
            durum = OKUNAMADI
        else:
            durum = DOGRU if o == b else YANLIS
        sonuc.kalemler.append(
            Kalem(isaret.anahtar, "isaret", b, o, b, o, o != "emin_degil", durum)
        )
    return sonuc
