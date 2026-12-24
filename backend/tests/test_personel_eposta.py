"""Personelin kişisel e-postası: iki adresle giriş, kod yazılan adrese, sunucu komutları ve yönetim paneli.
Bütün adresler uydurmadır; testlerde e-posta gönderilmez (sahte gönderici)."""

import pytest
from sqlalchemy import select

from app import giris, hesap_ekle, kod_uret, personel_eposta
from app.bildirim.gonderim import _alici
from app.bildirim.saglayici import sahte
from app.modeller import GirisKodu, IslemKaydi, Kullanici, Rol
from tests.test_basvuru import _hazirlik  # noqa: F401
from tests.test_hoca import baskan, uye
from tests.test_kisisel_eposta import KOD, KISISEL as OGRENCI_KISISEL, _gir, _istek

UYE = "uye@ornek.test"
UYE_KISISEL = "uye.uydurma@gmail.com"
GMAIL_HOCA = "hoca.yalnizgmail@gmail.com"


def _alicilar():
    return [m.alici for m in sahte.GIDENLER["eposta"]]


def _kod_iste(c, adres):
    return c.post("/api/giris/kod-iste", json={"eposta": adres})


def _kod_gir(c, adres, kod=KOD):
    return c.post("/api/giris/kod-gir", json={"eposta": adres, "kod": kod})


def _uye(db) -> Kullanici:
    db.expire_all()
    return db.scalar(select(Kullanici).where(Kullanici.eposta == UYE))


def _kisisel_ekle(adres=UYE_KISISEL):
    return personel_eposta.komut(UYE, adres)


# --- giriş -------------------------------------------------------------------------------------


def test_kisisel_adresle_personel_girer_kod_yazilan_adrese_gider(istemci, db):
    _kisisel_ekle()
    cevap = _kod_iste(istemci, UYE_KISISEL)
    assert cevap.status_code == 200, cevap.text
    assert cevap.json()["adres"] == UYE_KISISEL
    assert _alicilar() == [UYE_KISISEL]
    giris_ = _kod_gir(istemci, UYE_KISISEL)
    assert giris_.status_code == 200 and giris_.json()["rol"] == "uye"
    assert istemci.get("/api/ben").json()["eposta"] == UYE           # aynı hesap


def test_kurum_adresi_de_calisir_kod_kurum_adresine_gider(istemci, db):
    _kisisel_ekle()
    assert _kod_iste(istemci, UYE).status_code == 200
    assert _alicilar() == [UYE]
    assert _kod_gir(istemci, UYE).json()["rol"] == "uye"


@pytest.mark.parametrize("yazilan", ["Uye.Uydurma@Gmail.com", "  UYE.UYDURMA@GMAIL.COM ", "UYE@ornek.TEST"])
def test_buyuk_kucuk_harf_farketmez(istemci, db, yazilan):
    _kisisel_ekle()
    assert _kod_iste(istemci, yazilan).status_code == 200
    assert _alicilar() == [yazilan.strip().lower()]
    assert _kod_gir(istemci, yazilan).json()["rol"] == "uye"


def test_kisisel_adrese_istenen_kod_yalnizca_o_adresle_girilir(istemci, db):
    _kisisel_ekle()
    _kod_iste(istemci, UYE_KISISEL)
    assert _kod_gir(istemci, UYE).status_code == 400                 # kurum adresinde kod yok


def test_bilinmeyen_adres_bugunku_gibi(istemci, db):
    # İzinli alan adında kayıtsız adres: aynı genel cevap, kod ve e-posta yok
    cevap = _kod_iste(istemci, "kayitsiz@balikesir.edu.tr")
    assert cevap.status_code == 200
    assert set(cevap.json()) == {"mesaj", "adres", "gecerlilik_dk", "tekrar_sn", "numara_gerekli"}
    assert cevap.json()["mesaj"] == giris.GENEL_MESAJ and cevap.json()["adres"] == "kayitsiz@balikesir.edu.tr"
    assert _alicilar() == [] and db.scalar(select(GirisKodu)) is None
    # İzinli olmayan alan adında kayıtsız adres: 400, aynı mesaj
    hata = _kod_iste(istemci, "kayitsiz@gmail.com")
    assert hata.status_code == 400
    assert hata.json()["detail"] == "Okul e-posta adresinizle giriş yapın. Öğrenciyseniz öğrenci numaranızla girin."
    assert _alicilar() == []


def test_silinen_kisisel_adresle_girilemez_bekleyen_kod_iptal(istemci, db):
    _kisisel_ekle()
    _kod_iste(istemci, UYE_KISISEL)
    assert personel_eposta.komut(UYE, "-") == f"{UYE}: kişisel e-posta silindi."
    assert _uye(db).kisisel_eposta is None
    assert all(k.iptal for k in db.scalars(select(GirisKodu).where(GirisKodu.eposta == UYE_KISISEL)))
    assert _kod_gir(istemci, UYE_KISISEL).status_code == 400
    sahte.sifirla()
    assert _kod_iste(istemci, UYE_KISISEL).status_code == 400        # artık bilinmeyen gmail adresi
    assert _alicilar() == []


def test_personelin_kisisel_adresi_ogrenci_sekmesinden_kullanilamaz(istemci, db):
    _kisisel_ekle()
    assert _istek(istemci, adres=UYE_KISISEL).status_code == 409                  # numarayla
    yalniz = istemci.post("/api/giris/kod-iste", json={"kanal": "kisisel", "kisisel_eposta": UYE_KISISEL})
    assert yalniz.status_code == 409                                              # yalnız e-postayla
    assert _alicilar() == []


def test_ogrencinin_kisisel_adresi_personel_sekmesinden_yine_kullanilamaz(istemci, db):
    _istek(istemci)
    _gir(istemci)
    istemci.post("/api/giris/cikis")
    sahte.sifirla()
    assert _kod_iste(istemci, OGRENCI_KISISEL).status_code == 400
    assert _alicilar() == []


def test_kod_uret_personelin_kisisel_adresi_icin(istemci, db):
    _kisisel_ekle()
    kod, aciklama = kod_uret.kod_uret(UYE_KISISEL)
    assert "personel" in aciklama
    assert _kod_iste(istemci, UYE_KISISEL).status_code == 200 and _alicilar() == []
    assert _kod_gir(istemci, UYE_KISISEL, kod).json()["rol"] == "uye"


def test_eposta_bildirimleri_personelin_kisisel_adresine_gider(db):
    assert _alici("eposta", _uye(db)) == UYE
    _kisisel_ekle()
    assert _alici("eposta", _uye(db)) == UYE_KISISEL


# --- yalnızca Gmail adresi olan personel (IZINLI_ALAN_ADLARI dışı) -------------------------------


def test_yalniz_gmail_adresli_personel_hesabi_acilir_ve_girer(istemci, db):
    sonuc = hesap_ekle.hesap_ekle("baskan", GMAIL_HOCA, "Gmail Hoca")
    assert "açıldı" in sonuc and "izinli listede değil" in sonuc
    assert _kod_iste(istemci, GMAIL_HOCA.upper()).status_code == 200
    assert _alicilar() == [GMAIL_HOCA]
    assert _kod_gir(istemci, GMAIL_HOCA).json()["rol"] == "baskan"


def test_hesap_ekle_kisisel_epostayla(istemci, db):
    sonuc = hesap_ekle.hesap_ekle("danisman", "yeni.danisman@ornek.test", "Yeni Danışman", "Yeni.Danisman@Gmail.com")
    assert sonuc == ("yeni.danisman@ornek.test hesabı açıldı (danisman). "
                     "Kişisel e-posta: yeni.danisman@gmail.com.")
    db.expire_all()
    hesap = db.scalar(select(Kullanici).where(Kullanici.eposta == "yeni.danisman@ornek.test"))
    assert hesap.kisisel_eposta == "yeni.danisman@gmail.com" and hesap.rol == Rol.danisman
    kayit = db.scalar(select(IslemKaydi).where(IslemKaydi.islem == "personel_kisisel_eposta"))
    assert kayit.yeni == "yeni.danisman@gmail.com" and kayit.kullanici_id is None
    assert _kod_iste(istemci, "yeni.danisman@gmail.com").status_code == 200
    assert _kod_gir(istemci, "yeni.danisman@gmail.com").json()["rol"] == "danisman"


def test_hesap_ekle_gecersiz_kisisel_adreste_hesap_acilmaz(db):
    with pytest.raises(ValueError, match="başka bir hesapta"):
        hesap_ekle.hesap_ekle("uye", "yeni.uye@ornek.test", "Yeni Üye", "danisman@ornek.test")
    db.expire_all()
    assert db.scalar(select(Kullanici).where(Kullanici.eposta == "yeni.uye@ornek.test")) is None


def test_hesap_ekle_kisisel_adresi_olmadan_var_olani_degistirmez(db):
    _kisisel_ekle()
    hesap_ekle.hesap_ekle("uye", UYE, None)
    assert _uye(db).kisisel_eposta == UYE_KISISEL


def test_baska_personelin_kisisel_adresiyle_hesap_acilmaz(db):
    _kisisel_ekle()
    with pytest.raises(ValueError, match="başka bir hesabın kişisel e-postası"):
        hesap_ekle.hesap_ekle("danisman", UYE_KISISEL, "Uydurma")


# --- personel-eposta komutu: denetimler --------------------------------------------------------


@pytest.mark.parametrize("adres, mesaj", [
    ("adres-degil", "Geçerli bir e-posta"),
    ("202313709001@ogr.balikesir.edu.tr", "Öğrenci okul adresi"),
    (UYE, "kurum e-postası"),
    ("danisman@ornek.test", "başka bir hesapta"),
])
def test_kisisel_adres_denetimleri(db, adres, mesaj):
    with pytest.raises(ValueError, match=mesaj):
        _kisisel_ekle(adres)
    assert _uye(db).kisisel_eposta is None


def test_ogrencinin_kisisel_adresi_personele_yazilamaz(istemci, db):
    _istek(istemci)
    _gir(istemci)
    with pytest.raises(ValueError, match="başka bir hesapta"):
        _kisisel_ekle(OGRENCI_KISISEL)


def test_komut_bilinmeyen_ya_da_ogrenci_hesabi(db):
    with pytest.raises(ValueError, match="personel hesabı yok"):
        personel_eposta.komut("kimse@ornek.test", UYE_KISISEL)
    with pytest.raises(ValueError, match="personel hesabı yok"):
        personel_eposta.komut("ogrenci1@ornek.test", UYE_KISISEL)


def test_komut_islem_kaydi_ve_degisiklik_yok(db):
    assert _kisisel_ekle() == f"{UYE}: kişisel e-posta {UYE_KISISEL} olarak kaydedildi."
    assert _kisisel_ekle(UYE_KISISEL.upper()) == f"{UYE}: değişiklik yok."
    kayitlar = db.scalars(select(IslemKaydi).where(IslemKaydi.islem == "personel_kisisel_eposta")).all()
    assert len(kayitlar) == 1 and kayitlar[0].eski is None and kayitlar[0].yeni == UYE_KISISEL


# --- yönetim paneli ----------------------------------------------------------------------------


def test_panel_personel_listesi(db):
    _kisisel_ekle()
    liste = baskan().get("/api/yonetim/personel").json()
    assert all(p["rol"] != "ogrenci" for p in liste)
    satir = next(p for p in liste if p["eposta"] == UYE)
    assert satir["kisisel_eposta"] == UYE_KISISEL and satir["rol"] == "uye"


def test_panelde_baskan_degistirir_ve_siler(istemci, db):
    c = baskan()
    uye_id = _uye(db).id
    cevap = c.post("/api/yonetim/personel/kisisel-eposta", json={"kullanici_id": uye_id, "kisisel_eposta": " Uye.Uydurma@gmail.com "})
    assert cevap.status_code == 200 and cevap.json()["kisisel_eposta"] == UYE_KISISEL
    kayit = db.scalar(select(IslemKaydi).where(IslemKaydi.islem == "personel_kisisel_eposta"))
    baskan_id = db.scalar(select(Kullanici.id).where(Kullanici.eposta == "baskan@ornek.test"))
    assert kayit.kullanici_id == baskan_id and kayit.yeni == UYE_KISISEL
    assert kayit.ayrinti == {"personel_id": uye_id}
    assert _kod_iste(istemci, UYE_KISISEL).status_code == 200
    # Silme: boş adres
    cevap = c.post("/api/yonetim/personel/kisisel-eposta", json={"kullanici_id": uye_id, "kisisel_eposta": ""})
    assert cevap.status_code == 200 and cevap.json()["kisisel_eposta"] is None
    db.expire_all()
    assert all(k.iptal for k in db.scalars(select(GirisKodu).where(GirisKodu.eposta == UYE_KISISEL)))
    sil = db.scalars(select(IslemKaydi).where(IslemKaydi.islem == "personel_kisisel_eposta")
                     .order_by(IslemKaydi.id.desc())).first()
    assert sil.eski == UYE_KISISEL and sil.yeni is None


def test_panelde_hatali_adres_400_ogrenci_hesabi_404(db):
    c = baskan()
    uye_id = _uye(db).id
    cevap = c.post("/api/yonetim/personel/kisisel-eposta", json={"kullanici_id": uye_id, "kisisel_eposta": "danisman@ornek.test"})
    assert cevap.status_code == 400 and "başka bir hesapta" in cevap.json()["detail"]
    ogrenci_id = db.scalar(select(Kullanici.id).where(Kullanici.eposta == "ogrenci1@ornek.test"))
    assert c.post("/api/yonetim/personel/kisisel-eposta",
                  json={"kullanici_id": ogrenci_id, "kisisel_eposta": "x@gmail.com"}).status_code == 404
    assert _uye(db).kisisel_eposta is None


def test_panel_personel_uclari_yalnizca_baskanda(db):
    c = uye()
    assert c.get("/api/yonetim/personel").status_code == 403
    assert c.post("/api/yonetim/personel/kisisel-eposta",
                  json={"kullanici_id": _uye(db).id, "kisisel_eposta": UYE_KISISEL}).status_code == 403
