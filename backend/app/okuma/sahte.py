"""Sahte okuyucu: hiçbir servise bağlanmadan hazır cevap döndürür.

Testler bununla ücretsiz ve internetsiz çalışır. Sunumda internet kesilirse de kullanılır.
"""

import hashlib
import json
from collections.abc import Callable
from pathlib import Path

from app.metin import tr_buyuk
from app.okuma.alanlar import BelgeTanimi, kaseler
from app.okuma.sema import cevabi_dogrula
from app.okuma.temel import Belge, OkumaHatasi, OkumaSonucu

Cevaplayici = Callable[[Belge, BelgeTanimi], dict]


def hepsi_bos(_: Belge, tanim: BelgeTanimi) -> dict:
    return {
        "belge_okunuyor": "evet",
        "alanlar": {a.anahtar: {"durum": "bos", "deger": None, "emin": "evet"} for a in tanim.alanlar},
        "isaretler": {a.anahtar: "yok" for a in tanim.isaretler},
        "kase_metinleri": {k: None for k in kaseler(tanim)},
    }


def beklenenden_cevap(form: dict, tanim: BelgeTanimi) -> dict:
    """beklenen.json'daki bir formu, doğru okuyan bir model cevabına çevirir.

    Kaşe varsa kaşede firma adı okunmuş sayılır. Bulanık formda (3 numaralı kontrol)
    model belgenin okunmadığını söyler ve hiçbir alanı okumaz. Form başka bir belge türüyse
    (ör. EK-2, EK-1 yerine yüklendiyse) yalnızca o türde de bulunan alanlar doldurulur.
    """
    cevap = hepsi_bos(None, tanim)
    if 3 in form.get("basarisiz_olmasi_gereken_kontroller", []):
        cevap["belge_okunuyor"] = "hayir"
        for a in tanim.alanlar:
            cevap["alanlar"][a.anahtar] = {"durum": "okunamadi", "deger": None, "emin": "hayir"}
        cevap["isaretler"] = {a.anahtar: "emin_degil" for a in tanim.isaretler}
        return cevap

    alanlar = dict(form.get("alanlar", {}))
    for ust in ("dokuman_no", "revizyon_no", "revizyon_tarihi"):
        alanlar[ust] = {"durum": "dolu", "deger": form[ust]}
    for anahtar, d in alanlar.items():
        if anahtar in cevap["alanlar"]:
            cevap["alanlar"][anahtar] = {"durum": d["durum"], "deger": d.get("deger"), "emin": "evet"}
    firma = (alanlar.get("isyeri_adi") or alanlar.get("firma_adi") or {}).get("deger")
    for a in tanim.isaretler:
        deger = form.get(a.anahtar, "yok")
        cevap["isaretler"][a.anahtar] = "yok" if deger == "bos" else deger
        if a.anahtar in cevap["kase_metinleri"] and deger == "var":
            cevap["kase_metinleri"][a.anahtar] = tr_buyuk(firma or "") + " BALIKESİR"
    return cevap


def ornek_form_cevaplayici(klasor: str | Path) -> Cevaplayici:
    """Örnek formları dosya içeriğinden (SHA-256 özeti) tanır, doğru cevabı döndürür.

    Dosya adına bakılmaz. Tanınmayan dosyada her alan boş döner; doküman no boş olduğu için
    belge kontrolü onu "okunamadı" sayar.
    """
    klasor = Path(klasor)
    formlar: dict[str, dict] = {}
    beklenen = klasor / "beklenen.json"
    if beklenen.exists():
        for form in json.loads(beklenen.read_text(encoding="utf-8"))["formlar"]:
            yol = klasor / form["dosya"]
            if yol.exists():
                formlar[hashlib.sha256(yol.read_bytes()).hexdigest()] = form

    def cevapla(belge: Belge, tanim: BelgeTanimi) -> dict:
        form = formlar.get(hashlib.sha256(belge.icerik).hexdigest())
        return beklenenden_cevap(form, tanim) if form else hepsi_bos(belge, tanim)

    return cevapla


class SahteOkuyucu:
    saglayici = "sahte"

    def __init__(self, cevaplayici: Cevaplayici = hepsi_bos, model: str = "sahte"):
        self.model = model
        self._cevaplayici = cevaplayici
        self.okunanlar: list[Belge] = []

    def oku(self, belge: Belge, tanim: BelgeTanimi) -> OkumaSonucu:
        self.okunanlar.append(belge)
        veri = self._cevaplayici(belge, tanim)
        sorunlar = cevabi_dogrula(veri, tanim)
        if sorunlar:
            raise OkumaHatasi("Sahte cevap şemaya uymuyor: " + "; ".join(sorunlar[:5]))
        return OkumaSonucu(veri=veri, saglayici=self.saglayici, model=self.model)
