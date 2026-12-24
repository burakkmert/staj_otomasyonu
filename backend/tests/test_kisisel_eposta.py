"""Kişisel e-postayla öğrenci girişi (24 Aralık 2026 kararı).

Okulun e-posta filtresi (Microsoft 365) dışarıdan gelen giriş kodlarını bazı öğrencilerde tutuyor. Öğrenci yine
numarasını yazar; kodu okul e-postasına (varsayılan) ya da kişisel e-postasına isteyebilir. Numaraya ilk kez
kişisel e-postayla girilince o adres numaraya bağlanır. Okul e-postasıyla hiç girmemiş öğrencinin başvurusu
komisyonda "Okul e-postası doğrulanmadı" etiketiyle görünür. Hoca hesapları sunucuda komutla her adresle açılabilir;
e-posta ulaşmazsa sunucuda acil durum kodu üretilir (kod-uret).
"""

from datetime import timedelta

import pytest
from sqlalchemy import select

from app import giris, hesap_ekle, kod_uret, saat
from app.bildirim.gonderim import _alici
from app.bildirim.saglayici import sahte
from app.modeller import GirisKodu, IslemKaydi, Kullanici, Rol
from app.yapilandirma import yapilandirma
from tests.test_basvuru import _hazirlik, istemci_ac, okuyucu  # noqa: F401
from tests.test_hoca import baskan, gonderilmis, uye

KOD = "123456"
NO = "202313709077"
NO2 = "202313709078"
OKUL = f"{NO}@ogr.balikesir.edu.tr"
KISISEL = "deneme.ogrenci@gmail.com"      # uydurma; testlerde e-posta gönderilmez (sahte gönderici)
BASKA = "baska.adres@outlook.com"


def _istek(c, numara=NO, kanal="kisisel", adres=KISISEL):
    govde = {"ogrenci_no": numara, "kanal": kanal}
    if kanal == "kisisel":
        govde["kisisel_eposta"] = adres
    return c.post("/api/giris/kod-iste", json=govde)


def _gir(c, numara=NO, kanal="kisisel", adres=KISISEL, kod=KOD):
    govde = {"ogrenci_no": numara, "kanal": kanal, "kod": kod}
    if kanal == "kisisel":
        govde["kisisel_eposta"] = adres
    return c.post("/api/giris/kod-gir", json=govde)


def _hesap(db, numara=NO) -> Kullanici:
    db.expire_all()
    return db.scalar(select(Kullanici).where(Kullanici.ogrenci_no == numara))


def _alicilar():
    return [m.alici for m in sahte.GIDENLER["eposta"]]


# --- öğrenci girişi -------------------------------------------------------------------------


def test_kisisel_epostayla_ilk_giris_hesap_acar_ve_adresi_baglar(istemci, db):
    istek = _istek(istemci)
    assert istek.status_code == 200, istek.text
    assert istek.json()["adres"] == KISISEL                     # öğrencinin yazdığı adres, tam
    assert _alicilar() == [KISISEL]                             # kod kişisel adrese gitti, okul adresine değil
    assert _gir(istemci).status_code == 200
    hesap = _hesap(db)
    assert hesap.rol == Rol.ogrenci and hesap.eposta == OKUL    # hesabın e-postası yine okul adresi
    assert hesap.kisisel_eposta == KISISEL and hesap.okul_dogrulandi is False
    assert istemci.get("/api/ben").json()["ogrenci_no"] == NO


def test_kisisel_adres_her_alan_adindan_olabilir(istemci, db):
    # IZINLI_ALAN_ADLARI yalnızca hoca hesapları ve okul adresi için: outlook.com da kabul
    assert "outlook.com" not in yapilandirma().alan_adlari
    assert _istek(istemci, adres=BASKA).status_code == 200
    assert _gir(istemci, adres=BASKA).status_code == 200
    assert _hesap(db).kisisel_eposta == BASKA


def test_ayni_kisisel_adresle_tekrar_girilir(istemci, db):
    _istek(istemci)
    _gir(istemci)
    istemci.post("/api/giris/cikis")
    assert _istek(istemci).status_code == 200
    assert _gir(istemci).status_code == 200


def test_baska_kisisel_adresle_kod_gonderilmez(istemci, db):
    _istek(istemci)
    _gir(istemci)
    sahte.sifirla()
    kod_sayisi = len(db.scalars(select(GirisKodu)).all())
    cevap = _istek(istemci, adres=BASKA)
    assert cevap.status_code == 409
    assert cevap.json()["detail"] == ("Bu numara başka bir e-postayla kayıtlı; okul e-postanızı kullanın "
                                      "ya da komisyona yazın.")
    assert _alicilar() == []
    assert len(db.scalars(select(GirisKodu)).all()) == kod_sayisi
    assert _gir(istemci, adres=BASKA).status_code == 409
    assert _hesap(db).kisisel_eposta == KISISEL


def test_baska_numaraya_bagli_adres_kullanilamaz(istemci, db):
    _istek(istemci)
    _gir(istemci)
    istemci.post("/api/giris/cikis")
    cevap = _istek(istemci, numara=NO2)
    assert cevap.status_code == 409 and "başka bir hesapta" in cevap.json()["detail"]


def test_kisisel_adrese_istenen_kod_baska_numaraya_giris_acmaz(istemci, db):
    assert _istek(istemci).status_code == 200                     # NO için, hesap henüz açılmadı
    assert _gir(istemci, numara=NO2).status_code == 400           # aynı adres + kod, başka numara
    assert _hesap(db, NO2) is None


def test_hocanin_adresi_kisisel_adres_olarak_baglanamaz(istemci):
    hesap_ekle.hesap_ekle("uye", "hoca.uydurma@gmail.com", "Uydurma Hoca")
    assert _istek(istemci, adres="hoca.uydurma@gmail.com").status_code == 409


def test_kisisel_alana_okul_adresi_yazilamaz(istemci):
    for adres in (OKUL, "biri@ogr.balikesir.edu.tr"):
        cevap = _istek(istemci, adres=adres)
        assert cevap.status_code == 400 and "Okul e-postam" in cevap.json()["detail"]


@pytest.mark.parametrize("adres", ["", "gmail.com", "a@b", "iki@@gmail.com"])
def test_gecersiz_kisisel_adres(istemci, adres):
    assert _istek(istemci, adres=adres).status_code == 400


def test_okul_epostasi_her_zaman_calisir_ve_dogrulandi_isaretler(istemci, db):
    _istek(istemci)
    _gir(istemci)
    istemci.post("/api/giris/cikis")
    sahte.sifirla()
    istek = _istek(istemci, kanal="okul")
    assert istek.status_code == 200 and istek.json()["adres"] == OKUL
    assert _alicilar() == [OKUL]
    assert _gir(istemci, kanal="okul").status_code == 200
    hesap = _hesap(db)
    assert hesap.okul_dogrulandi is True and hesap.kisisel_eposta == KISISEL   # kişisel adres bağlı kalır


def test_okul_epostasiyla_acilan_hesap_dogrulanmis(istemci, db):
    assert _istek(istemci, kanal="okul").status_code == 200
    assert _gir(istemci, kanal="okul").status_code == 200
    hesap = _hesap(db)
    assert hesap.okul_dogrulandi is True and hesap.kisisel_eposta is None


def test_kanal_yazilmazsa_okul_epostasi(istemci, db):
    assert istemci.post("/api/giris/kod-iste", json={"ogrenci_no": NO}).json()["adres"] == OKUL


def test_bildirimler_bagli_kisisel_adrese_gider(istemci, db):
    _istek(istemci)
    _gir(istemci)
    assert _alici("eposta", _hesap(db)) == KISISEL
    assert _alici("eposta", db.scalar(select(Kullanici).where(Kullanici.eposta == "ogrenci1@ornek.test"))) \
        == "ogrenci1@ornek.test"


# --- ayar: .env ve panel --------------------------------------------------------------------


def test_secenekler_varsayilan_acik(istemci):
    s = istemci.get("/api/giris/secenekler").json()
    assert s == {"kisisel_eposta": True, "okul_alan_adi": "ogr.balikesir.edu.tr"}


def test_env_kapaliyken_kisisel_giris_reddedilir(istemci, db, monkeypatch):
    monkeypatch.setattr(yapilandirma(), "kisisel_eposta_girisi", False)
    assert istemci.get("/api/giris/secenekler").json()["kisisel_eposta"] is False
    cevap = _istek(istemci)
    assert cevap.status_code == 400 and "kapalı" in cevap.json()["detail"]
    assert _alicilar() == []
    assert _istek(istemci, kanal="okul").status_code == 200         # okul e-postası çalışır


def test_panelden_kapatilir_ve_acilir(istemci, db):
    c = baskan()
    assert c.get("/api/yonetim/ogrenci-girisi").json() == {"sunucuda_acik": True, "panelde_acik": True,
                                                           "acik": True}
    assert c.post("/api/yonetim/ogrenci-girisi", json={"acik": False}).json()["acik"] is False
    assert _istek(istemci).status_code == 400
    assert istemci.get("/api/giris/secenekler").json()["kisisel_eposta"] is False
    kayit = db.scalar(select(IslemKaydi).where(IslemKaydi.islem == "kisisel_eposta_girisi"))
    assert (kayit.eski, kayit.yeni) == ("açık", "kapalı")
    c.post("/api/yonetim/ogrenci-girisi", json={"acik": True})
    assert _istek(istemci).status_code == 200


def test_env_kapaliyken_panelden_acilamaz(db, monkeypatch):
    monkeypatch.setattr(yapilandirma(), "kisisel_eposta_girisi", False)
    c = baskan()
    durum = c.post("/api/yonetim/ogrenci-girisi", json={"acik": True}).json()
    assert durum == {"sunucuda_acik": False, "panelde_acik": True, "acik": False}


def test_ogrenci_girisi_ayarini_yalnizca_baskan_degistirir():
    c = uye()
    assert c.get("/api/yonetim/ogrenci-girisi").status_code == 403
    assert c.post("/api/yonetim/ogrenci-girisi", json={"acik": False}).status_code == 403
    assert c.post("/api/yonetim/ogrenci-hesabi/kisisel-eposta-sifirla", json={"ogrenci_no": NO}).status_code == 403


# --- başkan kişisel e-postayı sıfırlar --------------------------------------------------------


def test_baskan_kisisel_epostayi_sifirlar(istemci, db):
    _istek(istemci)
    _gir(istemci)
    istemci.post("/api/giris/cikis")
    c = baskan()
    bilgi = c.get(f"/api/yonetim/ogrenci-hesabi?ogrenci_no={NO}").json()
    assert bilgi["kisisel_eposta"] == KISISEL and bilgi["okul_dogrulandi"] is False and bilgi["okul_eposta"] == OKUL
    cevap = c.post("/api/yonetim/ogrenci-hesabi/kisisel-eposta-sifirla", json={"ogrenci_no": NO})
    assert cevap.status_code == 200 and cevap.json()["kisisel_eposta"] is None
    kayit = db.scalar(select(IslemKaydi).where(IslemKaydi.islem == "kisisel_eposta_sifirlandi"))
    assert kayit.eski == KISISEL
    # Öğrenci artık yeni bir kişisel adresle girebilir
    assert _istek(istemci, adres=BASKA).status_code == 200
    assert _gir(istemci, adres=BASKA).status_code == 200
    assert _hesap(db).kisisel_eposta == BASKA


def test_sifirlamada_hesap_yoksa_ya_da_adres_bagli_degilse_hata(db):
    c = baskan()
    assert c.get(f"/api/yonetim/ogrenci-hesabi?ogrenci_no={NO}").status_code == 404
    assert c.post("/api/yonetim/ogrenci-hesabi/kisisel-eposta-sifirla",
                  json={"ogrenci_no": "202313709001"}).status_code == 400


def test_sifirlama_bekleyen_kodu_iptal_eder(istemci, db):
    _istek(istemci)
    _gir(istemci)
    istemci.post("/api/giris/cikis")
    _istek(istemci)                                                   # kod istendi, girilmedi
    baskan().post("/api/yonetim/ogrenci-hesabi/kisisel-eposta-sifirla", json={"ogrenci_no": NO})
    db.expire_all()
    assert all(k.iptal or k.kullanildi for k in db.scalars(select(GirisKodu).where(GirisKodu.eposta == KISISEL)))


# --- komisyon: "Okul e-postası doğrulanmadı" etiketi ---------------------------------------------


def test_komisyon_dogrulanmamis_hesabi_gorur(okuyucu, db):
    _, bid = gonderilmis("01", okuyucu)
    c = baskan()
    satir = c.get("/api/hoca/basvurular").json()["basvurular"][0]
    assert satir["ogrenci"]["okul_dogrulandi"] is True
    ogrenci = db.scalar(select(Kullanici).where(Kullanici.ogrenci_no == "202313709001"))
    ogrenci.okul_dogrulandi, ogrenci.kisisel_eposta = False, KISISEL
    db.commit()
    satir = c.get("/api/hoca/basvurular").json()["basvurular"][0]
    assert satir["id"] == bid and satir["ogrenci"]["okul_dogrulandi"] is False
    assert satir["isaretli"] is False or "Okul e-postası" not in " ".join(satir["dikkat"])   # bilgi, engel değil
    inceleme = c.get(f"/api/hoca/basvurular/{bid}").json()
    assert inceleme["ogrenci"]["okul_dogrulandi"] is False and inceleme["ogrenci"]["kisisel_eposta"] == KISISEL
    assert inceleme["karar_verebilir"] is True


# --- hoca hesapları -------------------------------------------------------------------------


def test_izinsiz_alan_adi_hoca_girisinde_reddedilir(istemci):
    cevap = istemci.post("/api/giris/kod-iste", json={"eposta": "biri@gmail.com"})
    assert cevap.status_code == 400
    assert _alicilar() == []


def test_izinli_alan_adindaki_hoca_girer(istemci):
    assert istemci.post("/api/giris/kod-iste", json={"eposta": "uye@ornek.test"}).status_code == 200
    assert istemci.post("/api/giris/kod-gir", json={"eposta": "uye@ornek.test", "kod": KOD}).json()["rol"] == "uye"


def test_sunucuda_kisisel_adresle_acilan_hoca_hesabi_girer(istemci, db):
    sonuc = hesap_ekle.hesap_ekle("danisman", "hoca.uydurma@gmail.com", "Uydurma Hoca")
    assert "açıldı" in sonuc and "izinli listede değil" in sonuc
    assert istemci.post("/api/giris/kod-iste", json={"eposta": "hoca.uydurma@gmail.com"}).status_code == 200
    assert _alicilar() == ["hoca.uydurma@gmail.com"]
    cevap = istemci.post("/api/giris/kod-gir", json={"eposta": "hoca.uydurma@gmail.com", "kod": KOD})
    assert cevap.json()["rol"] == "danisman"


def test_ogrencinin_kisisel_adresi_hoca_girisinden_kullanilamaz(istemci, db):
    _istek(istemci)
    _gir(istemci)
    istemci.post("/api/giris/cikis")
    sahte.sifirla()
    assert istemci.post("/api/giris/kod-iste", json={"eposta": KISISEL}).status_code == 400
    assert _alicilar() == []


def test_ogrencinin_kisisel_adresiyle_hoca_hesabi_acilmaz(istemci, db):
    _istek(istemci)
    _gir(istemci)
    with pytest.raises(ValueError, match="kişisel e-postası"):
        hesap_ekle.hesap_ekle("uye", KISISEL, "Uydurma")


# --- kod-uret: acil durum kodu ----------------------------------------------------------------


def test_kod_uret_30_dakika_tek_kullanimlik_eposta_gitmez(istemci, db, monkeypatch):
    monkeypatch.setattr(giris.secrets, "randbelow", lambda _: 654321)
    kod, aciklama = kod_uret.kod_uret("uye@ornek.test")
    assert kod == "654321" and "30 dakika" in aciklama and "E-posta gönderilmedi" in aciklama
    assert _alicilar() == []
    kayit = db.scalar(select(GirisKodu).where(GirisKodu.eposta == "uye@ornek.test"))
    assert kayit.kaynak == "komut" and kayit.kod_ozeti != kod
    assert kayit.son_gecerlilik - kayit.olusturma == timedelta(minutes=30)
    islem = db.scalar(select(IslemKaydi).where(IslemKaydi.islem == "acil_giris_kodu"))
    assert islem.yeni == "uye@ornek.test" and kod not in str(islem.ayrinti) and kod not in (islem.neden or "")

    # Giriş ekranında "kod gönder"e basılınca yeni kod üretilmez, e-posta gitmez; acil durum kodu geçer
    monkeypatch.setattr(giris.secrets, "randbelow", lambda _: 111111)
    assert istemci.post("/api/giris/kod-iste", json={"eposta": "uye@ornek.test"}).status_code == 200
    assert _alicilar() == []
    cevap = istemci.post("/api/giris/kod-gir", json={"eposta": "uye@ornek.test", "kod": kod})
    assert cevap.status_code == 200 and cevap.json()["rol"] == "uye"
    istemci.post("/api/giris/cikis")
    # Tek kullanımlık
    assert istemci.post("/api/giris/kod-gir", json={"eposta": "uye@ornek.test", "kod": kod}).status_code == 400


def test_kod_uret_30_dakika_sonra_gecersiz(istemci, db, monkeypatch):
    kod, _ = kod_uret.kod_uret("uye@ornek.test")
    simdi = saat.simdi()
    monkeypatch.setattr(saat, "simdi", lambda: simdi + timedelta(minutes=29))
    assert istemci.post("/api/giris/kod-gir", json={"eposta": "uye@ornek.test", "kod": kod}).status_code == 200
    istemci.post("/api/giris/cikis")
    monkeypatch.setattr(saat, "simdi", lambda: simdi)
    kod, _ = kod_uret.kod_uret("uye@ornek.test")
    monkeypatch.setattr(saat, "simdi", lambda: simdi + timedelta(minutes=31))
    assert istemci.post("/api/giris/kod-gir", json={"eposta": "uye@ornek.test", "kod": kod}).status_code == 400


def test_kod_uret_ogrencinin_kisisel_adresi_icin(istemci, db):
    _istek(istemci)
    _gir(istemci)
    istemci.post("/api/giris/cikis")
    kod, aciklama = kod_uret.kod_uret(KISISEL)
    assert "Kişisel e-postam" in aciklama
    assert _gir(istemci, kod=kod).status_code == 200


def test_kod_uret_bilinmeyen_adres():
    with pytest.raises(ValueError, match="kayıtlı hesap yok"):
        kod_uret.kod_uret("yok@ornek.test")


# --- yalnız kişisel e-postayla giriş (numara yazılmadan) ----------------------------------------


def _istek_e(c, adres=KISISEL):
    return c.post("/api/giris/kod-iste", json={"kanal": "kisisel", "kisisel_eposta": adres})


def _gir_e(c, adres=KISISEL, kod=KOD):
    return c.post("/api/giris/kod-gir", json={"kanal": "kisisel", "kisisel_eposta": adres, "kod": kod})


def _bagla(c):
    """NO numarasına KISISEL adresini bağlar ve çıkar."""
    assert _istek(c).status_code == 200
    assert _gir(c).status_code == 200
    c.post("/api/giris/cikis")
    sahte.sifirla()


def test_bagli_olmayan_adres_numara_ister_kod_uretmez(istemci, db):
    cevap = _istek_e(istemci)
    assert cevap.status_code == 200
    govde = cevap.json()
    assert govde["numara_gerekli"] is True
    assert govde["mesaj"] == "Bu e-posta henüz bir numaraya bağlı değil. Öğrenci numaranızı yazın."
    assert govde["adres"] == KISISEL
    assert db.scalars(select(GirisKodu)).all() == []
    assert _alicilar() == []


def test_cevap_bicimi_hep_ayni(istemci, db):
    numara_gerekli = _istek_e(istemci).json()
    _bagla(istemci)
    kod_gitti = _istek_e(istemci).json()
    okul = _istek(istemci, numara=NO2, kanal="okul").json()
    assert set(numara_gerekli) == set(kod_gitti) == set(okul)
    assert kod_gitti["numara_gerekli"] is False and okul["numara_gerekli"] is False


def test_ilk_giris_numarayla_baglanir_sonra_yalniz_epostayla_girilir(istemci, db):
    assert _istek_e(istemci).json()["numara_gerekli"] is True
    _bagla(istemci)                                                   # ikinci adım: numarayla, bugünkü kurallar
    cevap = _istek_e(istemci)
    assert cevap.status_code == 200 and cevap.json()["adres"] == KISISEL
    assert _alicilar() == [KISISEL]                                   # kod bağlı hesabın kişisel adresine
    kayit = db.scalars(select(GirisKodu).order_by(GirisKodu.id.desc())).first()
    assert kayit.eposta == KISISEL and kayit.ogrenci_no == NO
    assert _gir_e(istemci).status_code == 200
    ben = istemci.get("/api/ben").json()
    assert ben["ogrenci_no"] == NO
    assert len(db.scalars(select(Kullanici).where(Kullanici.ogrenci_no == NO)).all()) == 1   # yeni hesap açılmadı


def test_yalniz_epostada_buyuk_kucuk_harf_farketmez(istemci, db):
    _bagla(istemci)
    buyuk = "Deneme.Ogrenci@GMAIL.com"
    cevap = _istek_e(istemci, adres=buyuk)
    assert cevap.status_code == 200 and cevap.json()["numara_gerekli"] is False
    assert _alicilar() == [KISISEL]
    assert _gir_e(istemci, adres=buyuk).status_code == 200
    assert _hesap(db).kisisel_eposta == KISISEL


def test_eski_buyuk_harfli_kayit_da_bulunur(istemci, db):
    # Sütunda büyük harfle kalmış bir adres de (elle düzeltilmiş eski kayıt) aynı hesaba götürür
    _bagla(istemci)
    hesap = _hesap(db)
    hesap.kisisel_eposta = "Deneme.Ogrenci@Gmail.com"
    db.commit()
    assert _istek_e(istemci).json()["numara_gerekli"] is False
    assert _istek(istemci, numara=NO2).status_code == 409             # başka numaraya da bağlanamaz


def test_yalniz_epostada_hiz_siniri_ayni(istemci, db):
    _bagla(istemci)
    assert _istek_e(istemci).status_code == 200
    ikinci = _istek_e(istemci)
    assert ikinci.status_code == 429 and 0 < ikinci.json()["detail"]["tekrar_sn"] <= 60
    assert _istek(istemci).status_code == 429                          # numarayla istemek de aynı sınıra takılır
    assert _alicilar() == [KISISEL]


def test_numara_gerekli_durumunda_kod_girilemez(istemci, db):
    _istek_e(istemci)
    assert _gir_e(istemci).status_code == 400


def test_yalniz_epostada_baska_hesabin_adresi_reddedilir(istemci, db):
    hesap_ekle.hesap_ekle("uye", "hoca.uydurma@gmail.com", "Uydurma Hoca")
    cevap = _istek_e(istemci, adres="HOCA.uydurma@gmail.com")
    assert cevap.status_code == 409 and "başka bir hesapta" in cevap.json()["detail"]
    assert _alicilar() == []


@pytest.mark.parametrize("adres", ["", "gmail.com", "a@b", f"{NO}@ogr.balikesir.edu.tr"])
def test_yalniz_epostada_gecersiz_ya_da_okul_adresi(istemci, adres):
    assert _istek_e(istemci, adres=adres).status_code == 400


def test_yalniz_epostada_ayar_kapaliysa_reddedilir(istemci, monkeypatch):
    monkeypatch.setattr(yapilandirma(), "kisisel_eposta_girisi", False)
    cevap = _istek_e(istemci)
    assert cevap.status_code == 400 and "kapalı" in cevap.json()["detail"]


def test_sifirlaninca_yalniz_eposta_yine_numara_ister(istemci, db):
    _bagla(istemci)
    baskan().post("/api/yonetim/ogrenci-hesabi/kisisel-eposta-sifirla", json={"ogrenci_no": NO})
    assert _istek_e(istemci).json()["numara_gerekli"] is True


def test_kod_uret_kodu_yalniz_epostayla_girilir(istemci, db):
    _bagla(istemci)
    kod, _ = kod_uret.kod_uret(KISISEL)
    assert _gir_e(istemci, kod=kod).status_code == 200
