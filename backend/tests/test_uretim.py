"""Üretim ortamı (ORTAM=uretim): uydurma hesap açılmaz, sabit test kodu çalışmaz, giriş kodu terminale
yazılmaz, hata ayrıntısı ve API belgesi kullanıcıya gösterilmez; ayar denetimi unutulan değerleri bulur."""

import logging

import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app import baslangic_verisi, giris
from app.bildirim.saglayici import GunlukGonderici, Mesaj, eposta_gondericisi, sahte
from app.bildirim.saglayici.smtp import SmtpGonderici
from app.bildirim.saglayici.temel import GonderimHatasi
from app.modeller import Bildirim, Kullanici, Rol
from app.uretim_denetimi import HATA, denetle
from app.yapilandirma import Yapilandirma, uydurma_adres_mi, yapilandirma

OGRENCI = "202313709099@ogr.balikesir.edu.tr"


@pytest.fixture
def ortam(monkeypatch):
    """Ortam değişkenlerini değiştirip yapılandırmayı yeniden okur; testten sonra eski haline döner."""

    def ayarla(**degerler: str):
        for ad, deger in degerler.items():
            monkeypatch.setenv(ad, deger)
        yapilandirma.cache_clear()

    yield ayarla
    monkeypatch.undo()
    yapilandirma.cache_clear()


# --- uydurma hesaplar ------------------------------------------------------------------------------


def _hesaplar(db) -> list[Kullanici]:
    return list(db.scalars(select(Kullanici)))


def test_uretimde_uydurma_hesap_acilmaz_yalnizca_baskan(ortam, db):
    ortam(ORTAM="uretim", BASKAN_EPOSTA="Baskan.Hoca@balikesir.edu.tr")
    baslangic_verisi.yukle(db)
    db.commit()
    hesaplar = _hesaplar(db)
    assert [(k.eposta, k.rol, k.ad_soyad) for k in hesaplar] == [
        ("baskan.hoca@balikesir.edu.tr", Rol.baskan, "Komisyon Başkanı")]
    assert not any("ornek.test" in k.eposta for k in hesaplar)


@pytest.mark.parametrize("adres", ["baskan@ornek.test", "", "baskan@example.com"])
def test_uretimde_uydurma_baskan_adresiyle_hesap_acilmaz(ortam, db, adres, capsys):
    ortam(ORTAM="uretim", BASKAN_EPOSTA=adres)
    baslangic_verisi.yukle(db)
    db.commit()
    assert _hesaplar(db) == []
    assert "başkan hesabı açılmadı" in capsys.readouterr().out


def test_uretimde_iki_kez_calisinca_ayni_sonuc(ortam, db):
    ortam(ORTAM="uretim", BASKAN_EPOSTA="baskan.hoca@balikesir.edu.tr")
    for _ in range(2):
        baslangic_verisi.yukle(db)
        db.commit()
    assert db.scalar(select(func.count()).select_from(Kullanici)) == 1


def test_gelistirmede_uydurma_hesaplar_acilir(ortam, db):
    ortam(ORTAM="gelistirme", BASKAN_EPOSTA="baskan@ornek.test")
    baslangic_verisi.yukle(db)
    db.commit()
    epostalar = {k.eposta for k in _hesaplar(db)}
    assert {"baskan@ornek.test", "uye@ornek.test", "ogrenci1@ornek.test"} <= epostalar


def test_uydurma_adres_tanima():
    for adres in ("a@ornek.test", "a@x.test", "a@example.com", "a@mail.example.org", "a@localhost", "bos"):
        assert uydurma_adres_mi(adres), adres
    for adres in ("ceng@balikesir.edu.tr", "a@ogr.balikesir.edu.tr", "hesap@gmail.com"):
        assert not uydurma_adres_mi(adres), adres


# --- giriş kodu --------------------------------------------------------------------------------------


def _kod_iste(istemci):
    cevap = istemci.post("/api/giris/kod-iste", json={"eposta": OGRENCI})
    assert cevap.status_code == 200, cevap.text


def test_uretimde_e2e_kodu_calismaz(ortam, istemci, monkeypatch):
    ortam(ORTAM="uretim", E2E_GIRIS_KODU="246810", OGRENCI_ALAN_ADLARI="ogr.balikesir.edu.tr",
          BILDIRIM_EPOSTA="sahte")
    monkeypatch.setattr(giris.secrets, "randbelow", lambda _: 135791)
    _kod_iste(istemci)
    assert istemci.post("/api/giris/kod-gir", json={"eposta": OGRENCI, "kod": "246810"}).status_code == 400
    assert istemci.post("/api/giris/kod-gir", json={"eposta": OGRENCI, "kod": "135791"}).status_code == 200


def test_uretimde_giris_kodu_terminale_degil_epostaya_gider(ortam, istemci, monkeypatch, caplog):
    ortam(ORTAM="uretim", OGRENCI_ALAN_ADLARI="ogr.balikesir.edu.tr", BILDIRIM_EPOSTA="sahte")
    monkeypatch.setattr(giris.secrets, "randbelow", lambda _: 135791)
    with caplog.at_level(logging.DEBUG):
        _kod_iste(istemci)
    assert "135791" not in caplog.text
    (mesaj,) = sahte.GIDENLER["eposta"]
    assert mesaj.alici == OGRENCI and "135791" in mesaj.metin


def test_uretimde_eposta_ayarsizsa_kod_terminale_yazilmaz(ortam, istemci, monkeypatch, caplog, db):
    """E-posta unutulmuşsa (BILDIRIM_EPOSTA=gunluk) kod günlüğe düşmez; gönderim hata olarak kaydedilir."""
    ortam(ORTAM="uretim", OGRENCI_ALAN_ADLARI="ogr.balikesir.edu.tr", BILDIRIM_EPOSTA="gunluk")
    monkeypatch.setattr(giris.secrets, "randbelow", lambda _: 135791)
    with caplog.at_level(logging.DEBUG):
        _kod_iste(istemci)
    assert "135791" not in caplog.text
    assert "E-posta ayarlı değil" in caplog.text
    kayit = db.scalar(select(Bildirim).where(Bildirim.tur == "giris_kodu"))
    assert kayit.durum == "hata" and "135791" not in (kayit.metin + (kayit.hata or ""))


def test_gunluk_gonderici_uretimde_metni_yazmaz(ortam, caplog):
    ortam(ORTAM="uretim", BILDIRIM_EPOSTA="gunluk")
    g = eposta_gondericisi()
    assert isinstance(g, GunlukGonderici) and not g.metni_yaz
    with caplog.at_level(logging.DEBUG), pytest.raises(GonderimHatasi):
        g.gonder(Mesaj("a@balikesir.edu.tr", "Konu", "Gizli metin 424242"))
    assert "424242" not in caplog.text


# --- hata ayrıntısı ve API belgesi ----------------------------------------------------------------------


def test_beklenmeyen_hatanin_ayrintisi_gosterilmez(caplog):
    from app.main import GENEL_HATA, app

    def patla():
        raise RuntimeError("gizli-ayrinti: postgresql://staj:parola@db")

    app.add_api_route("/api/deneme-hata", patla)
    try:
        with TestClient(app, raise_server_exceptions=False) as c, caplog.at_level(logging.ERROR):
            cevap = c.get("/api/deneme-hata")
    finally:
        app.router.routes = [r for r in app.router.routes if getattr(r, "path", "") != "/api/deneme-hata"]
    assert cevap.status_code == 500
    assert cevap.json() == {"detail": GENEL_HATA}
    assert "gizli-ayrinti" not in cevap.text and "Traceback" not in cevap.text
    assert "gizli-ayrinti" in caplog.text          # ayrıntı yalnızca sunucu günlüğünde


@pytest.mark.parametrize("adres", ["/docs", "/redoc", "/openapi.json"])
def test_uretimde_api_belgesi_kapali(ortam, istemci, adres):
    ortam(ORTAM="uretim")
    assert istemci.get(adres).status_code == 404


def test_gelistirmede_api_belgesi_acik(istemci):
    assert istemci.get("/docs").status_code == 200
    assert istemci.get("/openapi.json").status_code == 200


def test_uretimde_saglik_ucu_calisir(ortam, istemci):
    ortam(ORTAM="uretim")
    cevap = istemci.get("/api/saglik")
    assert cevap.status_code == 200 and cevap.json()["ortam"] == "uretim"


# --- e-posta ayarları -------------------------------------------------------------------------------


def test_gonderen_bossa_smtp_hesabindan_gelir():
    a = Yapilandirma(jwt_gizli_anahtar="x", bildirim_gonderen="", smtp_kullanici="hesap@gmail.com", _env_file=None)
    assert a.gonderen == "Staj Komisyonu <hesap@gmail.com>"
    b = Yapilandirma(jwt_gizli_anahtar="x", bildirim_gonderen="Komisyon <k@balikesir.edu.tr>", _env_file=None)
    assert b.gonderen == "Komisyon <k@balikesir.edu.tr>"


def test_varsayilan_komisyon_adresi_ve_push_iletisim(monkeypatch):
    for ad in ("KOMISYON_EPOSTA", "VAPID_ILETISIM"):
        monkeypatch.delenv(ad, raising=False)
    a = Yapilandirma(jwt_gizli_anahtar="x", _env_file=None)
    assert a.komisyon_eposta == "ceng@balikesir.edu.tr"
    assert a.vapid_iletisim_adresi == "mailto:ceng@balikesir.edu.tr"


def test_smtp_message_id_gonderenin_alan_adindan(monkeypatch):
    import smtplib

    gidenler = []

    class SahteSmtp:
        def __init__(self, *a, **k):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def starttls(self):
            pass

        def login(self, *a):
            pass

        def send_message(self, m):
            gidenler.append(m)

    monkeypatch.setattr(smtplib, "SMTP", SahteSmtp)
    SmtpGonderici("smtp.gmail.com", 587, "Staj Komisyonu <hesap@gmail.com>", "hesap@gmail.com", "x", tls=True).gonder(
        Mesaj("a@balikesir.edu.tr", "Konu", "Metin"))
    assert gidenler[0]["Message-ID"].endswith("@gmail.com>")
    assert "ornek" not in gidenler[0].as_string()


# --- ayar denetimi --------------------------------------------------------------------------------


def _uretim_ayari(**degisen) -> Yapilandirma:
    ayar = dict(
        ortam="uretim", jwt_gizli_anahtar="j" * 48, staj_sifreleme_anahtari=Fernet.generate_key().decode(),
        bildirim_eposta="smtp", smtp_sunucu="smtp.gmail.com", smtp_port=587, smtp_tls=True,
        smtp_kullanici="hesap@gmail.com", smtp_sifre="uygulama-sifresi", bildirim_gonderen="",
        baskan_eposta="baskan.hoca@balikesir.edu.tr", komisyon_eposta="ceng@balikesir.edu.tr",
        izinli_alan_adlari="balikesir.edu.tr,ogr.balikesir.edu.tr", site_adresi="https://staj.1.2.3.4.sslip.io",
        okuma_saglayici="gemini", staj_gemini_key="anahtar", bildirim_push="kapali", e2e_giris_kodu="",
        sahte_bugun="", _env_file=None,
    )
    ayar.update(degisen)
    return Yapilandirma(**ayar)


def test_denetim_dogru_ayarda_sorun_bulmaz():
    assert denetle(_uretim_ayari()) == []


@pytest.mark.parametrize("degisen, aranan", [
    ({"ortam": "gelistirme"}, "ORTAM=uretim"),
    ({"jwt_gizli_anahtar": "kisa"}, "JWT_GIZLI_ANAHTAR"),
    ({"staj_sifreleme_anahtari": ""}, "STAJ_SIFRELEME_ANAHTARI"),
    ({"staj_sifreleme_anahtari": "bozuk"}, "Fernet"),
    ({"bildirim_eposta": "gunluk"}, "E-posta ayarlı değil"),
    ({"smtp_sunucu": "mailpit"}, "E-posta ayarlı değil"),
    ({"baskan_eposta": "baskan@ornek.test"}, "BASKAN_EPOSTA"),
    ({"izinli_alan_adlari": "balikesir.edu.tr,ornek.test"}, "ornek.test"),
    ({"smtp_kullanici": "staj@ornek.test"}, "BILDIRIM_GONDEREN"),
    ({"staj_gemini_key": ""}, "STAJ_GEMINI_KEY"),
    ({"bildirim_push": "webpush"}, "VAPID"),
])
def test_denetim_hatalari_bulur(degisen, aranan):
    sorunlar = denetle(_uretim_ayari(**degisen))
    assert any(s == HATA and aranan in m for s, m in sorunlar), sorunlar


def test_denetim_gizli_degerleri_yazdirmaz():
    ayar = _uretim_ayari(staj_sifreleme_anahtari="bozuk-gizli-deger", jwt_gizli_anahtar="kisa-gizli")
    metin = " ".join(m for _, m in denetle(ayar))
    assert "bozuk-gizli-deger" not in metin and "kisa-gizli" not in metin


def test_denetim_uyarilari(capsys):
    sorunlar = denetle(_uretim_ayari(site_adresi="http://1.2.3.4", e2e_giris_kodu="246810",
                                     komisyon_eposta="k@ornek.test"))
    assert {s for s, _ in sorunlar} == {"UYARI"}
    assert len(sorunlar) == 3
