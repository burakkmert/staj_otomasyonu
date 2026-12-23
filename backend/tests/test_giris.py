"""Giriş testleri: kod, deneme hakkı, süreler, JWT çerezi ve roller."""

from datetime import date, timedelta

import pytest
from pydantic import SecretStr
from sqlalchemy import select

from app import giris, saat
from app.baslangic_verisi import yukle
from app.modeller import GirisKodu, Kullanici, Rol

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


def test_kayitsiz_personel_alan_adina_ayni_mesaj_doner_kod_uretilmez(istemci, db):
    cevap = istemci.post("/api/giris/kod-iste", json={"eposta": "yok@balikesir.edu.tr"})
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
    assert donemler.json()[0]["acilis"] == "2027-06-01"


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


# --- Kendiliğinden öğrenci hesabı ---------------------------------------------

YENI = "yeni.ogrenci@ornek.test"


def _kullanici(eposta):
    from app.veritabani import OturumYap

    with OturumYap() as db:
        return db.scalar(select(Kullanici).where(Kullanici.eposta == eposta))


def test_kayitsiz_ogrenci_hesabi_kod_dogrulaninca_acilir(istemci, sabit_kod):
    istemci.post("/api/giris/kod-iste", json={"eposta": YENI})
    assert _kullanici(YENI) is None          # kod istemek hesap açmaz

    cevap = istemci.post("/api/giris/kod-gir", json={"eposta": YENI, "kod": sabit_kod})
    assert cevap.status_code == 200
    assert cevap.json()["rol"] == "ogrenci"
    assert cevap.json()["profil_eksik"] is True
    assert _kullanici(YENI).rol == Rol.ogrenci


def test_yanlis_kodla_hesap_acilmaz(istemci, sabit_kod):
    istemci.post("/api/giris/kod-iste", json={"eposta": YENI})
    istemci.post("/api/giris/kod-gir", json={"eposta": YENI, "kod": "000000"})
    assert _kullanici(YENI) is None


def test_istekteki_rol_dikkate_alinmaz(istemci, sabit_kod):
    istemci.post("/api/giris/kod-iste", json={"eposta": YENI, "rol": "baskan"})
    cevap = istemci.post(
        "/api/giris/kod-gir", json={"eposta": YENI, "kod": sabit_kod, "rol": "baskan"}
    )
    assert cevap.json()["rol"] == "ogrenci"
    assert istemci.get("/api/yonetim/donemler").status_code == 403


def test_ogr_alan_adi_ogrenci_hesabi_acar(istemci, sabit_kod):
    eposta = "deneme@ogr.balikesir.edu.tr"
    assert _giris(istemci, eposta, sabit_kod).json()["rol"] == "ogrenci"


def test_personel_alan_adinda_hesap_kendiliginden_acilmaz(istemci, sabit_kod):
    eposta = "yeni.hoca@balikesir.edu.tr"
    istemci.post("/api/giris/kod-iste", json={"eposta": eposta})
    cevap = istemci.post("/api/giris/kod-gir", json={"eposta": eposta, "kod": sabit_kod})
    assert cevap.status_code == 400
    assert _kullanici(eposta) is None


def test_ilk_giriste_profil_doldurulur(istemci, sabit_kod):
    _giris(istemci, YENI, sabit_kod)
    assert istemci.get("/api/ben").json()["profil_eksik"] is True

    profil = {"ad_soyad": "Yeni Uydurma", "ogrenci_no": "2023000099", "telefon": "0555 000 00 99"}
    cevap = istemci.put("/api/ben/profil", json=profil)
    assert cevap.status_code == 200
    assert cevap.json()["profil_eksik"] is False
    assert istemci.get("/api/ben").json()["ad_soyad"] == "Yeni Uydurma"

    # Bilgiler bir kez dolunca bu uç noktadan değişmez.
    assert istemci.put("/api/ben/profil", json=profil).status_code == 409


def test_profil_bos_alan_kabul_etmez(istemci, sabit_kod):
    _giris(istemci, YENI, sabit_kod)
    cevap = istemci.put("/api/ben/profil", json={"ad_soyad": "  ", "ogrenci_no": "1", "telefon": "1"})
    assert cevap.status_code == 422


def test_baskan_profil_doldurmaz(istemci, sabit_kod):
    _giris(istemci, BASKAN, sabit_kod)
    profil = {"ad_soyad": "X", "ogrenci_no": "1", "telefon": "1"}
    assert istemci.put("/api/ben/profil", json=profil).status_code == 403


# --- Profil: telefon değişir, ad soyad ve öğrenci no kilitli ----------------------

PROFIL = {"ad_soyad": "Yeni Uydurma", "ogrenci_no": "2023000099", "telefon": "0555 000 00 99"}


def test_ogrenci_telefonunu_degistirebilir(istemci, sabit_kod):
    _giris(istemci, YENI, sabit_kod)
    istemci.put("/api/ben/profil", json=PROFIL)
    cevap = istemci.put("/api/ben/telefon", json={"telefon": "0555 000 00 98"})
    assert cevap.status_code == 200
    assert istemci.get("/api/ben").json()["telefon"] == "0555 000 00 98"


def test_ad_soyad_ve_ogrenci_no_ilk_giristen_sonra_kilitli(istemci, sabit_kod):
    _giris(istemci, YENI, sabit_kod)
    istemci.put("/api/ben/profil", json=PROFIL)
    degisik = {**PROFIL, "ad_soyad": "Başka Ad", "ogrenci_no": "2023000100"}
    cevap = istemci.put("/api/ben/profil", json=degisik)
    assert cevap.status_code == 409
    assert "komisyon başkanı" in cevap.json()["detail"]
    ben = istemci.get("/api/ben").json()
    assert (ben["ad_soyad"], ben["ogrenci_no"]) == ("Yeni Uydurma", "2023000099")


def test_bos_telefon_kabul_edilmez(istemci, sabit_kod):
    _giris(istemci, YENI, sabit_kod)
    assert istemci.put("/api/ben/telefon", json={"telefon": "   "}).status_code == 422


def test_baskan_telefon_ucunu_kullanamaz(istemci, sabit_kod):
    _giris(istemci, BASKAN, sabit_kod)
    assert istemci.put("/api/ben/telefon", json={"telefon": "1"}).status_code == 403


@pytest.fixture
def e2e_kodu(monkeypatch):
    """Uçtan uca testlerin sabit kodu; testten sonra yapılandırma eski haline döner."""
    from app.yapilandirma import yapilandirma

    def ayarla(ortam: str):
        monkeypatch.setenv("E2E_GIRIS_KODU", "246810")
        monkeypatch.setenv("ORTAM", ortam)
        yapilandirma.cache_clear()

    yield ayarla
    monkeypatch.undo()
    yapilandirma.cache_clear()


def test_e2e_kodu_gelistirmede_gecerli(istemci, e2e_kodu):
    e2e_kodu("gelistirme")
    assert _giris(istemci, OGRENCI, "246810").status_code == 200


def test_e2e_kodu_uretimde_yok_sayilir(istemci, e2e_kodu, monkeypatch):
    e2e_kodu("uretim")
    monkeypatch.setattr(giris.secrets, "randbelow", lambda _: 135791)
    assert _giris(istemci, OGRENCI, "246810").status_code == 400


# --- öğrenci numarasıyla giriş (23 Aralık 2026) ----------------------------------------------------

YENI_NO = "202313709099"


def _numarayla(istemci, numara, kod):
    cevap = istemci.post("/api/giris/kod-iste", json={"ogrenci_no": numara})
    assert cevap.status_code == 200, cevap.text
    return cevap, istemci.post("/api/giris/kod-gir", json={"ogrenci_no": numara, "kod": kod})


def test_numarayla_hesap_acilir_kod_numara_adresine_gider(istemci, sabit_kod, db):
    istek, giris_ = _numarayla(istemci, YENI_NO, sabit_kod)
    # Kod bekleme ekranının bilgileri
    assert istek.json()["adres"] == f"{YENI_NO}@ogr.balikesir.edu.tr"
    assert istek.json()["gecerlilik_dk"] == 10 and istek.json()["tekrar_sn"] == 60
    assert db.scalar(select(GirisKodu)).eposta == f"{YENI_NO}@ogr.balikesir.edu.tr"
    assert giris_.status_code == 200 and giris_.json()["rol"] == "ogrenci"
    ben = istemci.get("/api/ben").json()
    assert ben["ogrenci_no"] == YENI_NO and ben["eposta"] == f"{YENI_NO}@ogr.balikesir.edu.tr"
    assert ben["profil_eksik"] is True


def test_numarasi_kayitli_ogrenci_kayitli_adresiyle_girer(istemci, sabit_kod):
    istek, giris_ = _numarayla(istemci, "202313709001", sabit_kod)       # ogrenci1@ornek.test
    assert istek.json()["adres"] == "og•••@ornek.test"                   # kayıtlı adres gizlenir
    assert giris_.status_code == 200
    assert istemci.get("/api/ben").json()["eposta"] == OGRENCI


@pytest.mark.parametrize("numara", ["2023137090", "20231370900a", "2023137090011"])
def test_numara_12_haneli_olmali(istemci, numara):
    cevap = istemci.post("/api/giris/kod-iste", json={"ogrenci_no": numara})
    assert cevap.status_code == 400 and "12 haneli" in cevap.json()["detail"]


def test_tekrar_gonderme_geri_sayimi(istemci, saat_kontrol):
    istemci.post("/api/giris/kod-iste", json={"ogrenci_no": YENI_NO})
    saat_kontrol(seconds=15)
    cevap = istemci.post("/api/giris/kod-iste", json={"ogrenci_no": YENI_NO})
    assert cevap.status_code == 429 and cevap.json()["detail"]["tekrar_sn"] == 45
    # Ekran bekleme kutusunu açabilsin diye adres ve geçerlilik de gelir
    assert cevap.json()["detail"]["adres"] == f"{YENI_NO}@ogr.balikesir.edu.tr"
    assert cevap.json()["detail"]["gecerlilik_dk"] == 10


def test_kullanilan_koddan_sonra_beklemeden_yeni_kod_istenir(istemci, sabit_kod):
    _numarayla(istemci, YENI_NO, sabit_kod)
    istemci.post("/api/giris/cikis")
    assert istemci.post("/api/giris/kod-iste", json={"ogrenci_no": YENI_NO}).status_code == 200


def test_numarayla_acilan_hesapta_numara_degistirilemez(istemci, sabit_kod):
    _numarayla(istemci, YENI_NO, sabit_kod)
    profil = {"ad_soyad": "Yeni Uydurma", "ogrenci_no": "202313709098", "telefon": "0555 000 00 99"}
    assert istemci.put("/api/ben/profil", json=profil).status_code == 422
    profil["ogrenci_no"] = YENI_NO
    assert istemci.put("/api/ben/profil", json=profil).status_code == 200


def test_komisyon_e_postayla_girer(istemci, sabit_kod):
    assert _giris(istemci, "uye@ornek.test", sabit_kod).json()["rol"] == "uye"


# --- Microsoft ile giriş (OIDC) --------------------------------------------------------------------


@pytest.fixture
def microsoft(monkeypatch):
    from app import microsoft_giris
    from app.yapilandirma import yapilandirma

    y = yapilandirma()
    monkeypatch.setattr(y, "ms_giris_kiraci", "ornek-kiraci")
    monkeypatch.setattr(y, "ms_giris_istemci_id", "istemci-123")
    monkeypatch.setattr(y, "ms_giris_istemci_sirri", SecretStr("uydurma-sir"))
    durum = {"icerik": {}}
    monkeypatch.setattr(microsoft_giris, "kodu_token_yap", lambda kod: f"token-{kod}")

    def dogrula(token, nonce):
        assert token == "token-abc"
        return {**durum["icerik"], "nonce": nonce}

    monkeypatch.setattr(microsoft_giris, "id_token_dogrula", dogrula)
    return durum


def test_microsoft_ayari_yoksa_dugme_gorunmez(istemci):
    assert istemci.get("/api/giris/secenekler").json() == {"microsoft": False}
    assert istemci.get("/api/giris/microsoft", follow_redirects=False).status_code == 404


def _microsoft_giris(istemci):
    bas = istemci.get("/api/giris/microsoft", follow_redirects=False)
    assert bas.status_code == 303
    adres = bas.headers["location"]
    assert adres.startswith("https://login.microsoftonline.com/ornek-kiraci/oauth2/v2.0/authorize?")
    assert "client_id=istemci-123" in adres and "uydurma-sir" not in adres
    durum = adres.split("state=")[1].split("&")[0]
    return istemci.get(f"/api/giris/microsoft/donus?code=abc&state={durum}", follow_redirects=False)


def test_microsoft_ile_ogrenci_hesabi_acilir(istemci, microsoft):
    assert istemci.get("/api/giris/secenekler").json() == {"microsoft": True}
    microsoft["icerik"] = {"preferred_username": f"{YENI_NO}@ogr.balikesir.edu.tr"}
    donus = _microsoft_giris(istemci)
    assert donus.status_code == 303 and donus.headers["location"] == "/basvurum"
    ben = istemci.get("/api/ben").json()
    assert ben["rol"] == "ogrenci" and ben["ogrenci_no"] == YENI_NO


def test_microsoft_ile_komisyon_girer(istemci, microsoft):
    microsoft["icerik"] = {"email": "BASKAN@ornek.test"}
    donus = _microsoft_giris(istemci)
    assert donus.headers["location"] == "/hoca/basvurular"
    assert istemci.get("/api/ben").json()["rol"] == "baskan"


def test_microsoft_kayitsiz_personel_giremez(istemci, microsoft):
    microsoft["icerik"] = {"email": "yeni.hoca@balikesir.edu.tr"}
    donus = _microsoft_giris(istemci)
    assert donus.headers["location"].startswith("/giris?hata=")
    assert istemci.get("/api/ben").status_code == 401


def test_microsoft_state_uyusmazsa_reddedilir(istemci, microsoft):
    microsoft["icerik"] = {"email": OGRENCI}
    istemci.get("/api/giris/microsoft", follow_redirects=False)
    donus = istemci.get("/api/giris/microsoft/donus?code=abc&state=baska", follow_redirects=False)
    assert donus.headers["location"] == "/giris?hata=microsoft_durum"
    assert istemci.get("/api/ben").status_code == 401
