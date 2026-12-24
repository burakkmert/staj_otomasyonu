"""Hoca ekranlarının arka ucu (app.hoca_api): roller, başvuru listesi, inceleme, karar, geç başvuru.

Kararlar (18 Aralık 2026): danışman ve staj bürosu salt okunur görür, belge açamaz; karar yalnızca
komisyonda. Öğrenci hoca uçlarına giremez. 23 Aralık 2026: önceden hoca izni ve özel izin kalktı;
pazartesi dışı başlangıçta öğrencinin sebebi komisyona görünür, geç başvuruya başkan istisna tanır.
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


def uye():
    return istemci_ac(eposta="uye@ornek.test")


def gonderilmis(no, okuyucu, ek2=False):
    c, bid = ornek_basvuru(no, okuyucu, ek2)
    cevap = onayla_gonder(c, bid)
    assert cevap.status_code == 200, cevap.text
    return c, bid


# --- roller -------------------------------------------------------------------------


@pytest.mark.parametrize("eposta, metin", [
    ("ogrenci1@ornek.test", "Öğrenci"),
    ("baskan@ornek.test", "Komisyon başkanı"),
    ("uye@ornek.test", "Komisyon üyesi"),
    ("danisman@ornek.test", "Danışman"),
    ("buro@ornek.test", "Staj bürosu"),
])
def test_rol_metni(eposta, metin):
    assert istemci_ac(eposta=eposta).get("/api/ben").json()["rol_metni"] == metin


@pytest.mark.parametrize("yontem, yol", [
    ("get", "/api/hoca/basvurular"),
    ("get", "/api/hoca/basvurular/1"),
    ("post", "/api/hoca/basvurular/1/karar"),
    ("post", "/api/hoca/basvurular/1/gec-istisna"),
])
def test_ogrenci_hoca_uclarina_giremez(yontem, yol):
    c = istemci_ac(1)
    cevap = getattr(c, yontem)(yol, **({"json": {"karar": "onayla"}} if yontem == "post" else {}))
    assert cevap.status_code == 403


@pytest.mark.parametrize("istemci", [danisman, buro])
def test_danisman_ve_buro_komisyondaki_basvuruyu_gormez_karar_veremez(istemci, okuyucu):
    # 23 Aralık 2026: büro yalnızca onaylananları, danışman yalnızca tamamlananları görür
    _, bid = gonderilmis("01", okuyucu)
    c = istemci()
    liste = c.get("/api/hoca/basvurular").json()
    assert liste["basvurular"] == [] and liste["karar_verebilir"] is False
    assert c.get(f"/api/hoca/basvurular/{bid}").status_code == 403
    assert c.post(f"/api/hoca/basvurular/{bid}/karar", json={"karar": "onayla"}).status_code == 403


def test_buro_onaylananlari_gorur_danisman_gormez(okuyucu):
    _, bid = gonderilmis("01", okuyucu)
    assert baskan().post(f"/api/hoca/basvurular/{bid}/karar", json={"karar": "onayla"}).status_code == 200
    b, d = buro(), danisman()
    inceleme = b.get(f"/api/hoca/basvurular/{bid}").json()
    assert inceleme["karar_verebilir"] is False and inceleme["belge_acabilir"] is False
    assert inceleme["sgk_son_gun"] == "2027-06-30"
    assert [x["id"] for x in b.get("/api/hoca/basvurular?sekme=onaylanan").json()["basvurular"]] == [bid]
    assert d.get("/api/hoca/basvurular?sekme=onaylanan").json()["basvurular"] == []
    assert d.get(f"/api/hoca/basvurular/{bid}").status_code == 403


@pytest.mark.parametrize("istemci", [danisman, buro])
def test_danisman_ve_buro_belge_acamaz_deneme_kaydedilir(istemci, okuyucu, db):
    _, bid = gonderilmis("01", okuyucu)
    belge_id = baskan().get(f"/api/hoca/basvurular/{bid}").json()["belgeler"]["EK-1"]["id"]
    cevap = istemci().get(f"/api/belgeler/{belge_id}/dosya")
    assert cevap.status_code == 403 and "komisyon" in cevap.json()["detail"]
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
    # Öğrenci sistemde başka faaliyet alanı girdi; belgede yazan tutmuyor, öğrenci "yanlış okunmuş" der
    c2, bid2 = ornek_basvuru("02", okuyucu, ek2=True, girilen_ek1={"faaliyet_alani": "Yazılım geliştirme"})
    assert c2.put(f"/api/basvurular/{bid2}/yanlis-okunmus",
                  json={"belge": "EK-1", "alan": "faaliyet_alani"}).status_code == 200
    assert onayla_gonder(c2, bid2).status_code == 200

    liste = baskan().get("/api/hoca/basvurular").json()
    satirlar = liste["basvurular"]
    assert [s["id"] for s in satirlar] == [bid2, bid1]
    assert satirlar[0]["isaretli"] and any(x.startswith('Öğrenci "Formumda doğru yazıyor, yanlış okunmuş" dedi (EK-1): Faaliyet alanı')
                                         for x in satirlar[0]["dikkat"])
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
    """Belgede net okunamayan alana öğrenci "yanlış okunmuş" derse başvuru gönderilir, hocaya işaretli gider."""
    form = next(f for f in json.loads((FORMLAR / "beklenen.json").read_text(encoding="utf-8"))["formlar"]
                if f["vaka"] == vaka and f["belge"] == "EK-1")
    cevap = beklenenden_cevap(form, EK1)
    cevap["alanlar"][alan]["emin"] = "hayir"
    b = form["basvuru"]
    c = istemci_ac(eposta=b["ogrenci"])
    bid = basvur(c, date.fromisoformat(b["baslangic"]), b["cumartesi"]).json()["id"]
    # Öğrenci bilgiyi sistemde girdi (ücretsiz; mühendis 3 bilgisayar), belgede net okunamadı
    girilen = json.loads(json.dumps(cevap))
    girilen["alanlar"][alan] = {"durum": "dolu", "emin": "evet",
                                "deger": "H" if alan == "ucret_aliyor_mu" else "3 (Bilgisayar)"}
    assert yukle_dosya(c, bid, "EK-1", (FORMLAR / form["dosya"]).read_bytes(), girilen=girilen).status_code == 202
    okuma_isi.bekleyenleri_isle(okuyucu=SahteOkuyucu(lambda belge, tanim: cevap))
    # Bilgi sistemde girildi; belgede net okunamadığı için öğrenci görür ve "yanlış okunmuş" der
    assert onayla_gonder(c, bid).status_code == 409
    assert c.put(f"/api/basvurular/{bid}/yanlis-okunmus", json={"belge": "EK-1", "alan": alan}).status_code == 200
    gonder = onayla_gonder(c, bid)
    assert gonder.status_code == 200, gonder.text

    satir = baskan().get("/api/hoca/basvurular").json()["basvurular"][0]
    assert satir["id"] == bid and satir["isaretli"]
    assert satir["dikkat"] == [f'Öğrenci "Formumda doğru yazıyor, yanlış okunmuş" dedi (EK-1): {etiket} '
                               f'(sistemde: {"Hayır" if alan == "ucret_aliyor_mu" else "3 (Bilgisayar)"}, '
                               'okunan: net okunamadı). Belgeye bakılmalı.']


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




# --- pazartesi dışı başlangıç ve geç başvuru (23 Aralık 2026) ----------------------------


def _sali_basvurusu(c, sebep="İşyeri 5 Temmuz'da kapalı."):
    cevap = c.post("/api/basvurular", json={"staj_turu": "yaz", "kacinci_staj": 1, "baslangic": "2027-07-06",
                                            "cumartesi": False, "baslangic_sebebi": sebep})
    assert cevap.status_code == 201, cevap.text
    return cevap.json()["id"]


def _durur(d):
    return {k["no"] for k in d["kontroller"] if k["sonuc"] == "durur"}


def test_izin_uclari_kalkti():
    b = baskan()
    assert b.get("/api/hoca/izinler").status_code == 404
    assert b.post("/api/hoca/izinler/1/cevap", json={"karar": "onayla"}).status_code == 404


def test_pazartesi_disi_sebebi_komisyona_gorunur_ve_isaretli_duser(okuyucu):
    c, bid = ornek_basvuru("01", okuyucu)
    cevap = c.put(f"/api/basvurular/{bid}/gunler", json={"kacinci_staj": 1, "baslangic": "2027-07-06",
                                                          "baslangic_sebebi": "İşyeri pazartesi kapalı."})
    assert cevap.status_code == 200, cevap.text
    d = cevap.json()
    assert d["baslangic_sebebi"] == "İşyeri pazartesi kapalı." and d["bitis"] == "2027-08-03"
    k15 = next(k for k in d["kontroller"] if k["no"] == 15)
    assert k15["sonuc"] == "hocaya_duser" and k15["dikkat"]
    assert "İşyeri pazartesi kapalı." in k15["mesaj"]
    assert 15 not in _durur(d)

    b = baskan()
    inceleme = b.get(f"/api/hoca/basvurular/{bid}").json()
    assert inceleme["baslangic_sebebi"] == "İşyeri pazartesi kapalı."
    satir = next(x for x in b.get("/api/hoca/basvurular", params={"sekme": "hepsi"}).json()["basvurular"]
                 if x["id"] == bid)
    assert satir["isaretli"] and any("İşyeri pazartesi kapalı." in m for m in satir["dikkat"])


def test_pazartesi_disi_sebepsiz_kaydedilmez():
    c = istemci_ac(4)
    cevap = c.post("/api/basvurular", json={"staj_turu": "yaz", "kacinci_staj": 1, "baslangic": "2027-07-06"})
    assert cevap.status_code == 422
    assert cevap.json()["detail"]["kod"] == "sebep_gerekli"
    assert "Sebebini yazman gerekiyor" in cevap.json()["detail"]["mesaj"]


def test_pazartesi_secilince_sebep_silinir():
    c = istemci_ac(4)
    bid = _sali_basvurusu(c)
    d = c.put(f"/api/basvurular/{bid}/gunler", json={"kacinci_staj": 1, "baslangic": "2027-07-05"}).json()
    assert d["baslangic_sebebi"] is None


def test_inceleme_sgk_listesi_son_gunu(okuyucu):
    _, bid = gonderilmis("01", okuyucu)
    b = baskan()
    assert b.get(f"/api/hoca/basvurular/{bid}").json()["sgk_son_gun"] == "2027-06-30"
    satir = b.get("/api/hoca/basvurular").json()["basvurular"][0]
    assert satir["sgk_son_gun"] == "2027-06-30"


def test_donem_kapaninca_gonderilemez_ozel_izin_yok(okuyucu):
    c, bid = ornek_basvuru("01", okuyucu)
    saat.bugunu_ayarla(date(2027, 7, 17))           # 15 Temmuz ilan, 17 Temmuz 00:00'da kapandı
    cevap = onayla_gonder(c, bid)
    assert cevap.status_code == 409
    assert any(e.startswith("18. madde") and "gönderilemez" in e for e in cevap.json()["detail"]["engeller"])
    d = detay(c, bid)
    assert 18 in _durur(d) and "gec_basvuru_izni_istenebilir" not in d
    assert c.post(f"/api/basvurular/{bid}/gec-basvuru-izni", json={"aciklama": "x"}).status_code == 404


def test_ilan_edilen_son_gunden_sonraki_gun_gonderilebilir(okuyucu):
    c, bid = ornek_basvuru("01", okuyucu)
    saat.bugunu_ayarla(date(2027, 7, 16))
    assert onayla_gonder(c, bid).status_code == 200


def _gec_basvuru(okuyucu):
    """EK-1 5 Temmuz başlangıcından 9 gün önce (26 Haziran) yüklenir: geç başvuru."""
    saat.bugunu_ayarla(date(2027, 6, 26))
    return ornek_basvuru("01", okuyucu)


def test_gec_basvuru_gonderilir_ogrenci_uyarilir_komisyona_isaretli(okuyucu):
    c, bid = _gec_basvuru(okuyucu)
    d = detay(c, bid)
    assert d["gec_basvuru"]
    k54 = next(k for k in d["kontroller"] if k["no"] == 54)
    assert k54["sonuc"] == "hocaya_duser" and k54["dikkat"] and "geçersiz sayılabilir" in k54["mesaj"]
    assert onayla_gonder(c, bid).status_code == 200
    satir = baskan().get("/api/hoca/basvurular").json()["basvurular"][0]
    assert satir["isaretli"] and any("Geç başvuru" in m for m in satir["dikkat"])


def test_zamaninda_basvuru_gec_sayilmaz(okuyucu):
    c, bid = ornek_basvuru("01", okuyucu)        # 1 Haziran: 5 Temmuz'dan 34 gün önce
    d = detay(c, bid)
    assert not d["gec_basvuru"]
    assert next(k for k in d["kontroller"] if k["no"] == 54)["sonuc"] == "gecti"


def test_baskan_gec_basvuruya_istisna_tanir_ogrenci_gormez(okuyucu, db):
    c, bid = _gec_basvuru(okuyucu)
    onayla_gonder(c, bid)
    once = detay(c, bid)
    b = baskan()
    assert b.get(f"/api/hoca/basvurular/{bid}").json()["istisna_taninabilir"]
    cevap = b.post(f"/api/hoca/basvurular/{bid}/gec-istisna", json={"not": "Belgeyle kanıtladı."})
    assert cevap.status_code == 200, cevap.text
    inceleme = cevap.json()
    assert inceleme["gec_istisna"]["not"] == "Belgeyle kanıtladı." and not inceleme["istisna_taninabilir"]
    satir = b.get("/api/hoca/basvurular").json()["basvurular"][0]
    assert not any("Geç başvuru" in m for m in satir["dikkat"])
    assert "Geç başvuru: komisyon istisna tanıdı." in satir["rutin"]
    # Öğrencinin gördüğü değişmez
    sonra = detay(c, bid)
    assert "gec_istisna" not in sonra and sonra["gec_basvuru"] == once["gec_basvuru"]
    assert sonra["kontroller"] == once["kontroller"]
    kayit = db.scalar(select(IslemKaydi).where(IslemKaydi.islem == "gec_istisna"))
    assert "Belgeyle kanıtladı." in kayit.neden and kayit.kullanici_id is not None
    # İkinci kez tanınmaz
    assert b.post(f"/api/hoca/basvurular/{bid}/gec-istisna", json={}).status_code == 409


def test_gec_olmayan_basvuruya_istisna_taninmaz(okuyucu):
    _, bid = gonderilmis("01", okuyucu)
    assert baskan().post(f"/api/hoca/basvurular/{bid}/gec-istisna", json={}).status_code == 409


@pytest.mark.parametrize("istemci", [uye, danisman, buro])
def test_danisman_ve_buro_istisna_taniyamaz(istemci, okuyucu):
    # İstisnayı yalnızca başkan tanır; komisyon üyesi de tanıyamaz
    _, bid = _gec_basvuru(okuyucu)
    assert istemci().post(f"/api/hoca/basvurular/{bid}/gec-istisna", json={}).status_code == 403


# --- komisyon üyesi (23 Aralık 2026) -------------------------------------------------------------


def test_komisyon_uyesi_belge_acar_ve_onaylar_tek_karar_yeter(okuyucu, db):
    _, bid = gonderilmis("01", okuyucu)
    c = uye()
    inceleme = c.get(f"/api/hoca/basvurular/{bid}").json()
    assert inceleme["belge_acabilir"] and inceleme["karar_verebilir"]
    assert c.get(f"/api/belgeler/{inceleme['belgeler']['EK-1']['id']}/dosya").status_code == 200
    d = c.post(f"/api/hoca/basvurular/{bid}/karar", json={"karar": "onayla"}).json()
    assert d["durum"] == "onaylandi"                     # başkanın ayrıca onayı gerekmez
    assert d["gecmis"][-1]["rol"] == "Komisyon üyesi"
    assert baskan().post(f"/api/hoca/basvurular/{bid}/karar", json={"karar": "onayla"}).status_code == 409


def test_panel_yalnizca_baskanda():
    assert uye().get("/api/yonetim/panel").status_code == 403
    assert baskan().get("/api/yonetim/panel").status_code == 200


# --- geri çekme ve kilit -------------------------------------------------------------------------


def test_ogrenci_inceleme_baslamadan_geri_ceker_ve_yeniden_gonderir(okuyucu, db):
    c, bid = gonderilmis("01", okuyucu)
    d = detay(c, bid)
    assert d["geri_cekilebilir"] and not d["incelemede"]
    cevap = c.post(f"/api/basvurular/{bid}/geri-cek")
    assert cevap.status_code == 200, cevap.text
    assert cevap.json()["durum"] == "onay_bekliyor" and not cevap.json()["geri_cekilebilir"]
    kayit = db.scalar(select(IslemKaydi).where(IslemKaydi.islem == "geri_cekildi"))
    assert kayit is not None and kayit.basvuru_id == bid
    assert baskan().get("/api/hoca/basvurular").json()["basvurular"] == []
    assert onayla_gonder(c, bid).status_code == 200
    assert detay(c, bid)["durum"] == "komisyonda"


def test_incelemeye_alininca_kilitlenir(okuyucu, db):
    c, bid = gonderilmis("01", okuyucu)
    h = uye()
    assert h.get(f"/api/hoca/basvurular/{bid}").json()["incelemeye_alinabilir"]
    d = h.post(f"/api/hoca/basvurular/{bid}/incelemeye-al").json()
    assert d["incelemeye_alinabilir"] is False and d["inceleme_kilidi"]["kim"] == "Komisyon Üyesi (deneme)"
    assert any(g["neden"] and "incelemeye aldı" in g["neden"] for g in d["gecmis"])
    assert h.post(f"/api/hoca/basvurular/{bid}/incelemeye-al").status_code == 409
    o = detay(c, bid)
    assert o["incelemede"] and not o["geri_cekilebilir"]
    cevap = c.post(f"/api/basvurular/{bid}/geri-cek")
    assert cevap.status_code == 409 and "geri çekemezsin" in cevap.json()["detail"]["mesaj"]
    assert db.scalar(select(IslemKaydi).where(IslemKaydi.islem == "incelemeye_alindi")).kullanici_id is not None
    satir = baskan().get("/api/hoca/basvurular").json()["basvurular"][0]
    assert satir["incelemede"] is True


def test_duzeltme_sonrasi_yeniden_gonderimde_kilit_kalkar(okuyucu):
    c, bid = gonderilmis("01", okuyucu)
    h = baskan()
    h.post(f"/api/hoca/basvurular/{bid}/incelemeye-al")
    h.post(f"/api/hoca/basvurular/{bid}/karar", json={"karar": "duzeltme", "gerekce": "Adresi tam yaz."})
    assert c.post(f"/api/basvurular/{bid}/gonder").status_code == 200
    assert detay(c, bid)["geri_cekilebilir"] is True


def test_gonderilmemis_basvuru_geri_cekilemez_ve_incelemeye_alinamaz(okuyucu):
    c, bid = ornek_basvuru("01", okuyucu)
    assert c.post(f"/api/basvurular/{bid}/geri-cek").status_code == 409
    assert baskan().post(f"/api/hoca/basvurular/{bid}/incelemeye-al").status_code == 409


@pytest.mark.parametrize("istemci", [danisman, buro])
def test_danisman_ve_buro_incelemeye_alamaz(istemci, okuyucu):
    _, bid = gonderilmis("01", okuyucu)
    assert istemci().post(f"/api/hoca/basvurular/{bid}/incelemeye-al").status_code == 403


# --- iptal ve tarih değişikliği talepleri ---------------------------------------------------------


_BASKAN = {}


def _onaylanmis(okuyucu):
    """Onaylanmış başvuru. Başkan istemcisi _BASKAN["h"]'de: aynı testte ikinci giriş kodu istenmesin."""
    c, bid = gonderilmis("01", okuyucu)                  # 5 Temmuz - 2 Ağustos
    _BASKAN["h"] = h = baskan()
    assert h.post(f"/api/hoca/basvurular/{bid}/karar", json={"karar": "onayla"}).status_code == 200
    return c, bid


def test_talep_yalnizca_onaylanmis_basvuruda(okuyucu):
    c, bid = gonderilmis("01", okuyucu)
    assert detay(c, bid)["talep_edilebilir"] is False
    cevap = c.post(f"/api/basvurular/{bid}/talepler", json={"tur": "iptal", "sebep": "Vazgeçtim."})
    assert cevap.status_code == 409


@pytest.mark.parametrize("sebep", ["", "   "])
def test_talep_sebepsiz_olmaz(sebep, okuyucu):
    c, bid = _onaylanmis(okuyucu)
    cevap = c.post(f"/api/basvurular/{bid}/talepler", json={"tur": "iptal", "sebep": sebep})
    assert cevap.status_code == 422


def test_iptal_talebi_kabul_edilir(okuyucu, db):
    c, bid = _onaylanmis(okuyucu)
    d = c.post(f"/api/basvurular/{bid}/talepler", json={"tur": "iptal", "sebep": "İşyeri stajı kaldırdı."}).json()
    assert d["talep_edilebilir"] is False and d["talepler"][0]["durum"] == "bekliyor"
    # Bekleyen talep varken ikincisi açılmaz
    assert c.post(f"/api/basvurular/{bid}/talepler", json={"tur": "iptal", "sebep": "Yine."}).status_code == 409
    h = uye()
    satir = h.get("/api/hoca/basvurular?sekme=onaylanan").json()["basvurular"][0]
    assert "Öğrencinin talebi bekliyor" in satir["dikkat"]
    talep_id = h.get(f"/api/hoca/basvurular/{bid}").json()["talepler"][0]["id"]
    sonuc = h.post(f"/api/hoca/talepler/{talep_id}/karar", json={"karar": "kabul"})
    assert sonuc.status_code == 200, sonuc.text
    assert sonuc.json()["durum"] == "iptal"
    o = detay(c, bid)
    assert o["talepler"][0]["durum"] == "kabul" and o["talepler"][0]["karar_veren"] == "Komisyon Üyesi (deneme)"
    islemler = {k.islem for k in db.scalars(select(IslemKaydi).where(IslemKaydi.basvuru_id == bid))}
    assert {"talep", "talep_karari"} <= islemler


def test_tarih_degisikligi_kabul_edilince_gunler_yeniden_hesaplanir(okuyucu):
    c, bid = _onaylanmis(okuyucu)
    d = c.post(f"/api/basvurular/{bid}/talepler",
               json={"tur": "tarih", "sebep": "İşyeri bir hafta erteledi.", "yeni_baslangic": "2027-07-12"}).json()
    talep = d["talepler"][0]
    assert talep["tur_metni"] == "Tarih değişikliği" and talep["yeni_baslangic"] == "2027-07-12"
    h = _BASKAN["h"]
    talep_id = h.get(f"/api/hoca/basvurular/{bid}").json()["talepler"][0]["id"]
    sonuc = h.post(f"/api/hoca/talepler/{talep_id}/karar", json={"karar": "kabul"}).json()
    assert sonuc["durum"] == "onaylandi"
    assert sonuc["baslangic"] == "2027-07-12" and sonuc["bitis"] > "2027-08-02"
    assert detay(c, bid)["baslangic"] == "2027-07-12"


def test_tarih_degisikligi_kurala_uymayan_gun_reddedilir(okuyucu):
    c, bid = _onaylanmis(okuyucu)
    cevap = c.post(f"/api/basvurular/{bid}/talepler",
                   json={"tur": "tarih", "sebep": "Erteleme.", "yeni_baslangic": "2027-07-10"})    # cumartesi
    assert cevap.status_code in (409, 422)
    cevap = c.post(f"/api/basvurular/{bid}/talepler", json={"tur": "tarih", "sebep": "Erteleme."})
    assert cevap.status_code == 422


def test_talep_reddi_gerekce_ister_ve_basvuru_degismez(okuyucu):
    c, bid = _onaylanmis(okuyucu)
    c.post(f"/api/basvurular/{bid}/talepler", json={"tur": "iptal", "sebep": "Vazgeçtim."})
    h = _BASKAN["h"]
    talep_id = h.get(f"/api/hoca/basvurular/{bid}").json()["talepler"][0]["id"]
    assert h.post(f"/api/hoca/talepler/{talep_id}/karar", json={"karar": "ret"}).status_code == 422
    d = h.post(f"/api/hoca/talepler/{talep_id}/karar", json={"karar": "ret", "not": "Staj yarın başlıyor."}).json()
    assert d["durum"] == "onaylandi"
    o = detay(c, bid)
    assert o["talepler"][0]["durum"] == "ret" and o["talepler"][0]["karar_notu"] == "Staj yarın başlıyor."
    assert o["talep_edilebilir"] is True                 # yeni talep açılabilir
    assert h.post(f"/api/hoca/talepler/{talep_id}/karar", json={"karar": "kabul"}).status_code == 409


@pytest.mark.parametrize("istemci", [danisman, buro])
def test_danisman_ve_buro_talebe_karar_veremez(istemci, okuyucu):
    c, bid = _onaylanmis(okuyucu)
    c.post(f"/api/basvurular/{bid}/talepler", json={"tur": "iptal", "sebep": "Vazgeçtim."})
    talep_id = _BASKAN["h"].get(f"/api/hoca/basvurular/{bid}").json()["talepler"][0]["id"]
    assert istemci().post(f"/api/hoca/talepler/{talep_id}/karar", json={"karar": "kabul"}).status_code == 403


# --- danışman: OBS işareti -----------------------------------------------------------------------


def _tamamlanmis(db, bid, sonuc="basarili"):
    """Komisyonun stajı kapatmış hâli (akışın kendisi test_staj_sonu.py'de)."""
    from app.modeller import Basvuru
    b = db.get(Basvuru, bid)
    b.durum, b.staj_sonucu, b.kabul_gun = "tamamlandi", sonuc, 20 if sonuc == "basarili" else None
    db.commit()


def test_danisman_tamamlanan_staji_gorur_ve_obs_isaretler(okuyucu, db):
    _, bid = _onaylanmis(okuyucu)
    _tamamlanmis(db, bid)
    h = danisman()
    liste = h.get("/api/hoca/basvurular?sekme=hepsi").json()["basvurular"]
    assert [b["id"] for b in liste] == [bid] and liste[0]["obs_islendi"] is None
    inceleme = h.get(f"/api/hoca/basvurular/{bid}").json()
    assert inceleme["obs_isaretlenebilir"] and not inceleme["belge_acabilir"]
    d = h.post(f"/api/hoca/basvurular/{bid}/obs").json()
    assert d["obs"]["kim"] == "Danışman Hoca (deneme)" and d["obs_isaretlenebilir"] is False
    assert h.post(f"/api/hoca/basvurular/{bid}/obs").status_code == 409
    assert db.scalar(select(IslemKaydi).where(IslemKaydi.islem == "obs_islendi")).basvuru_id == bid


def test_danisman_basarisiz_staji_gormez(okuyucu, db):
    _, bid = _onaylanmis(okuyucu)
    _tamamlanmis(db, bid, sonuc="basarisiz")
    assert danisman().get("/api/hoca/basvurular?sekme=hepsi").json()["basvurular"] == []
    assert danisman().get(f"/api/hoca/basvurular/{bid}").status_code in (403, 404)


def test_obs_isareti_yalnizca_danismanda_ve_tamamlananda(okuyucu, db):
    _, bid = _onaylanmis(okuyucu)
    assert danisman().post(f"/api/hoca/basvurular/{bid}/obs").status_code == 409
    _tamamlanmis(db, bid)
    assert _BASKAN["h"].post(f"/api/hoca/basvurular/{bid}/obs").status_code == 403
    assert buro().post(f"/api/hoca/basvurular/{bid}/obs").status_code == 403
