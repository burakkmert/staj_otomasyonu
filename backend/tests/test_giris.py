"""Giriş testleri: kod, deneme hakkı, süreler, JWT çerezi ve roller."""

from datetime import date, timedelta

import pytest
from sqlalchemy import select

from app import giris, saat
from app.baslangic_verisi import yukle
from app.modeller import GirisKodu

OGRENCI = "ogrenci1@ornek.test"
BASKAN = "baskan@ornek.test"


@pytest.fixture(autouse=True)
def _veri(db):
    yukle(db)
    db.commit()


@pytest.fixture
def saat_kontrol(monkeypatch):
    """Testte saati ileri almak için."""
    durum = {"simdi": saat.simdi()}
    monkeypatch.setattr(saat, "simdi", lambda: durum["simdi"])

    def ilerlet(**sure):
        durum["simdi"] += timedelta(**sure)

    return ilerlet


@pytest.fixture
def sabit_kod(monkeypatch):
    monkeypatch.setattr(giris.secrets, "randbelow", lambda _: 123456)
    return "123456"


def _giris(istemci, eposta, kod):
    assert istemci.post("/api/giris/kod-iste", json={"eposta": eposta}).status_code == 200
    return istemci.post("/api/giris/kod-gir", json={"eposta": eposta, "kod": kod})


def test_dogru_kodla_giris_ve_httponly_cerez(istemci, sabit_kod):
    cevap = _giris(istemci, OGRENCI, sabit_kod)
    assert cevap.status_code == 200
    assert cevap.json()["rol"] == "ogrenci"
    cerez = cevap.headers["set-cookie"].lower()
    assert "httponly" in cerez and "max-age=28800" in cerez   # 8 saat

    assert istemci.get("/api/ben").json()["eposta"] == OGRENCI


def test_kod_veritabaninda_acik_durmaz(istemci, db, sabit_kod):
    istemci.post("/api/giris/kod-iste", json={"eposta": OGRENCI})
    kayit = db.scalar(select(GirisKodu))
    assert kayit.kod_ozeti != sabit_kod
    assert len(kayit.kod_ozeti) == 64


def test_kod_6_haneli(istemci, monkeypatch, db):
    monkeypatch.setattr(giris.secrets, "randbelow", lambda _: 42)
    istemci.post("/api/giris/kod-iste", json={"eposta": OGRENCI})
    assert db.scalar(select(GirisKodu)).kod_ozeti == giris.kod_ozeti("000042")


def test_izinsiz_alan_adi_reddedilir(istemci):
    cevap = istemci.post("/api/giris/kod-iste", json={"eposta": "biri@gmail.com"})
    assert cevap.status_code == 400


def test_kayitsiz_kullaniciya_ayni_mesaj_doner_kod_uretilmez(istemci, db):
    cevap = istemci.post("/api/giris/kod-iste", json={"eposta": "yok@ornek.test"})
    assert cevap.status_code == 200
    assert cevap.json()["mesaj"] == giris.GENEL_MESAJ
    assert db.scalar(select(GirisKodu)) is None


def test_bes_yanlista_kod_iptal_olur(istemci, sabit_kod):
    istemci.post("/api/giris/kod-iste", json={"eposta": OGRENCI})
    for i in range(5):
        cevap = istemci.post("/api/giris/kod-gir", json={"eposta": OGRENCI, "kod": "000000"})
        assert cevap.status_code == 400
    assert "iptal" in cevap.json()["detail"]
    # Doğru kod bile artık geçmez
    cevap = istemci.post("/api/giris/kod-gir", json={"eposta": OGRENCI, "kod": sabit_kod})
    assert cevap.status_code == 400


def test_kod_10_dakika_sonra_gecersiz(istemci, sabit_kod, saat_kontrol):
    istemci.post("/api/giris/kod-iste", json={"eposta": OGRENCI})
    saat_kontrol(minutes=10, seconds=1)
    cevap = istemci.post("/api/giris/kod-gir", json={"eposta": OGRENCI, "kod": sabit_kod})
    assert cevap.status_code == 400


def test_kod_10_dakika_icinde_gecerli(istemci, sabit_kod, saat_kontrol):
    istemci.post("/api/giris/kod-iste", json={"eposta": OGRENCI})
    saat_kontrol(minutes=9, seconds=59)
    cevap = istemci.post("/api/giris/kod-gir", json={"eposta": OGRENCI, "kod": sabit_kod})
    assert cevap.status_code == 200


def test_yeni_kod_en_erken_60_saniye_sonra(istemci, saat_kontrol):
    assert istemci.post("/api/giris/kod-iste", json={"eposta": OGRENCI}).status_code == 200
    saat_kontrol(seconds=59)
    assert istemci.post("/api/giris/kod-iste", json={"eposta": OGRENCI}).status_code == 429
    saat_kontrol(seconds=1)
    assert istemci.post("/api/giris/kod-iste", json={"eposta": OGRENCI}).status_code == 200


def test_yeni_kod_gelince_eskisi_gecmez(istemci, monkeypatch, saat_kontrol):
    monkeypatch.setattr(giris.secrets, "randbelow", lambda _: 111111)
    istemci.post("/api/giris/kod-iste", json={"eposta": OGRENCI})
    saat_kontrol(seconds=60)
    monkeypatch.setattr(giris.secrets, "randbelow", lambda _: 222222)
    istemci.post("/api/giris/kod-iste", json={"eposta": OGRENCI})

    eski = istemci.post("/api/giris/kod-gir", json={"eposta": OGRENCI, "kod": "111111"})
    assert eski.status_code == 400
    yeni = istemci.post("/api/giris/kod-gir", json={"eposta": OGRENCI, "kod": "222222"})
    assert yeni.status_code == 200


def test_kod_bir_kez_kullanilir(istemci, sabit_kod):
    assert _giris(istemci, OGRENCI, sabit_kod).status_code == 200
    tekrar = istemci.post("/api/giris/kod-gir", json={"eposta": OGRENCI, "kod": sabit_kod})
    assert tekrar.status_code == 400


def test_oturum_8_saat_sonra_biter(istemci, sabit_kod, saat_kontrol):
    _giris(istemci, OGRENCI, sabit_kod)
    # JWT'nin süresi gerçek saate göre doğrulanır; süresi dolmuş bir jeton üretip deneyelim.
    saat_kontrol(hours=-8, seconds=-1)
    from app.modeller import Kullanici
    from app.veritabani import OturumYap

    with OturumYap() as db:
        kullanici = db.scalar(select(Kullanici).where(Kullanici.eposta == OGRENCI))
    istemci.cookies.clear()
    istemci.cookies.set(giris.CEREZ_ADI, giris.jwt_uret(kullanici))
    assert istemci.get("/api/ben").status_code == 401


def test_girissiz_istek_reddedilir(istemci):
    assert istemci.get("/api/ben").status_code == 401


def test_sahte_jeton_reddedilir(istemci):
    istemci.cookies.set(giris.CEREZ_ADI, "sahte.jeton.degeri")
    assert istemci.get("/api/ben").status_code == 401


def test_ogrenci_baskan_sayfasina_giremez(istemci, sabit_kod):
    _giris(istemci, OGRENCI, sabit_kod)
    assert istemci.get("/api/yonetim/donemler").status_code == 403


def test_baskan_yonetim_sayfasina_girer(istemci, sabit_kod):
    cevap = _giris(istemci, BASKAN, sabit_kod)
    assert cevap.json()["rol"] == "baskan"
    donemler = istemci.get("/api/yonetim/donemler")
    assert donemler.status_code == 200
    assert donemler.json()[0]["acilis"] == "2027-05-24"


def test_cikis_cerezi_siler(istemci, sabit_kod):
    _giris(istemci, OGRENCI, sabit_kod)
    istemci.post("/api/giris/cikis")
    assert istemci.get("/api/ben").status_code == 401


# --- Geliştirme ayarı: "bugün" -------------------------------------------------


def test_bugun_gelistirmede_ayarlanabilir(istemci):
    cevap = istemci.put("/api/gelistirme/bugun", json={"bugun": "2027-06-01"})
    assert cevap.json()["bugun"] == "2027-06-01"
    assert saat.bugun() == date(2027, 6, 1)
    istemci.put("/api/gelistirme/bugun", json={"bugun": None})
    assert saat.bugun() == date.today()


def test_bugun_uretimde_ayarlanamaz(istemci, monkeypatch):
    from app.yapilandirma import yapilandirma

    monkeypatch.setattr(yapilandirma(), "ortam", "uretim")
    assert istemci.put("/api/gelistirme/bugun", json={"bugun": "2027-06-01"}).status_code == 404
    with pytest.raises(PermissionError):
        saat.bugunu_ayarla(date(2027, 6, 1))
    assert saat.bugun() == date.today()
