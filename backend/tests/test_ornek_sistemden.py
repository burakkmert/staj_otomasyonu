"""Sistemde doldurulup indirilmiş sayılan örnek formlar (ornek_formlar/sistemden/, beklenen.json "sistemden").

Her örnek gerçek akıştan geçer: öğrenci formu sistemde doldurur, indirir, örnek PDF'i yükler, sahte okuyucu
belgeyi içeriğinden tanır. Örneklerdeki "girilen" bilgilerin sistemin hesapladığıyla (hesap, staj günleri)
aynı olduğu da denetlenir; uçtan uca testler bu bilgileri forma yazar. Bütün bilgiler uydurmadır.
"""

import json
from datetime import date

import pytest

from app import okuma_isi
from app.formlar.islemler import BOLUM
from app.okuma.sahte import SahteOkuyucu, ornek_form_cevaplayici
from tests.test_basvuru import FORMLAR, _hazirlik, basvur, detay, istemci_ac, onayla_gonder  # noqa: F401

pytestmark = pytest.mark.skipif(not (FORMLAR / "sistemden").exists(), reason="ornek_formlar/sistemden yok")

OGRENCI_ALANLARI = {
    "EK-1": ["tc_kimlik_no", "uyruk", "dogum_tarihi", "onceki_stajlar", "telefon", "isyeri_adi", "faaliyet_alani",
             "isyeri_telefon", "faks", "isyeri_eposta", "calisan_sayisi", "muhendis_sayisi", "muhendis_alani",
             "yurt_disi", "ucret_aliyor_mu", "yetkili_ad", "yetkili_unvan", "yetkili_eposta", "yetkili_telefon"],
    "EK-2": ["vergi_no", "sgk_no", "vergi_dairesi", "firma_telefon", "firma_faks", "firma_adresi", "banka_sube",
             "iban", "ucret"],
}


def kayitlar() -> list[dict]:
    if not (FORMLAR / "beklenen.json").exists():
        return []
    return json.loads((FORMLAR / "beklenen.json").read_text(encoding="utf-8")).get("sistemden", [])


def kayit(vaka: str, belge: str = "EK-1") -> dict:
    return next(k for k in kayitlar() if k["vaka"] == vaka and k["belge"] == belge)


def girilen(k: dict, **degisiklik) -> dict:
    return {**{a: k["girilen"].get(a) or "" for a in OGRENCI_ALANLARI[k["belge"]]}, **degisiklik}


def basvuru_ac(k: dict):
    b = k["basvuru"]
    c = istemci_ac(eposta=b["ogrenci"])
    cevap = basvur(c, date.fromisoformat(b["baslangic"]), b["cumartesi"], b["kacinci_staj"])
    assert cevap.status_code == 201, cevap.text
    return c, cevap.json()["id"]


def doldur_indir(c, bid, k: dict, **degisiklik):
    tur = k["belge"]
    cevap = c.put(f"/api/basvurular/{bid}/formlar/{tur}", json={"degerler": girilen(k, **degisiklik)})
    assert cevap.status_code == 200, cevap.text
    assert c.get(f"/api/basvurular/{bid}/formlar/{tur}").json()["hatalar"] == {}
    assert c.get(f"/api/basvurular/{bid}/formlar/{tur}/pdf").status_code == 200


def yukle_okut(c, bid, k: dict):
    icerik = (FORMLAR / k["dosya"]).read_bytes()
    cevap = c.post(f"/api/basvurular/{bid}/belgeler/{k['belge']}",
                   files={"dosya": ("tarama.pdf", icerik, "application/pdf")})
    if cevap.status_code in (200, 201, 202):
        okuma_isi.bekleyenleri_isle(okuyucu=SahteOkuyucu(ornek_form_cevaplayici(FORMLAR)))
    return cevap


def sonuclar(d) -> dict[int, str]:
    return {m["no"]: m["sonuc"] for m in d["kontroller"]}


@pytest.mark.parametrize("k", kayitlar(), ids=lambda k: k["dosya"])
def test_ornegin_girilen_bilgileri_sistemin_hesapladigiyla_ayni(k):
    """Hesaptan ve staj günlerinden gelen bilgiler sistemin hesapladığıyla aynı; öğrencinin yazdıkları
    biçim denetiminden geçer. Böylece örnek PDF, o öğrencinin sistemden indireceği formun aynısıdır."""
    c, bid = basvuru_ac(k)
    if k["belge"] == "EK-2":
        doldur_indir(c, bid, kayit(k["vaka"], "EK-1"))
    doldur_indir(c, bid, k)
    ekran = c.get(f"/api/basvurular/{bid}/formlar/{k['belge']}").json()
    sistemde = {a["anahtar"]: a["deger"] or "" for a in ekran["alanlar"]}
    beklenen = {a: (v if v is not None else BOLUM if a == "bolum" else "") for a, v in k["girilen"].items()}
    assert {a: sistemde.get(a) for a in beklenen} == beklenen


def test_31_imzali_kaseli_form_tamam_ve_gonderilir():
    k = kayit("31")
    c, bid = basvuru_ac(k)
    doldur_indir(c, bid, k)
    assert yukle_okut(c, bid, k).status_code == 202
    d = detay(c, bid)
    assert d["belgeler"]["EK-1"]["dogrulama"]
    hepsi = sonuclar(d)
    assert hepsi[56] == "gecti" and hepsi[58] == "gecti"
    # Öğrenciyi durduran ya da elle değiştirme yüzünden işaretlenen bir şey yok (takvime bağlı hoca notları olabilir)
    assert not [m for m in d["kontroller"] if m["sonuc"] in ("ogrenci_duzeltmeli", "durur")], d["kontroller"]
    assert hepsi[57] == "gecti"
    assert onayla_gonder(c, bid).status_code == 200


def test_32_ucretli_ek1_ve_ek2_tamam():
    ek1, ek2 = kayit("32", "EK-1"), kayit("32", "EK-2")
    c, bid = basvuru_ac(ek1)
    doldur_indir(c, bid, ek1)
    doldur_indir(c, bid, ek2)
    yukle_okut(c, bid, ek1)
    yukle_okut(c, bid, ek2)
    d = detay(c, bid)
    assert not [m for m in d["kontroller"] if m["sonuc"] in ("ogrenci_duzeltmeli", "durur")], d["kontroller"]


def test_33_elle_degistirilen_alan_komisyona_isaretli():
    k = kayit("33")
    c, bid = basvuru_ac(k)
    doldur_indir(c, bid, k)
    yukle_okut(c, bid, k)
    d = detay(c, bid)
    hepsi = sonuclar(d)
    assert hepsi[57] == "hocaya_duser" and hepsi[56] == "gecti"
    assert d["belgeler"]["EK-1"]["alanlar"]["isyeri_telefon"]["elle"] == "evet"
    assert onayla_gonder(c, bid).status_code == 200


def test_34_baska_basvurunun_formu_reddedilir():
    k = kayit("34")
    c, bid = basvuru_ac(k)
    doldur_indir(c, bid, k)
    cevap = yukle_okut(c, bid, k)
    assert cevap.status_code == 422
    assert cevap.json()["detail"]["kod"] == "baska_basvuru"
    assert "başka bir başvuruya ait" in cevap.json()["detail"]["mesaj"]


def test_35_imzasiz_form_imza_ve_kase_eksik():
    k = kayit("35")
    c, bid = basvuru_ac(k)
    doldur_indir(c, bid, k)
    yukle_okut(c, bid, k)
    d = detay(c, bid)
    duzeltilecek = [m for m in d["kontroller"] if m["sonuc"] == "ogrenci_duzeltmeli"]
    assert duzeltilecek, d["kontroller"]
    assert any("imza" in (m["mesaj"] or m["aciklama"]).lower() or "kaşe" in (m["mesaj"] or m["aciklama"]).lower()
               for m in duzeltilecek)
    assert sonuclar(d)[56] == "gecti"


def test_36_eski_bilgilerle_indirilen_form_guncel_degil():
    k = kayit("36")
    c, bid = basvuru_ac(k)
    doldur_indir(c, bid, k, **k["eski_girilen"])     # 1. sürüm: eski faaliyet alanı
    doldur_indir(c, bid, k)                          # 2. sürüm: güncel
    yukle_okut(c, bid, k)
    d = detay(c, bid)
    m58 = next(m for m in d["kontroller"] if m["no"] == 58)
    assert m58["sonuc"] == "ogrenci_duzeltmeli"
    assert "1. sürüm" in (m58["mesaj"] or "")
