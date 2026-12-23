"""Geçerli değerler: kontrollerin ve EK-3'ün üzerinde çalıştığı bilgiler.

Bir alanın geçerli değeri:
- öğrenci "yanlış okunmuş" deyip doğrusunu yazdıysa onun yazdığı,
- yoksa modelin okuduğu değer; ama yalnızca kod da emin sayıyorsa (alan kontrolü).
  Emin olunmayan alanın geçerli değeri boştur ve alan "belirsiz"dir: EK-3'te sarı gelir.
- Yalnızca "-", "—" ya da "yok" yazan alan boş sayılır (güncel_ayarlar 7. bölüm); okunan değer
  yine saklanır.

Modelin karar verdiği sorular (değerlendirmeler), imza ve kaşe incelemesi ve bölüm kaşeleri
de burada okunur; karar kontrollerde (app.kontroller) verilir.

Belge "okunamadı" ise (belge kontrolü) hiçbir değer kullanılmaz. Modelin okuduğu değer
her zaman okumalar tablosunda olduğu gibi kalır; hoca ikisini birlikte görür.

Doğrulama (23 Aralık 2026 akşamından beri yeni akış; hoca_kararlari 12. bölüm): form sistemde
doldurulup indirilir, imzalı hâli yüklenir. O zaman bir alanın geçerli değeri öğrencinin sistemde
girdiği (kâğıda basılan) değerdir; model yalnızca belgede yazanın bununla aynı olup olmadığını,
farklıysa ne yazdığını ve alanın elle değiştirilip değiştirilmediğini söyler (uyum, belgede, elle).
Öğrenci "formumda doğru yazıyor, yanlış okunmuş" derse alan itirazlı olur ve hocaya işaretli gider.
Başlık kutusu ve öğrencinin elle yazdığı onay tarihi yine okunur.
"""

import re
from dataclasses import dataclass, field

from app.ek1_bicim import bos_sayilir
from app.modeller import Belge, OkumaDurumu
from app.metin import tr_kucuk
from app.okuma.alanlar import okunan_tanim
from app.okuma.kontrol import FIRMA_ADI_ALANI, alan_cevabi, alani_degerlendir, belge_kontrolu, isaret_degerlendir

DOLU, BOS, BELIRSIZ = "dolu", "bos", "belirsiz"
AYNI, FARKLI, UYUM_BELIRSIZ = "ayni", "farkli", "belirsiz"

# Formda tek alanda yazan "Yaz stajı 1, 20 iş günü" bilgisi EK-3'te iki sütundur.
# Öğrenci bu iki parçayı ayrı ayrı düzeltebilir.
SANAL_ALANLAR = {"EK-1": ("staj_adi", "gun_sayisi")}


@dataclass
class GecerliAlan:
    anahtar: str
    deger: str | None
    okunan: str | None           # modelin okuduğu değer (hoca görür)
    durum: str                   # dolu / bos / belirsiz
    duzeltildi: bool = False
    neden: str | None = None     # belirsizse neden (okunamadi, model_emin_degil, bicim_tutmuyor)
    # Doğrulamada: belgede yazanın girilen değerle uyumu (ayni / farkli / belirsiz), belgede okunan değer,
    # elle değiştirilmiş mi (evet / emin_degil / None) ve öğrencinin "yanlış okunmuş" itirazı
    uyum: str | None = None
    belgede: str | None = None
    elle: str | None = None
    itiraz: bool = False

    @property
    def tutmuyor(self) -> bool:
        """Belge girilen bilgiyle tutmuyor ve öğrenci itiraz etmedi (EK-3'te sarı)."""
        return self.uyum in (FARKLI, UYUM_BELIRSIZ) and not self.itiraz


@dataclass
class GecerliIsaret:
    anahtar: str
    deger: str                   # var / yok / emin_degil
    okunan: str | None
    duzeltildi: bool = False


@dataclass
class GecerliBelge:
    tur: str
    belge: Belge
    okuma_durumu: str
    okunuyor: bool | None = None          # None: okuma bitmedi
    nedenler: list[str] = field(default_factory=list)
    alanlar: dict[str, GecerliAlan] = field(default_factory=dict)
    isaretler: dict[str, GecerliIsaret] = field(default_factory=dict)
    # Modelin cevapları (yalnızca belge kullanılabilirse dolu)
    degerlendirmeler: dict[str, str] = field(default_factory=dict)    # evet / hayir / emin_degil
    incelemeler: dict[str, dict] = field(default_factory=dict)        # imza/kaşe: islak, duz_zemin, keskin_kenar
    kase_bolumleri: dict[str, dict] = field(default_factory=dict)     # kase, telefon, eposta
    # Doğrulamada: belgenin bağlı olduğu form sürümü, bugünkü bilgilerin sürümü (bilgiler değiştiyse
    # None) ve daha önce indirilmiş sürümlerin bilgileri (eski bilgilerle doldurulmuş formu tanımak için)
    dogrulama: bool = False
    form_surumu: int | None = None
    guncel_surum: int | None = None
    onceki_surumler: list[tuple[int, dict]] = field(default_factory=list)

    @property
    def eski_surum(self) -> bool:
        """Belge, bilgiler değişmeden önce indirilmiş bir formun taraması: geçersiz (58. madde)."""
        return self.dogrulama and self.form_surumu != self.guncel_surum

    @property
    def tutmayanlar(self) -> list[GecerliAlan]:
        return [a for a in self.alanlar.values() if a.tutmuyor]

    @property
    def kullanilabilir(self) -> bool:
        """Okundu ve (doğrulamada) bugünkü bilgilerle indirilmiş formun taraması."""
        return self.okunuyor is True and not self.eski_surum

    def deger(self, anahtar: str) -> str | None:
        alan = self.alanlar.get(anahtar)
        return alan.deger if alan else None

    def durum(self, anahtar: str) -> str | None:
        alan = self.alanlar.get(anahtar)
        return alan.durum if alan else None

    def isaret(self, anahtar: str) -> str | None:
        i = self.isaretler.get(anahtar)
        return i.deger if i else None

    @property
    def belirsizler(self) -> list[str]:
        return [a.anahtar for a in self.alanlar.values() if a.durum == BELIRSIZ]


def gun_sayisi_coz(metin: str | None) -> int | None:
    """'Yaz stajı 1, 20 iş günü' -> 20"""
    if not metin:
        return None
    eslesme = re.search(r"(\d+)\s*(?:iş\s*)?gün", tr_kucuk(metin))
    if eslesme:
        return int(eslesme.group(1))
    sayi = metin.strip()
    return int(sayi) if sayi.isdigit() else None


def staj_adi_coz(metin: str | None) -> str | None:
    """'Yaz stajı 1, 20 iş günü' -> 'Yaz stajı 1'"""
    if not metin:
        return None
    eslesme = re.search(r"\d+\s*(?:iş\s*)?gün", tr_kucuk(metin))
    parca = metin[: eslesme.start()] if eslesme else metin
    parca = parca.strip(" ,;-")
    return parca or None


def _degerlendirmeler_girilenden(gb: GecerliBelge) -> dict[str, str]:
    """Doğrulamada biçim soruları belgeden değil girilen bilgiden cevaplanır (çalışan, mühendis sayısı)."""
    calisan = gb.deger("calisan_sayisi") or ""
    muhendis = gb.deger("muhendis_sayisi_alani") or ""
    return {
        "calisan_sayisi_gecerli": "evet" if re.search(r"[1-9]", calisan) else "hayir",
        "muhendis_sayisi_ve_alani_gecerli": (
            "evet" if re.search(r"[1-9]", muhendis) and re.search(r"[^\W\d_]{3}", muhendis) else "hayir"),
    }


def gecerli_belge(belge: Belge, esik_yuzde: float, beklenen: dict | None = None) -> GecerliBelge:
    """beklenen: belgenin bağlı olduğu form sürümünde kâğıda basılan bilgiler (doğrulamada)."""
    sonuc = GecerliBelge(belge.tur, belge, belge.okuma_durumu)
    sonuc.dogrulama = belge.form_surumu is not None
    sonuc.form_surumu = belge.form_surumu
    okuma = belge.okuma
    if belge.okuma_durumu != OkumaDurumu.okundu.value or okuma is None:
        return sonuc
    tanim = okunan_tanim(belge.tur)
    veri = okuma.veri
    kontrol = belge_kontrolu(veri, tanim, esik_yuzde)
    sonuc.okunuyor = kontrol.okunuyor
    sonuc.nedenler = kontrol.nedenler
    if not kontrol.okunuyor:
        return sonuc

    duzeltmeler = okuma.duzeltmeler or {}
    dogrulama = veri.get("dogrulama") if isinstance(veri.get("dogrulama"), dict) else None
    beklenen = beklenen or {}
    for a in tanim.alanlar:
        if dogrulama is not None and a.anahtar in dogrulama:
            d = dogrulama[a.anahtar] or {}
            girilen = (beklenen.get(a.anahtar) or "").strip() or None
            uyum = {"evet": AYNI, "hayir": FARKLI}.get(d.get("ayni"), UYUM_BELIRSIZ)
            itiraz = bool((duzeltmeler.get(a.anahtar) or {}).get("itiraz"))
            elle = d.get("elle_degistirilmis") if d.get("elle_degistirilmis") in ("evet", "emin_degil") else None
            dolu = girilen is not None and not bos_sayilir(girilen)
            sonuc.alanlar[a.anahtar] = GecerliAlan(
                a.anahtar, girilen if dolu else None, girilen if uyum == AYNI else d.get("belgede"),
                DOLU if dolu else BOS, itiraz, uyum=uyum, belgede=d.get("belgede"), elle=elle, itiraz=itiraz)
            continue
        degerlendirme = alani_degerlendir(a.anahtar, alan_cevabi(veri, a.anahtar))
        okunan, kullanilan = degerlendirme.model_degeri, degerlendirme.deger
        if a.anahtar in duzeltmeler:
            yeni = duzeltmeler[a.anahtar]["deger"]
            dolu = not bos_sayilir(yeni)
            sonuc.alanlar[a.anahtar] = GecerliAlan(a.anahtar, yeni if dolu else None, okunan, DOLU if dolu else BOS,
                                                   True)
        elif degerlendirme.emin:
            dolu = degerlendirme.model_durumu == "dolu" and not bos_sayilir(okunan)
            sonuc.alanlar[a.anahtar] = GecerliAlan(a.anahtar, kullanilan if dolu else None, okunan, DOLU if dolu else BOS)
        else:
            sonuc.alanlar[a.anahtar] = GecerliAlan(
                a.anahtar, None, okunan, BELIRSIZ, neden=degerlendirme.neden
            )

    # Sanal alanlar: kaynağı belirsizse onlar da belirsizdir.
    if belge.tur in SANAL_ALANLAR:
        kaynak = sonuc.alanlar["staj_turu_gun_sayisi"]
        cozulmus = {
            "staj_adi": staj_adi_coz(kaynak.deger),
            "gun_sayisi": (str(g) if (g := gun_sayisi_coz(kaynak.deger)) is not None else None),
        }
        okunanlar = {
            "staj_adi": staj_adi_coz(kaynak.okunan),
            "gun_sayisi": (str(g) if (g := gun_sayisi_coz(kaynak.okunan)) is not None else None),
        }
        for anahtar in SANAL_ALANLAR[belge.tur]:
            if anahtar in duzeltmeler:
                yeni = duzeltmeler[anahtar]["deger"]
                sonuc.alanlar[anahtar] = GecerliAlan(anahtar, yeni, okunanlar[anahtar], DOLU if yeni else BOS, True)
            elif kaynak.durum == BELIRSIZ:
                sonuc.alanlar[anahtar] = GecerliAlan(anahtar, None, okunanlar[anahtar], BELIRSIZ, neden=kaynak.neden)
            else:
                deger = cozulmus[anahtar]
                sonuc.alanlar[anahtar] = GecerliAlan(
                    anahtar, deger, okunanlar[anahtar], DOLU if deger else BOS, kaynak.duzeltildi
                )

    sonuc.degerlendirmeler = dict(veri.get("degerlendirmeler") or {})
    if dogrulama is not None:
        sonuc.degerlendirmeler.update(_degerlendirmeler_girilenden(sonuc))
    sonuc.incelemeler = dict(veri.get("isaret_incelemeleri") or {})
    sonuc.kase_bolumleri = dict(veri.get("kase_bolumleri") or {})

    firma = sonuc.deger(FIRMA_ADI_ALANI.get(belge.tur, ""))
    for a in tanim.isaretler:
        okunan = (veri.get("isaretler") or {}).get(a.anahtar)
        if a.anahtar in duzeltmeler:
            sonuc.isaretler[a.anahtar] = GecerliIsaret(a.anahtar, duzeltmeler[a.anahtar]["deger"], okunan, True)
        else:
            sonuc.isaretler[a.anahtar] = GecerliIsaret(
                a.anahtar, isaret_degerlendir(a.anahtar, veri, tanim, firma_adi=firma), okunan
            )
    return sonuc


def duzeltilebilir_alanlar(tur: str) -> set[str]:
    tanim = okunan_tanim(tur)
    return {a.anahtar for a in tanim.alanlar} | set(SANAL_ALANLAR.get(tur, ()))


def duzeltilebilir_isaretler(tur: str) -> set[str]:
    return {a.anahtar for a in okunan_tanim(tur).isaretler}
