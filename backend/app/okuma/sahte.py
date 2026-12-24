"""Sahte okuyucu: hiçbir servise bağlanmadan hazır cevap döndürür.

Testler bununla ücretsiz ve internetsiz çalışır. Sunumda internet kesilirse de kullanılır.
"""

import hashlib
import json
import re
from collections.abc import Callable
from datetime import date
from pathlib import Path

from app.metin import tr_buyuk
from app.okuma import defter, ikinci_bakis
from dataclasses import replace

from app.okuma.alanlar import BelgeTanimi, incelenen_isaretler, kaseler
from app.okuma.sema import cevabi_dogrula
from app.okuma.temel import Belge, OkumaHatasi, OkumaSonucu

Cevaplayici = Callable[[Belge, BelgeTanimi], dict]


EMIN_DEGIL_INCELEME = {"islak": "emin_degil", "duz_zemin": "emin_degil", "keskin_kenar": "emin_degil"}
ISLAK_INCELEME = {"islak": "evet", "duz_zemin": "yok", "keskin_kenar": "hayir"}

# Örnek formlarda başlık kutusunun beklenen.json'da yazmayan iki alanı
UST_BILGI_VARSAYILAN = {"ilk_yayin_tarihi": "2025-03-19", "sayfa_no": "1/1"}


def hepsi_bos(_: Belge, tanim: BelgeTanimi) -> dict:
    cevap = {
        "belge_okunuyor": "evet",
        "alanlar": {a.anahtar: {"durum": "bos", "deger": None, "emin": "evet"} for a in tanim.alanlar},
        "isaretler": {a.anahtar: "yok" for a in tanim.isaretler},
        "kase_metinleri": {k: None for k in kaseler(tanim)},
    }
    if incelenen_isaretler(tanim):
        cevap["isaret_incelemeleri"] = {k: dict(EMIN_DEGIL_INCELEME) for k in incelenen_isaretler(tanim)}
    if tanim.degerlendirmeler:
        cevap["degerlendirmeler"] = {a.anahtar: "hayir" for a in tanim.degerlendirmeler}
    if tanim.kase_bolumleri:
        cevap["kase_bolumleri"] = {a.anahtar: {"kase": "yok", "telefon": None, "eposta": None}
                                   for a in tanim.kase_bolumleri}
    return cevap


def kagittaki_tarih(deger: str | None) -> str | None:
    """beklenen.json'daki ISO tarihi kâğıtta yazdığı gibi (gün.ay.yıl) döndürür."""
    if deger and re.fullmatch(r"\d{4}-\d{2}-\d{2}", deger):
        return date.fromisoformat(deger).strftime("%d.%m.%Y")
    return deger


def _baslik_kutusu_gecerli(alanlar: dict, tanim: BelgeTanimi) -> str:
    """Doğru okuyan model gibi: başlık kutusu, tanımdaki (dönem ayarındaki) sürümlerden birine uyuyor mu?"""
    deger = {k: (alanlar.get(k) or {}).get("deger") or "" for k in
             ("dokuman_no", "ilk_yayin_tarihi", "revizyon_tarihi", "revizyon_no", "sayfa_no")}
    dokuman_no, ilk_yayin, sayfa, surumler = tanim.gecerli_surumler
    ortak = (deger["dokuman_no"] == dokuman_no and deger["ilk_yayin_tarihi"] == (ilk_yayin or "")
             and deger["sayfa_no"] == sayfa)
    surum = (deger["revizyon_no"], deger["revizyon_tarihi"]) in {(no, tarih or "") for no, tarih in surumler}
    return "evet" if ortak and surum else "hayir"


def _degerlendirmeler(alanlar: dict, tanim: BelgeTanimi) -> dict:
    """Doğru okuyan bir modelin değerlendirme cevapları."""
    calisan = (alanlar.get("calisan_sayisi") or {}).get("deger") or ""
    muhendis = (alanlar.get("muhendis_sayisi_alani") or {}).get("deger") or ""
    cevaplar = {
        "calisan_sayisi_gecerli": "evet" if re.search(r"[1-9]", calisan) else "hayir",
        "muhendis_sayisi_ve_alani_gecerli": (
            "evet" if re.search(r"[1-9]", muhendis) and re.search(r"[^\W\d_]{3}", muhendis) else "hayir"
        ),
    }
    if tanim.gecerli_surumler:
        cevaplar["baslik_kutusu_gecerli"] = _baslik_kutusu_gecerli(alanlar, tanim)
    return cevaplar


def beklenenden_cevap(form: dict, tanim: BelgeTanimi) -> dict:
    """beklenen.json'daki bir formu, doğru okuyan bir model cevabına çevirir.

    Kaşe varsa kaşede firma adı okunmuş sayılır; var olan imza ve kaşe ıslaktır. Bulanık formda
    (3 numaralı kontrol) model belgenin okunmadığını söyler ve hiçbir alanı okumaz. Form başka bir
    belge türüyse (ör. EK-2, EK-1 yerine yüklendiyse) yalnızca o türde de bulunan alanlar doldurulur.
    Tarihler kâğıtta yazdığı gibi (gün.ay.yıl) döner.

    Formda isteğe bağlı olarak şunlar yazabilir:
    - "emin_degil_alanlar": modelin okuyup emin olmadığı alanlar (EK-3'te sarı gelir)
    - "degerlendirmeler", "isaret_incelemeleri", "kase_bolumleri": modelin bu cevapları
    """
    cevap = hepsi_bos(None, tanim)
    if 3 in form.get("basarisiz_olmasi_gereken_kontroller", []):
        cevap["belge_okunuyor"] = "hayir"
        for a in tanim.alanlar:
            cevap["alanlar"][a.anahtar] = {"durum": "okunamadi", "deger": None, "emin": "hayir"}
        cevap["isaretler"] = {a.anahtar: "emin_degil" for a in tanim.isaretler}
        if "degerlendirmeler" in cevap:
            cevap["degerlendirmeler"] = {k: "emin_degil" for k in cevap["degerlendirmeler"]}
        if "kase_bolumleri" in cevap:
            for d in cevap["kase_bolumleri"].values():
                d["kase"] = "emin_degil"
        return cevap

    alanlar = dict(form.get("alanlar", {}))
    for ust in ("dokuman_no", "revizyon_no", "revizyon_tarihi") if "dokuman_no" in form else ():
        alanlar[ust] = {"durum": "dolu" if form[ust] else "bos", "deger": form[ust] or None}
    for ust, deger in UST_BILGI_VARSAYILAN.items():
        alanlar.setdefault(ust, {"durum": "dolu", "deger": form.get(ust, deger)})
    emin_degil = set(form.get("emin_degil_alanlar", []))
    turler = {a.anahtar: a.tur for a in tanim.alanlar}
    for anahtar, d in alanlar.items():
        if anahtar in cevap["alanlar"]:
            deger = kagittaki_tarih(d.get("deger")) if turler[anahtar] == "tarih" else d.get("deger")
            cevap["alanlar"][anahtar] = {"durum": d["durum"], "deger": deger,
                                         "emin": "hayir" if anahtar in emin_degil else "evet"}
    firma = (alanlar.get("isyeri_adi") or alanlar.get("firma_adi") or alanlar.get("isletme_adi") or {}).get("deger")
    for a in tanim.isaretler:
        deger = form.get(a.anahtar, "yok")
        cevap["isaretler"][a.anahtar] = "yok" if deger == "bos" else deger
        if a.anahtar in cevap["kase_metinleri"] and deger == "var":
            cevap["kase_metinleri"][a.anahtar] = tr_buyuk(firma or "") + " BALIKESİR"
        if a.incelenir and deger == "var":
            cevap["isaret_incelemeleri"][a.anahtar] = dict(ISLAK_INCELEME)
    if "degerlendirmeler" in cevap:
        cevap["degerlendirmeler"] = _degerlendirmeler(alanlar, tanim)
    if "kase_bolumleri" in cevap and form.get("isyeri_kasesi") == "var":
        cevap["kase_bolumleri"]["yetkili_bolumu"]["kase"] = "var"
    for bolum in ("degerlendirmeler", "isaret_incelemeleri", "kase_bolumleri"):
        for anahtar, deger in form.get(bolum, {}).items():
            if bolum in cevap and anahtar in cevap[bolum]:
                cevap[bolum][anahtar] = deger
    if form.get("elle_degistirilen_alanlar"):
        cevap["elle_degistirilmis"] = list(form["elle_degistirilen_alanlar"])
    return cevap


SORULMAMIS = {"durum": "bos", "deger": None, "emin": "evet"}


def dogrulamaya_cevir(okuma: dict, tanim: BelgeTanimi) -> dict:
    """Okuma cevabını (belgede ne yazıyor) doğrulama cevabına çevirir: her alan için belgede yazan,
    tanımdaki girilen değerle aynı mı. Doğru okuyan ve karşılaştıran bir model gibi davranır.

    okuma["elle_degistirilmis"]: elle değiştirilmiş ya da üstü çizilmiş alanlar (isteğe bağlı);
    okuma["elle_emin_degil"]: modelin elle değiştirilip değiştirilmediğinden emin olmadığı alanlar."""
    from app.okuma_denemesi.karsilastirma import degerler_ayni

    turler = {a.anahtar: a.tur for a in tanim.alanlar}
    elle = set(okuma.get("elle_degistirilmis") or [])
    elle_belirsiz = set(okuma.get("elle_emin_degil") or [])
    okunan = okuma.get("alanlar") or {}
    dogrulama = {}
    for anahtar, beklenen in tanim.beklenen:
        a = okunan.get(anahtar) or SORULMAMIS
        belgede = a.get("deger") if a.get("durum") == "dolu" else None
        if a.get("durum") == "okunamadi" or a.get("emin") != "evet":
            ayni = "emin_degil"
        elif not (beklenen or "").strip():
            ayni = "evet" if not belgede else "hayir"
        elif belgede and degerler_ayni(beklenen, belgede, turler.get(anahtar, "metin"))[0]:
            ayni = "evet"
        else:
            ayni = "hayir"
        dogrulama[anahtar] = {
            "ayni": ayni, "belgede": belgede,
            "elle_degistirilmis": "evet" if anahtar in elle else "emin_degil" if anahtar in elle_belirsiz else "hayir",
        }
    veri = {k: v for k, v in okuma.items() if k not in ("elle_degistirilmis", "elle_emin_degil")}
    veri["dogrulama"] = dogrulama
    veri["alanlar"] = {a.anahtar: okunan.get(a.anahtar) or SORULMAMIS for a in tanim.okunan_alanlar}
    if tanim.degerlendirmeler:
        eski = okuma.get("degerlendirmeler") or {}
        veri["degerlendirmeler"] = {a.anahtar: eski.get(a.anahtar, "emin_degil") for a in tanim.degerlendirmeler}
    else:
        veri.pop("degerlendirmeler", None)
    return veri


def sistemden_formu(form: dict) -> dict:
    """beklenen.json "sistemden" kaydını (sistemde doldurulup indirilmiş form) okuma biçimine çevirir.

    Formda basılı yazanlar "girilen" bilgilerden sistemin kendi kuralıyla (formlar.islemler.basilacak)
    çıkarılır; "eski_girilen" varsa formda o eski değerler basılıdır. Örnek formu üreten araç da aynı
    yolu kullanır: formda ne yazdığı ile formun kendisi ayrışamaz."""
    from app.formlar.islemler import BOLUM, basilacak

    ham = {**form["girilen"], **form.get("eski_girilen", {})}
    ham["bolum"] = ham.get("bolum") or BOLUM
    basili = basilacak(form.get("form", form["belge"]), ham)
    alanlar = {k: {"durum": "dolu" if v else "bos", "deger": v or None} for k, v in basili.items()}
    tarih = form.get("ogrenci_onay_tarihi")
    alanlar["ogrenci_onay_tarihi"] = {"durum": "dolu" if tarih else "bos", "deger": tarih}
    return {**{k: v for k, v in form.items() if k not in ("girilen", "eski_girilen")}, "alanlar": alanlar}


def ornek_form_cevaplayici(klasor: str | Path) -> Cevaplayici:
    """Örnek formları dosya içeriğinden (SHA-256 özeti) tanır, doğru cevabı döndürür.

    Dosya adına bakılmaz. Tanınmayan dosyada her alan boş döner; doküman no boş olduğu için
    belge kontrolü onu "okunamadı" sayar.
    """
    klasor = Path(klasor)
    formlar: dict[str, dict] = {}
    sicil = klasor / "staj_sonu" / "beklenen.json"
    if sicil.exists():
        for form in json.loads(sicil.read_text(encoding="utf-8"))["sicil_fisleri"]:
            yol = klasor / "staj_sonu" / form["dosya"]
            if yol.exists():
                formlar[hashlib.sha256(yol.read_bytes()).hexdigest()] = form
    beklenen = klasor / "beklenen.json"
    if beklenen.exists():
        veri = json.loads(beklenen.read_text(encoding="utf-8"))
        for form in veri["formlar"] + [sistemden_formu(f) for f in veri.get("sistemden", [])]:
            yol = klasor / form["dosya"]
            if yol.exists():
                formlar[hashlib.sha256(yol.read_bytes()).hexdigest()] = form

    def cevapla(belge: Belge, tanim: BelgeTanimi) -> dict:
        form = formlar.get(hashlib.sha256(belge.icerik).hexdigest())
        return beklenenden_cevap(form, tanim) if form else hepsi_bos(belge, tanim)

    return cevapla


def bos_defter(belge: Belge) -> list[dict]:
    """Tanınmayan defter: hiçbir sayfada tarih, imza ya da kaşe görünmez."""
    return [defter_sayfasi(n) for n in range(1, (defter.sayfa_sayisi(belge.icerik) or 0) + 1)]


def defter_sayfasi(no: int, **degerler) -> dict:
    return {"sayfa": no, "tur": "gunluk", "tarih": None, "tarih_emin": "hayir", "imza": "yok", "kase": "yok",
            "baglanti": None, "baglanti_emin": "evet", "karekod": "yok", **degerler}


def ornek_defter_cevaplayici(klasor: str | Path) -> Callable[[Belge], list[dict]]:
    """ornek_formlar/staj_sonu içindeki defterleri içeriğinden tanır; sayfaları beklenen.json'dan alır."""
    klasor = Path(klasor) / "staj_sonu"
    defterler: dict[str, dict] = {}
    if (klasor / "beklenen.json").exists():
        for d in json.loads((klasor / "beklenen.json").read_text(encoding="utf-8"))["defterler"]:
            if (klasor / d["dosya"]).exists():
                defterler[hashlib.sha256((klasor / d["dosya"]).read_bytes()).hexdigest()] = d

    def cevapla(belge: Belge) -> list[dict]:
        d = defterler.get(hashlib.sha256(belge.icerik).hexdigest())
        if d is None:
            return bos_defter(belge)
        return [defter_sayfasi(n, **{**s, "tarih": kagittaki_tarih(s.get("tarih")),
                                     "tarih_emin": "evet" if s.get("tarih") else "hayir"})
                for n, s in enumerate(d["sayfalar"], start=1)]

    return cevapla


class SahteOkuyucu:
    saglayici = "sahte"

    def __init__(self, cevaplayici: Cevaplayici = hepsi_bos, model: str = "sahte",
                 ikinci: Cevaplayici | None = None, defterci: Callable[[Belge], list[dict]] = bos_defter):
        """ikinci: imza ve kaşeye ikinci bakışın cevabı; verilmezse ilk okumayla aynı cevap döner."""
        self.model = model
        self._cevaplayici = cevaplayici
        self._ikinci = ikinci
        self._defterci = defterci
        self._son_isaretler: dict[str, str] = {}
        self.okunanlar: list[Belge] = []
        self.ikinci_bakilanlar: list[Belge] = []

    def oku(self, belge: Belge, tanim: BelgeTanimi) -> OkumaSonucu:
        self.okunanlar.append(belge)
        if tanim.dogrulama:
            # Önce belgede ne yazdığı (okuma tanımıyla), sonra girilen değerlerle karşılaştırma
            okuma_tanimi = replace(tanim, beklenen=())
            veri = dogrulamaya_cevir(self._cevaplayici(belge, okuma_tanimi), tanim)
        else:
            veri = {k: v for k, v in self._cevaplayici(belge, tanim).items()
                    if k not in ("elle_degistirilmis", "elle_emin_degil")}
        sorunlar = cevabi_dogrula(veri, tanim)
        if sorunlar:
            raise OkumaHatasi("Sahte cevap şemaya uymuyor: " + "; ".join(sorunlar[:5]))
        self._son_isaretler = veri["isaretler"]
        return OkumaSonucu(veri=veri, saglayici=self.saglayici, model=self.model)

    def isaretlere_bak(self, belge: Belge, tanim: BelgeTanimi) -> OkumaSonucu:
        self.ikinci_bakilanlar.append(belge)
        veri = self._ikinci(belge, tanim) if self._ikinci else {
            k.anahtar: {"gorulen": "", "yazi_gorunuyor": "evet",
                        **{anahtar: self._son_isaretler[anahtar] for anahtar, _ in k.isaretler}}
            for k in ikinci_bakis.kutular(tanim)
        }
        sorunlar = ikinci_bakis.cevabi_dogrula(veri, tanim)
        if sorunlar:
            raise OkumaHatasi("Sahte cevap şemaya uymuyor: " + "; ".join(sorunlar[:5]))
        return OkumaSonucu(veri=veri, saglayici=self.saglayici, model=self.model)

    def defter_oku(self, belge: Belge) -> OkumaSonucu:
        self.okunanlar.append(belge)
        # Gerçek okuyucu gibi yalnızca ilk, son ve rastgele seçilen sayfalara "bakar"
        toplam = defter.sayfa_sayisi(belge.icerik) or 0
        secilen = defter.ornek_sayfalar(toplam, hashlib.sha256(belge.icerik).hexdigest())
        veri = {"sayfalar": [s for s in self._defterci(belge) if s["sayfa"] in secilen], "toplam": toplam}
        sorunlar = defter.cevabi_dogrula(veri, secilen)
        if sorunlar:
            raise OkumaHatasi("Sahte cevap şemaya uymuyor: " + "; ".join(sorunlar[:5]))
        return OkumaSonucu(veri=veri, saglayici=self.saglayici, model=self.model)
