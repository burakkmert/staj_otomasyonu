"""Bilgilerim: öğrencinin ad soyadı ve telefonu düzeltmesi; başkanın düzeltmesi (25 Aralık 2026 kararı).

Öğrenci, başvurusu komisyona gönderilene kadar düzeltir; formlar indirildiyse eskir (yüklenmiş belge geçersiz,
EK-3 onayı sıfırlanır). Gönderildikten sonra kilitli. Başkan her zaman düzeltir; değişiklik kayda geçer.
"""

import pytest
from sqlalchemy import select

from app.modeller import IslemKaydi, Kullanici
from tests.test_basvuru import _hazirlik, detay, istemci_ac, onayla_gonder  # noqa: F401
from tests.test_formlar import ekran, hazir, madde
from tests.test_hoca import baskan, uye

NO = "202313709001"
KILITLI = "Başvurunuz komisyonda; düzeltme için komisyona yazın."


def _degistir(c, ad="Deniz Düzeltilmiş", telefon="0555 000 00 11"):
    return c.put("/api/ben/bilgiler", json={"ad_soyad": ad, "telefon": telefon})


def _kayit(db, islem="bilgiler_degisti"):
    db.expire_all()
    return db.scalars(select(IslemKaydi).where(IslemKaydi.islem == islem).order_by(IslemKaydi.id)).all()


def _ogrenci(db) -> Kullanici:
    db.expire_all()
    return db.scalar(select(Kullanici).where(Kullanici.ogrenci_no == NO))


# --- öğrenci ------------------------------------------------------------------------------


def test_bilgilerim_salt_okunurlar_ve_duzenlenebilir():
    b = istemci_ac(1).get("/api/ben/bilgiler").json()
    assert b == {"ad_soyad": "Deniz Uydurma", "telefon": "0555 000 00 01", "ogrenci_no": NO,
                 "okul_eposta": "ogrenci1@ornek.test", "kisisel_eposta": None,
                 "duzenlenebilir": True, "kilit_mesaji": None}


def test_basvurusu_yokken_duzeltir_ve_kayda_gecer(db):
    c = istemci_ac(1)
    cevap = _degistir(c)
    assert cevap.status_code == 200, cevap.text
    assert cevap.json()["ad_soyad"] == "Deniz Düzeltilmiş" and cevap.json()["eskiyen_formlar"] == []
    assert c.get("/api/ben").json()["telefon"] == "0555 000 00 11"
    kayit = _kayit(db)[-1]
    assert kayit.ayrinti["eski"] == {"ad_soyad": "Deniz Uydurma", "telefon": "0555 000 00 01"}
    assert kayit.ayrinti["yeni"] == {"ad_soyad": "Deniz Düzeltilmiş", "telefon": "0555 000 00 11"}
    assert kayit.kullanici_id == _ogrenci(db).id


def test_ayni_bilgiler_kayit_yazmaz(db):
    c = istemci_ac(1)
    assert _degistir(c, "Deniz Uydurma", "0555 000 00 01").status_code == 200
    assert _kayit(db) == []


def test_gonderim_oncesi_ad_degisince_form_eskir_belge_gecersiz_onay_sifirlanir():
    c, bid = hazir()
    assert c.post(f"/api/basvurular/{bid}/onay").status_code == 200
    cevap = _degistir(c, ad="Deniz Düzeltilmiş", telefon="0555 000 00 01")
    assert cevap.status_code == 200 and cevap.json()["eskiyen_formlar"] == ["EK-1"]
    assert ekran(c, bid)["yeniden_indirilmeli"]
    d = detay(c, bid)
    assert d["onay"] is None and d["belgeler"]["EK-1"]["eski_surum"]
    assert madde(d, 58)["sonuc"] == "ogrenci_duzeltmeli" and "yeniden indirip" in madde(d, 58)["mesaj"]
    # Formda yeni ad yazar
    alanlar = {a["anahtar"]: a["deger"] for a in ekran(c, bid)["alanlar"]}
    assert alanlar["ad_soyad"] == "Deniz Düzeltilmiş"


def test_yalnizca_telefon_degisince_form_eskimez():
    # EK-1'deki telefonu öğrenci formda kendisi yazar; hesaptaki telefon forma girmez
    c, bid = hazir()
    assert c.post(f"/api/basvurular/{bid}/onay").status_code == 200
    cevap = _degistir(c, ad="Deniz Uydurma", telefon="0555 000 00 77")
    assert cevap.json()["eskiyen_formlar"] == []
    assert detay(c, bid)["onay"] is not None


def test_gonderildikten_sonra_ogrenci_duzeltemez(db):
    c, bid = hazir()
    assert onayla_gonder(c, bid).status_code == 200
    b = c.get("/api/ben/bilgiler").json()
    assert b["duzenlenebilir"] is False and b["kilit_mesaji"] == KILITLI
    cevap = _degistir(c)
    assert cevap.status_code == 409 and cevap.json()["detail"]["mesaj"] == KILITLI
    assert c.put("/api/ben/telefon", json={"telefon": "0555 000 00 55"}).status_code == 409
    assert _ogrenci(db).ad_soyad == "Deniz Uydurma"


def test_duzeltme_istenince_yeniden_duzeltebilir():
    c, bid = hazir()
    onayla_gonder(c, bid)
    cevap = baskan().post(f"/api/hoca/basvurular/{bid}/karar",
                          json={"karar": "duzeltme", "gerekce": "Adınızı kontrol edin."})
    assert cevap.status_code == 200, cevap.text
    assert c.get("/api/ben/bilgiler").json()["duzenlenebilir"] is True
    assert _degistir(c).status_code == 200


@pytest.mark.parametrize("ad", ["Deniz", "Deniz U", "Deniz Uydurma2", "Deniz-Uydurma", "  ", "D. Uydurma"])
def test_ad_soyad_bicim_hatasi(ad):
    cevap = _degistir(istemci_ac(1), ad=ad)
    assert cevap.status_code == 422
    assert "ad_soyad" in cevap.json()["detail"]["alanlar"]


@pytest.mark.parametrize("telefon", ["0266 000 00 10", "555 000 00", "0555 000 00 011", "telefon", ""])
def test_telefon_cep_olmali(telefon):
    cevap = _degistir(istemci_ac(1), telefon=telefon)
    assert cevap.status_code == 422
    assert "telefon" in cevap.json()["detail"]["alanlar"]


@pytest.mark.parametrize("telefon", ["05550000011", "+90 555 000 00 11", "555 000 00 11"])
def test_telefon_yazim_bicimleri_kabul(telefon):
    assert _degistir(istemci_ac(1), telefon=telefon).status_code == 200


def test_ad_bosluklari_toparlanir(db):
    _degistir(istemci_ac(1), ad="  Deniz   Düzeltilmiş ")
    assert _ogrenci(db).ad_soyad == "Deniz Düzeltilmiş"


def test_ilk_giriste_de_bicim_kurali(istemci):
    from tests.test_giris import _numarayla

    _numarayla(istemci, "202313709099", "123456")
    profil = {"ad_soyad": "Tek", "ogrenci_no": "202313709099", "telefon": "0555 000 00 99"}
    assert istemci.put("/api/ben/profil", json=profil).status_code == 422
    profil.update(ad_soyad="Yeni Uydurma", telefon="0266 000 00 10")
    assert istemci.put("/api/ben/profil", json=profil).status_code == 422
    profil["telefon"] = "0555 000 00 99"
    assert istemci.put("/api/ben/profil", json=profil).status_code == 200


def test_hoca_bilgilerim_ucunu_kullanamaz():
    assert uye().get("/api/ben/bilgiler").status_code == 403


# --- başkan -------------------------------------------------------------------------------


def _baskan_duzeltir(c, ad="Deniz Başkanlı", telefon="0555 000 00 22", no=NO):
    return c.post("/api/yonetim/ogrenci-hesabi/bilgiler", json={"ogrenci_no": no, "ad_soyad": ad, "telefon": telefon})


def test_baskan_gonderilmis_basvuruda_da_duzeltir_kayda_gecer(db):
    c, bid = hazir()
    onayla_gonder(c, bid)
    b = baskan()
    assert b.get(f"/api/yonetim/ogrenci-hesabi?ogrenci_no={NO}").json()["telefon"] == "0555 000 00 01"
    cevap = _baskan_duzeltir(b)
    assert cevap.status_code == 200, cevap.text
    assert cevap.json()["ad_soyad"] == "Deniz Başkanlı" and cevap.json()["telefon"] == "0555 000 00 22"
    kayit = _kayit(db)[-1]
    assert kayit.kullanici_id != _ogrenci(db).id and "başkanı" in kayit.neden
    assert kayit.ayrinti["eski"]["ad_soyad"] == "Deniz Uydurma"
    # Komisyondaki başvuru geri gönderilmez
    assert detay(c, bid)["durum"] == "komisyonda"


def test_baskan_duzeltmesinde_ogrencideki_form_eskir():
    c, bid = hazir()
    c.post(f"/api/basvurular/{bid}/onay")
    cevap = _baskan_duzeltir(baskan())
    assert cevap.json()["eskiyen_formlar"] == ["EK-1"]
    assert detay(c, bid)["onay"] is None


def test_baskan_duzeltmesinde_bicim_kurali():
    b = baskan()
    assert _baskan_duzeltir(b, ad="Deniz").status_code == 422
    assert _baskan_duzeltir(b, telefon="0266 000 00 10").status_code == 422
    assert _baskan_duzeltir(b, no="202313709099").status_code == 404


def test_yalnizca_baskan_duzeltir():
    assert _baskan_duzeltir(uye()).status_code == 403
    assert _baskan_duzeltir(istemci_ac(1)).status_code == 403
