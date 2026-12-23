"""Okuma sonucunu beklenen.json ile karşılaştırır.

Tarih, telefon, IBAN, tutar, boşluk ve Türkçe büyük/küçük harf farkları biçim farkıdır;
hata sayılmaz.

Her formda belge kontrolü de yapılır (app.okuma.kontrol). 08 numaralı bulanık formun
"okunamadı" çıkması doğru sonuçtur; o zaman okunan değerler kullanılmaz ve hata sayılmaz.
"""

import re
from dataclasses import dataclass, field
from datetime import date

from app.metin import bolum_ayni, tr_kucuk
from app.okuma.alanlar import BelgeTanimi
from app.okuma.kontrol import VARSAYILAN_ESIK_YUZDE, alani_degerlendir, belge_kontrolu, isaret_degerlendir

DOGRU, YANLIS, OKUNAMADI = "dogru", "yanlis", "okunamadi"

# --- Biçim düzeltmeleri ----------------------------------------------------------


def _bosluksuz(metin: str) -> str:
    return re.sub(r"\s+", "", metin)


def _tek_bosluk(metin: str) -> str:
    return re.sub(r"\s+", " ", metin).strip()


def tarih_coz(metin: str | None) -> date | None:
    metin = (metin or "").strip()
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


GUNLER = ("pazartesi", "salı", "çarşamba", "perşembe", "cuma", "cumartesi")


def gunleri_coz(metin: str | None) -> frozenset[str]:
    """'Pazartesi, Salı' -> {'pazartesi', 'salı'}"""
    return frozenset(s for s in re.findall(r"\w+", tr_kucuk(metin or "")) if s in GUNLER)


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
    if tr_kucuk(_bosluksuz(beklenen)) == tr_kucuk(_bosluksuz(okunan)):
        return True, True
    eh = {"e": "E", "evet": "E", "h": "H", "hayır": "H", "hayir": "H"}
    b_eh, o_eh = eh.get(tr_kucuk(beklenen.strip())), eh.get(tr_kucuk(okunan.strip()))
    if b_eh and b_eh == o_eh:
        return True, True          # "H" ile "Hayır" aynı cevap
    if tur == "bolum" and bolum_ayni(beklenen, okunan):
        return True, True          # "Bilgisayar" ile "Bilgisayar Mühendisliği" aynı bölüm
    if tur == "tarih":
        b, o = tarih_coz(beklenen), tarih_coz(okunan)
        return (b is not None and b == o), True
    if tur == "telefon":
        b, o = telefon_coz(beklenen), telefon_coz(okunan)
        return (bool(b) and b == o), True
    if tur == "gunler":
        b, o = gunleri_coz(beklenen), gunleri_coz(okunan)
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
    emin: bool                # modelin dediği
    sonuc: str                # dogru / yanlis / okunamadi
    bicim_farki: bool = False
    kod_emin: bool | None = None   # kod kontrolünden sonra (biçim tutmuyorsa emin değil)

    @property
    def emin_ama_yanlis(self) -> bool:
        """Model emin dedi ama yanlış."""
        return self.sonuc == YANLIS and self.emin

    @property
    def kontrolden_sonra_emin_ama_yanlis(self) -> bool:
        """Kod kontrolünden sonra da emin sayılan yanlış değer: EK-3'e sarı olmadan geçerdi."""
        emin = self.emin if self.kod_emin is None else self.kod_emin
        return self.sonuc == YANLIS and emin


@dataclass
class FormSonucu:
    dosya: str
    belge: str
    bulanik: bool
    kalemler: list[Kalem] = field(default_factory=list)
    hata: str | None = None
    servis_hatasi: bool = False
    belge_okunuyor: bool | None = None       # kod belge kontrolünün sonucu
    belge_nedenleri: list[str] = field(default_factory=list)
    # İmza ve kaşeye ikinci bakış: {işaret: (beklenen, ilk okuma, ikinci bakış)}; None: yapılmadı
    ikinci_bakis: dict[str, tuple[str, str, str]] | None = None
    sure_sn: float = 0.0
    giris_token: int = 0
    cikis_token: int = 0
    dusunme_token: int = 0
    goruntu_token: int = 0
    deneme_sayisi: int = 0

    @property
    def belge_kontrolu_dogru(self) -> bool | None:
        """Bulanık form okunamadı, diğerleri okunuyor çıkmalı."""
        if self.belge_okunuyor is None:
            return None
        return self.belge_okunuyor != self.bulanik

    def say(self, sonuc: str) -> int:
        return sum(k.sonuc == sonuc for k in self.kalemler)

    @property
    def emin_ama_yanlis(self) -> int:
        return sum(k.emin_ama_yanlis for k in self.kalemler)

    @property
    def bicim_farki(self) -> int:
        return sum(k.bicim_farki and k.sonuc == DOGRU for k in self.kalemler)

    @property
    def kontrolden_sonra_emin_ama_yanlis(self) -> int:
        return sum(k.kontrolden_sonra_emin_ama_yanlis for k in self.kalemler)

    @property
    def hata_sayisi(self) -> int:
        """Bulanık form okunamadı çıktıysa hata yoktur (değerler kullanılmaz). Okunuyor çıktıysa
        kod kontrolünden sonra emin sayılan yanlışlar hatadır. Diğer formlarda bütün yanlışlar."""
        if self.bulanik:
            return 0 if self.belge_okunuyor is False else self.kontrolden_sonra_emin_ama_yanlis
        return self.say(YANLIS)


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


def karsilastir(
    form: dict, okunan: dict, tanim: BelgeTanimi, esik_yuzde: float = VARSAYILAN_ESIK_YUZDE
) -> FormSonucu:
    sonuc = FormSonucu(dosya=form["dosya"], belge=form["belge"], bulanik=bulanik_mi(form))
    kontrol = belge_kontrolu(okunan, tanim, esik_yuzde)
    sonuc.belge_okunuyor = kontrol.okunuyor
    sonuc.belge_nedenleri = kontrol.nedenler
    beklenenler = _beklenen_alanlar(form, tanim)

    for alan in tanim.alanlar:
        if alan.anahtar not in beklenenler or alan.anahtar not in okunan["alanlar"]:
            continue              # formda bilinmeyen ya da (eski bir okumada) sorulmamış alan
        b = beklenenler[alan.anahtar]
        o = okunan["alanlar"][alan.anahtar]
        emin = o["emin"] == "evet"
        b_deger = None if b.get("deger") is None else str(b["deger"])
        kalem = Kalem(alan.anahtar, "alan", b_deger, o["deger"], b["durum"], o["durum"], emin, YANLIS)
        degerlendirme = alani_degerlendir(alan.anahtar, o)
        kalem.kod_emin = degerlendirme.emin

        if o["durum"] == "okunamadi":
            kalem.sonuc = OKUNAMADI
        elif b["durum"] == "bos":
            kalem.sonuc = DOGRU if o["durum"] == "bos" else YANLIS
        elif o["durum"] == "bos" or o["deger"] is None:
            kalem.sonuc = YANLIS
        else:
            ayni, bicim = degerler_ayni(b_deger or "", degerlendirme.deger, alan.tur)
            kalem.sonuc = DOGRU if ayni else YANLIS
            kalem.bicim_farki = ayni and (bicim or degerlendirme.ayiklanan is not None)
        sonuc.kalemler.append(kalem)

    if okunan.get("ikinci_bakis"):
        sonuc.ikinci_bakis = {
            k: (_beklenen_isaret(form.get(k, "?")), okunan["isaretler"][k], ikinci)
            for k, ikinci in okunan["ikinci_bakis"]["isaretler"].items()
        }
    for isaret in tanim.isaretler:
        b_ham = form.get(isaret.anahtar)
        if b_ham is None:
            continue
        b = _beklenen_isaret(b_ham)
        # Kaşe "var" denip metni boşsa ya da firma adıyla uyuşmuyorsa kod "emin değil" sayar.
        o = isaret_degerlendir(isaret.anahtar, okunan, tanim)
        if o == "emin_degil":
            durum = OKUNAMADI
        else:
            durum = DOGRU if o == b else YANLIS
        sonuc.kalemler.append(
            Kalem(isaret.anahtar, "isaret", b, o, b, o, o != "emin_degil", durum)
        )
    return sonuc
