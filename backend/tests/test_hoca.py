"""Hoca ekranlarının arka ucu (app.hoca_api): roller, başvuru listesi, inceleme, karar, izinler.

Kararlar (18 Aralık 2026): danışman ve staj bürosu salt okunur görür, belge açamaz; karar ve
izin yalnızca komisyon başkanında. Öğrenci hoca uçlarına giremez.
"""

import json
from datetime import date

import pytest
from sqlalchemy import select

from app import okuma_isi, saat
from app.modeller import IslemKaydi
from app.okuma.alanlar import EK1
from app.okuma.sahte import SahteOkuyucu, beklenenden_cevap
from tests.test_basvuru import (  # noqa: F401
    FORMLAR, _hazirlik, basvur, detay, istemci_ac, okuyucu, onayla_gonder, ornek_basvuru, yukle_dosya,
)

TC_01 = "10000071368"


def baskan():
    return istemci_ac(eposta="baskan@ornek.test")


def danisman():
    return istemci_ac(eposta="danisman@ornek.test")


def buro():
    return istemci_ac(eposta="buro@ornek.test")


def gonderilmis(no, okuyucu, ek2=False):
    c, bid = ornek_basvuru(no, okuyucu, ek2)
    cevap = onayla_gonder(c, bid)
    assert cevap.status_code == 200, cevap.text
    return c, bid


# --- roller -------------------------------------------------------------------------


@pytest.mark.parametrize("eposta, metin", [
    ("ogrenci1@ornek.test", "Öğrenci"),
    ("baskan@ornek.test", "Komisyon başkanı"),
    ("danisman@ornek.test", "Danışman"),
    ("buro@ornek.test", "Staj bürosu"),
])
def test_rol_metni(eposta, metin):
    assert istemci_ac(eposta=eposta).get("/api/ben").json()["rol_metni"] == metin


@pytest.mark.parametrize("yontem, yol", [
    ("get", "/api/hoca/basvurular"),
    ("get", "/api/hoca/basvurular/1"),
    ("post", "/api/hoca/basvurular/1/karar"),
    ("get", "/api/hoca/izinler"),
    ("post", "/api/hoca/izinler/1/cevap"),
])
def test_ogrenci_hoca_uclarina_giremez(yontem, yol):
    c = istemci_ac(1)
    cevap = getattr(c, yontem)(yol, **({"json": {"karar": "onayla"}} if yontem == "post" else {}))
    assert cevap.status_code == 403


@pytest.mark.parametrize("istemci", [danisman, buro])
def test_danisman_ve_buro_listeyi_gorur_karar_veremez(istemci, okuyucu):
    _, bid = gonderilmis("01", okuyucu)
    c = istemci()
    liste = c.get("/api/hoca/basvurular").json()
    assert [b["id"] for b in liste["basvurular"]] == [bid] and liste["karar_verebilir"] is False
    inceleme = c.get(f"/api/hoca/basvurular/{bid}").json()
    assert inceleme["karar_verebilir"] is False and inceleme["belge_acabilir"] is False
    assert c.post(f"/api/hoca/basvurular/{bid}/karar", json={"karar": "onayla"}).status_code == 403


@pytest.mark.parametrize("istemci", [danisman, buro])
def test_danisman_ve_buro_belge_acamaz_deneme_kaydedilir(istemci, okuyucu, db):
    _, bid = gonderilmis("01", okuyucu)
    c = istemci()
    belge_id = c.get(f"/api/hoca/basvurular/{bid}").json()["belgeler"]["EK-1"]["id"]
    cevap = c.get(f"/api/belgeler/{belge_id}/dosya")
    assert cevap.status_code == 403 and "komisyon başkanı" in cevap.json()["detail"]
    assert db.scalar(select(IslemKaydi).where(IslemKaydi.islem == "belge_acma_reddedildi")) is not None
    assert db.scalar(select(IslemKaydi).where(IslemKaydi.islem == "belge_acildi")) is None


def test_baskan_belgeyi_acar_her_acma_kaydedilir(okuyucu, db):
    _, bid = gonderilmis("01", okuyucu)
    c = baskan()
    belge_id = c.get(f"/api/hoca/basvurular/{bid}").json()["belgeler"]["EK-1"]["id"]
    assert c.get(f"/api/belgeler/{belge_id}/dosya").status_code == 200
    assert c.get(f"/api/belgeler/{belge_id}/dosya").status_code == 200
    kayitlar = db.scalars(select(IslemKaydi).where(IslemKaydi.islem == "belge_acildi")).all()
    assert len(kayitlar) == 2 and all(k.belge_id == belge_id for k in kayitlar)


def test_ogrenci_baskasinin_belgesini_acamaz(okuyucu):
    c1, bid = gonderilmis("01", okuyucu)
    belge_id = detay(c1, bid)["belgeler"]["EK-1"]["id"]
    assert istemci_ac(2).get(f"/api/belgeler/{belge_id}/dosya").status_code == 404


# --- başvuru listesi -------------------------------------------------------------------


def test_isaretli_basvuru_ustte_dikkat_ve_rutin_ayri(okuyucu):
    _, bid1 = gonderilmis("01", okuyucu)
    c2, bid2 = ornek_basvuru("02", okuyucu, ek2=True)
    dogum = detay(c2, bid2)["belgeler"]["EK-1"]["alanlar"]["dogum_tarihi"]["deger"]
    assert c2.put(f"/api/basvurular/{bid2}/duzeltme",
                  json={"belge": "EK-1", "alan": "dogum_tarihi", "deger": dogum}).status_code == 200
    assert onayla_gonder(c2, bid2).status_code == 200

    liste = baskan().get("/api/hoca/basvurular").json()
    satirlar = liste["basvurular"]
    assert [s["id"] for s in satirlar] == [bid2, bid1]
    assert satirlar[0]["isaretli"] and "EK-1: Doğum tarihi bilgisini öğrenci düzeltti" in satirlar[0]["dikkat"]
    assert not satirlar[1]["isaretli"] and satirlar[1]["dikkat"] == []
    # 10. madde (işyerinin alanı) her başvuruda rutin bakılır, dikkat sayılmaz
    assert any("alan" in r.lower() for r in satirlar[1]["rutin"])
    assert {s["ad"]: s["sayi"] for s in liste["sekmeler"]}["bekleyen"] == 2


@pytest.mark.parametrize("vaka, alan, etiket", [
    ("07", "ucret_aliyor_mu", "Ücret alıyor mu"),
    ("14", "ucret_aliyor_mu", "Ücret alıyor mu"),
    ("15", "muhendis_sayisi_alani", "Mühendis sayısı ve alanı"),
])
def test_net_okunamayan_zorunlu_alan_dikkatte_adiyla_yazar(vaka, alan, etiket):
    """EK-3'te olmayan zorunlu alan net okunamazsa başvuru gönderilebilir ve hocaya işaretli gider."""
    form = next(f for f in json.loads((FORMLAR / "beklenen.json").read_text(encoding="utf-8"))["formlar"]
                if f["vaka"] == vaka and f["belge"] == "EK-1")
    cevap = beklenenden_cevap(form, EK1)
    cevap["alanlar"][alan]["emin"] = "hayir"
    b = form["basvuru"]
    c = istemci_ac(eposta=b["ogrenci"])
    bid = basvur(c, date.fromisoformat(b["baslangic"]), b["cumartesi"]).json()["id"]
    assert yukle_dosya(c, bid, "EK-1", (FORMLAR / form["dosya"]).read_bytes()).status_code == 202
    okuma_isi.bekleyenleri_isle(okuyucu=SahteOkuyucu(lambda belge, tanim: cevap))
    gonder = onayla_gonder(c, bid)
    assert gonder.status_code == 200, gonder.text

    satir = baskan().get("/api/hoca/basvurular").json()["basvurular"][0]
    assert satir["id"] == bid and satir["isaretli"]
    assert satir["dikkat"] == [f"EK-1'de net okunamadı: {etiket}; hoca bakar."]


def test_liste_ogrenci_ve_sekme_suzme(okuyucu):
    _, bid1 = gonderilmis("01", okuyucu)
    ornek_basvuru("03", okuyucu)                     # gönderilmedi: öğrencide
    c = baskan()
    assert [b["id"] for b in c.get("/api/hoca/basvurular?ogrenci=uydurma").json()["basvurular"]] == [bid1]
    assert [b["id"] for b in c.get("/api/hoca/basvurular?ogrenci=202313709001").json()["basvurular"]] == [bid1]
    assert c.get("/api/hoca/basvurular?ogrenci=yok-boyle-biri").json()["basvurular"] == []
    ogrencide = c.get("/api/hoca/basvurular?sekme=ogrencide").json()
    assert len(ogrencide["basvurular"]) == 1 and ogrencide["basvurular"][0]["ogrenci"]["ad_soyad"] == "Ceren Denemeci"
    assert c.get("/api/hoca/basvurular?sekme=yanlis").status_code == 422


def test_liste_doneme_gore_suzulur(okuyucu, db):
    from app.modeller import Donem, StajTuru

    _, bid = gonderilmis("01", okuyucu)
    eski = Donem(yil=2026, staj_turu=StajTuru.yaz)
    db.add(eski)
    db.commit()
    c = baskan()
    liste = c.get("/api/hoca/basvurular").json()
    donem_2027 = next(d["id"] for d in liste["donemler"] if d["yil"] == 2027)
    assert [b["id"] for b in c.get(f"/api/hoca/basvurular?donem_id={donem_2027}").json()["basvurular"]] == [bid]
    assert c.get(f"/api/hoca/basvurular?donem_id={eski.id}").json()["basvurular"] == []


# --- inceleme ve karar ------------------------------------------------------------------


def test_inceleme_bilgileri_tc_gizli(okuyucu):
    _, bid = gonderilmis("01", okuyucu)
    d = baskan().get(f"/api/hoca/basvurular/{bid}")
    assert d.status_code == 200 and TC_01 not in d.text
    d = d.json()
    assert d["ogrenci"]["ad_soyad"] == "Deniz Uydurma" and d["karar_verebilir"] and d["belge_acabilir"]
    assert d["belgeler"]["EK-1"]["mime_turu"] == "application/pdf"
    assert any(h["sutun"] == "C" and h["deger"] == "100••••••68" for h in d["ek3"]["ogrenci_bilgileri"])
    assert d["gecmis"][-1]["yeni"] == "Komisyonda" and d["gecmis"][-1]["kim"] == "Deniz Uydurma"


def test_onayla_kaydedilir(okuyucu, db):
    _, bid = gonderilmis("01", okuyucu)
    cevap = baskan().post(f"/api/hoca/basvurular/{bid}/karar", json={"karar": "onayla"})
    assert cevap.status_code == 200, cevap.text
    d = cevap.json()
    assert d["durum"] == "onaylandi" and d["karar_verebilir"] is False
    son = d["gecmis"][-1]
    assert son["eski"] == "Komisyonda" and son["yeni"] == "Onaylandı"
    assert son["kim"] == "Komisyon Başkanı (deneme)" and son["rol"] == "Komisyon başkanı" and son["zaman"]
    assert son["neden"] == "Başvuru onaylandı."


@pytest.mark.parametrize("karar", ["duzeltme", "reddet"])
@pytest.mark.parametrize("gerekce", [None, "", "   "])
def test_duzeltme_ve_ret_gerekcesiz_olmaz(karar, gerekce, okuyucu):
    _, bid = gonderilmis("01", okuyucu)
    cevap = baskan().post(f"/api/hoca/basvurular/{bid}/karar", json={"karar": karar, "gerekce": gerekce})
    assert cevap.status_code == 422 and "gerekçe" in cevap.json()["detail"]


def test_duzeltme_iste_ogrenci_gorur_ve_yeniden_gonderir(okuyucu):
    c, bid = gonderilmis("01", okuyucu)
    gerekce = "EK-1'deki işyeri adresini tam yaz."
    d = baskan().post(f"/api/hoca/basvurular/{bid}/karar", json={"karar": "duzeltme", "gerekce": gerekce}).json()
    assert d["durum"] == "duzeltme_istendi" and d["gecmis"][-1]["neden"] == gerekce
    ogrenci = detay(c, bid)
    assert ogrenci["durum"] == "duzeltme_istendi" and ogrenci["hoca_notu"] == gerekce
    assert c.post(f"/api/basvurular/{bid}/gonder").status_code == 200
    assert detay(c, bid)["durum"] == "komisyonda" and detay(c, bid)["hoca_notu"] is None


def test_reddet(okuyucu):
    c, bid = gonderilmis("01", okuyucu)
    d = baskan().post(f"/api/hoca/basvurular/{bid}/karar", json={"karar": "reddet", "gerekce": "Staj alanı uygun değil."})
    assert d.json()["durum"] == "reddedildi"
    assert detay(c, bid)["hoca_notu"] == "Staj alanı uygun değil."


def test_yalnizca_komisyondaki_basvuruya_karar(okuyucu):
    _, bid = ornek_basvuru("01", okuyucu)            # gönderilmedi
    cevap = baskan().post(f"/api/hoca/basvurular/{bid}/karar", json={"karar": "onayla"})
    assert cevap.status_code == 409


def test_bilinmeyen_karar(okuyucu):
    _, bid = gonderilmis("01", okuyucu)
    assert baskan().post(f"/api/hoca/basvurular/{bid}/karar", json={"karar": "sil"}).status_code == 422


# --- izin istekleri ---------------------------------------------------------------------


def _sali_basvurusu(c):
    cevap = c.post("/api/basvurular", json={"staj_turu": "yaz", "kacinci_staj": 1, "baslangic": "2027-07-06",
                                            "cumartesi": False, "izin_nedeni": "İşyeri 5 Temmuz'da kapalı."})
    assert cevap.status_code == 201, cevap.text
    return cevap.json()["id"]


def _durur(d):
    return {k["no"] for k in d["kontroller"] if k["sonuc"] == "durur"}


def test_farkli_gun_izni_verilir(okuyucu):
    c = istemci_ac(4)
    bid = _sali_basvurusu(c)
    assert detay(c, bid)["izinler"][0]["durum"] == "bekliyor"
    b = baskan()
    izinler = b.get("/api/hoca/izinler").json()
    assert len(izinler) == 1 and izinler[0]["tur"] == "farkli_gun"
    assert izinler[0]["basvuru"]["bitis"] == "2027-08-03" and izinler[0]["aciklama"] == "İşyeri 5 Temmuz'da kapalı."
    cevap = b.post(f"/api/hoca/izinler/{izinler[0]['id']}/cevap", json={"karar": "onayla"})
    assert cevap.status_code == 200 and cevap.json()["durum"] == "onaylandi"
    d = detay(c, bid)
    assert d["izinler"][0]["durum"] == "onaylandi"
    assert b.get("/api/hoca/izinler").json() == []
    # İzin geldi: başlangıç günü kontrolü artık durdurmuyor
    assert not any(k["sonuc"] == "durur" and "izin" in (k["mesaj"] or "").lower() for k in d["kontroller"])


def test_farkli_gun_izni_reddedilir_not_ogrenciye_gider():
    c = istemci_ac(4)
    bid = _sali_basvurusu(c)
    b = baskan()
    izin_id = b.get("/api/hoca/izinler").json()[0]["id"]
    b.post(f"/api/hoca/izinler/{izin_id}/cevap", json={"karar": "reddet", "not": "Pazartesi başla."})
    izin = detay(c, bid)["izinler"][0]
    assert izin["durum"] == "reddedildi" and izin["cevap_notu"] == "Pazartesi başla."
    # Bir kez cevaplanan istek yeniden cevaplanamaz
    assert b.post(f"/api/hoca/izinler/{izin_id}/cevap", json={"karar": "onayla"}).status_code == 409


def test_danisman_izin_veremez():
    c = istemci_ac(4)
    _sali_basvurusu(c)
    d = danisman()
    izin_id = d.get("/api/hoca/izinler").json()[0]["id"]
    assert d.post(f"/api/hoca/izinler/{izin_id}/cevap", json={"karar": "onayla"}).status_code == 403


def test_gec_basvuru_izni(okuyucu):
    saat.bugunu_ayarla(date(2027, 6, 20))           # dönem 14 Haziran'da kapandı
    c, bid = ornek_basvuru("01", okuyucu)
    d = detay(c, bid)
    assert 18 in _durur(d) and d["gec_basvuru_izni_istenebilir"]
    assert c.post(f"/api/basvurular/{bid}/gec-basvuru-izni", json={"aciklama": "  "}).status_code == 422
    cevap = c.post(f"/api/basvurular/{bid}/gec-basvuru-izni", json={"aciklama": "Hastaneden yeni çıktım."})
    assert cevap.status_code == 200, cevap.text
    assert not cevap.json()["gec_basvuru_izni_istenebilir"]
    assert c.post(f"/api/basvurular/{bid}/gec-basvuru-izni", json={"aciklama": "tekrar"}).status_code == 409

    b = baskan()
    izin = b.get("/api/hoca/izinler").json()[0]
    assert izin["tur"] == "gec_basvuru" and izin["tur_metni"] == "Geç başvuru (özel izin)"
    b.post(f"/api/hoca/izinler/{izin['id']}/cevap", json={"karar": "onayla"})
    d = detay(c, bid)
    # Dönem maddesi (18) artık durdurmuyor; geç başvuruda başka maddeler (ör. 54, 20 gün önce) yine çalışır.
    assert 18 not in _durur(d)
    assert d["izinler"][0]["durum"] == "onaylandi"


def test_gec_basvuru_izni_donem_aciksa_istenmez(okuyucu):
    c, bid = ornek_basvuru("01", okuyucu)
    assert detay(c, bid)["gec_basvuru_izni_istenebilir"] is False
    cevap = c.post(f"/api/basvurular/{bid}/gec-basvuru-izni", json={"aciklama": "deneme"})
    assert cevap.status_code == 409


def test_izin_cevabi_islem_kaydina_yazilir(db):
    c = istemci_ac(4)
    _sali_basvurusu(c)
    b = baskan()
    izin_id = b.get("/api/hoca/izinler").json()[0]["id"]
    b.post(f"/api/hoca/izinler/{izin_id}/cevap", json={"karar": "onayla", "not": "Uygun."})
    kayit = db.scalar(select(IslemKaydi).where(IslemKaydi.islem == "izin_cevap"))
    assert kayit.yeni == "onaylandi" and "Uygun." in kayit.neden and kayit.kullanici_id is not None
