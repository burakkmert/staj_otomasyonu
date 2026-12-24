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
from app.uretim_denetimi import HATA, UYARI, denetle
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


def test_gonderen_her_zaman_smtp_hesabi():
    a = Yapilandirma(jwt_gizli_anahtar="x", bildirim_gonderen="", smtp_kullanici="hesap@gmail.com", _env_file=None)
    assert a.gonderen == "Staj Yönetim Sistemi <hesap@gmail.com>"
    assert a.gonderen_uyarisi is None
    # Farklı bir gönderen yazılmışsa yok sayılır, uyarı verilir
    b = Yapilandirma(jwt_gizli_anahtar="x", bildirim_gonderen="Komisyon <k@balikesir.edu.tr>",
                     smtp_kullanici="hesap@gmail.com", _env_file=None)
    assert b.gonderen == "Staj Yönetim Sistemi <hesap@gmail.com>"
    assert "k@balikesir.edu.tr" in b.gonderen_uyarisi and "hesap@gmail.com" in b.gonderen_uyarisi
    # Aynı adres (büyük-küçük harf farkı) uyarı değil
    c = Yapilandirma(jwt_gizli_anahtar="x", bildirim_gonderen="Ad <Hesap@Gmail.com>",
                     smtp_kullanici="hesap@gmail.com", _env_file=None)
    assert c.gonderen_uyarisi is None


def test_gonderen_kullanici_adres_degilse_bildirim_gonderenden():
    # Gönderim servisi (kullanıcı adı "apikey") ya da Mailpit (kullanıcı yok)
    a = Yapilandirma(jwt_gizli_anahtar="x", smtp_kullanici="apikey",
                     bildirim_gonderen="Eski Ad <bildirim@staj.ornek.edu.tr>", _env_file=None)
    assert a.gonderen == "Staj Yönetim Sistemi <bildirim@staj.ornek.edu.tr>"
    assert a.gonderen_uyarisi is None


def test_komisyon_adresi_from_a_yazilmaz_reply_to_ya_yazilir():
    a = Yapilandirma(jwt_gizli_anahtar="x", smtp_kullanici="", bildirim_gonderen="",
                     komisyon_eposta="ceng@balikesir.edu.tr", _env_file=None)
    assert a.gonderen == "" and "balikesir" not in a.gonderen
    b = Yapilandirma(jwt_gizli_anahtar="x", smtp_kullanici="hesap@gmail.com",
                     komisyon_eposta="ceng@balikesir.edu.tr", _env_file=None)
    assert b.yanit_adresi == "ceng@balikesir.edu.tr"
    c = Yapilandirma(jwt_gizli_anahtar="x", smtp_kullanici="hesap@gmail.com",
                     komisyon_eposta="hesap@gmail.com", _env_file=None)
    assert c.yanit_adresi is None


def test_varsayilan_komisyon_adresi_ve_push_iletisim(monkeypatch):
    for ad in ("KOMISYON_EPOSTA", "VAPID_ILETISIM"):
        monkeypatch.delenv(ad, raising=False)
    a = Yapilandirma(jwt_gizli_anahtar="x", _env_file=None)
    assert a.komisyon_eposta == "ceng@balikesir.edu.tr"
    assert a.vapid_iletisim_adresi == "mailto:ceng@balikesir.edu.tr"


class _SahteSmtp:
    gidenler: list = []
    girisler: list = []

    def __init__(self, *a, **k):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def starttls(self):
        pass

    def login(self, kullanici, sifre):
        _SahteSmtp.girisler.append(kullanici)

    def send_message(self, m):
        _SahteSmtp.gidenler.append(m)


@pytest.fixture
def smtp_kaydi(monkeypatch):
    import smtplib

    _SahteSmtp.gidenler, _SahteSmtp.girisler = [], []
    monkeypatch.setattr(smtplib, "SMTP", _SahteSmtp)
    return _SahteSmtp.gidenler


def _gmail_ayari(**degisen) -> Yapilandirma:
    ayar = dict(jwt_gizli_anahtar="x", bildirim_eposta="smtp", smtp_sunucu="smtp.gmail.com", smtp_port=587,
                smtp_tls=True, smtp_kullanici="hesap@gmail.com", smtp_sifre="uygulama-sifresi",
                komisyon_eposta="ceng@balikesir.edu.tr", bildirim_gonderen="", eposta_html=False,
                _env_file=None)
    ayar.update(degisen)
    return Yapilandirma(**ayar)


def test_smtp_message_id_gonderenin_alan_adindan(smtp_kaydi):
    SmtpGonderici("smtp.gmail.com", 587, "Staj Yönetim Sistemi <hesap@gmail.com>", "hesap@gmail.com", "x",
                  tls=True).gonder(Mesaj("a@balikesir.edu.tr", "Konu", "Metin"))
    assert smtp_kaydi[0]["Message-ID"].endswith("@gmail.com>")
    assert "ornek" not in smtp_kaydi[0].as_string()


def test_smtp_iletisi_basliklari_ve_yapisi(smtp_kaydi):
    from email import message_from_bytes, policy
    from email.utils import parseaddr, parsedate_to_datetime

    eposta_gondericisi(_gmail_ayari(eposta_html=True)).gonder(Mesaj("a@ogr.balikesir.edu.tr", "Staj sistemi giriş kodunuz",
                                                    "Merhaba,\n\nKod: 123456\n\nBalıkesir Üniversitesi"))
    ileti = smtp_kaydi[0]
    for baslik in ("From", "To", "Reply-To", "Subject", "Date", "Message-ID", "MIME-Version", "Content-Type"):
        assert ileti[baslik], baslik
    assert parseaddr(str(ileti["From"])) == ("Staj Yönetim Sistemi", "hesap@gmail.com")
    assert _SahteSmtp.girisler == ["hesap@gmail.com"]        # From = giriş yapılan hesap
    assert str(ileti["Reply-To"]) == "ceng@balikesir.edu.tr"
    assert "balikesir" not in str(ileti["From"])
    assert parsedate_to_datetime(str(ileti["Date"])).utcoffset() is not None
    assert str(ileti["Message-ID"]).endswith("@gmail.com>")
    assert ileti["MIME-Version"] == "1.0"
    # EPOSTA_HTML=1 → multipart/alternative: önce düz metin, sonra aynı içeriğin HTML'i; UTF-8, quoted-printable
    assert ileti.get_content_type() == "multipart/alternative"
    duz, htm = list(ileti.iter_parts())
    assert duz.get_content_type() == "text/plain" and htm.get_content_type() == "text/html"
    assert ileti.get_boundary()
    for parca in (duz, htm):
        assert parca["MIME-Version"] is None
        assert parca.get_content_charset() == "utf-8"
        assert parca["Content-Transfer-Encoding"] == "quoted-printable"
    assert "123456" in duz.get_content() and "123456" in htm.get_content()
    assert "Balıkesir Üniversitesi" in htm.get_content() and "<a " not in htm.get_content()
    # Telden geçip geri okunabilir
    geri = message_from_bytes(ileti.as_bytes(), policy=policy.default)
    assert geri.get_body(("plain",)).get_content().startswith("Merhaba,")


def test_farkli_gonderen_yazilmissa_from_yine_smtp_hesabi(smtp_kaydi, caplog):
    from email.utils import parseaddr

    with caplog.at_level(logging.WARNING):
        g = eposta_gondericisi(_gmail_ayari(bildirim_gonderen="Komisyon <ceng@balikesir.edu.tr>"))
    g.gonder(Mesaj("a@ogr.balikesir.edu.tr", "Konu", "Metin"))
    assert parseaddr(str(smtp_kaydi[0]["From"]))[1] == "hesap@gmail.com"
    assert "SMTP_KULLANICI ile aynı değil" in caplog.text
    sorunlar = denetle(_uretim_ayari(bildirim_gonderen="Komisyon <ceng@balikesir.edu.tr>"))
    assert any(s == UYARI and "BILDIRIM_GONDEREN" in m for s, m in sorunlar)


def test_gonderen_adresi_yoksa_gonderilmez(smtp_kaydi):
    with pytest.raises(GonderimHatasi):
        SmtpGonderici("mailpit", 1025, "").gonder(Mesaj("a@b.c", "Konu", "Metin"))
    assert smtp_kaydi == []


def test_eposta_html_varsayilan_kapali_yalniz_duz_metin(smtp_kaydi, monkeypatch):
    monkeypatch.delenv("EPOSTA_HTML", raising=False)
    assert Yapilandirma(jwt_gizli_anahtar="x", _env_file=None).eposta_html is False    # varsayılan 0
    ayar = _gmail_ayari()
    eposta_gondericisi(ayar).gonder(Mesaj("a@ogr.balikesir.edu.tr", "Konu", "Giriş kodunuz: 123456"))
    ileti = smtp_kaydi[0]
    assert not ileti.is_multipart()
    assert ileti.get_content_type() == "text/plain" and ileti.get_content_charset() == "utf-8"
    assert ileti["Content-Transfer-Encoding"] == "quoted-printable"
    assert ileti["MIME-Version"] == "1.0" and ileti["Date"] and ileti["Message-ID"]
    assert "text/html" not in ileti.as_string()
    assert ileti.get_content().strip() == "Giriş kodunuz: 123456"


def test_eposta_html_ortam_degiskeniyle(monkeypatch):
    monkeypatch.setenv("EPOSTA_HTML", "1")
    assert Yapilandirma(jwt_gizli_anahtar="x", _env_file=None).eposta_html is True
    monkeypatch.setenv("EPOSTA_HTML", "0")
    assert Yapilandirma(jwt_gizli_anahtar="x", _env_file=None).eposta_html is False


def test_giris_kodu_metni():
    from datetime import timedelta

    from app.bildirim import metinler

    konu, metin = metinler.giris_kodu("123456", timedelta(minutes=10))
    assert konu == "Staj sistemi giriş kodunuz"
    assert metin == ("Giriş kodunuz: 123456\n\n"
                     "Kod 10 dakika geçerlidir ve bir kez kullanılır. Bu kodu siz istemediyseniz bu e-postayı "
                     "dikkate almayın.\n\n"
                     "Balıkesir Üniversitesi Bilgisayar Mühendisliği")
    assert "http" not in metin and "!" not in metin


def test_deneme_metni_sade():
    from app.bildirim import metinler

    konu, metin = metinler.deneme_epostasi(None)
    assert konu == "Staj Yönetim Sistemi deneme e-postası"
    assert metin.startswith("Merhaba,")
    assert "Bu isteği siz yapmadıysanız bu e-postayı dikkate almayın." in metin
    assert metin.endswith("Balıkesir Üniversitesi Bilgisayar Mühendisliği Bölümü")
    assert "http" not in metin and "!" not in metin and "..." not in metin
    assert not any(k.isupper() and len(k) > 3 for k in metin.replace(":", " ").split())


def test_eposta_deneme_goster_basliklari_yazar(smtp_kaydi, monkeypatch):
    from app import eposta_deneme

    monkeypatch.setattr(eposta_deneme, "yapilandirma", lambda: _gmail_ayari())
    monkeypatch.setattr(eposta_deneme, "eposta_gondericisi", lambda: eposta_gondericisi(_gmail_ayari()))
    monkeypatch.setattr(eposta_deneme, "eposta_yontemi", lambda: "SMTP")
    basarili, cikti = eposta_deneme.gonder("a@ogr.balikesir.edu.tr", goster=True)
    assert basarili
    for baslik in ("From:", "Reply-To:", "Date:", "Message-ID:", "MIME-Version:",
                   'text/plain; charset="utf-8"', "Content-Transfer-Encoding: quoted-printable"):
        assert baslik in cikti, baslik
    assert "text/html" not in cikti                 # EPOSTA_HTML varsayılanı 0
    assert "uygulama-sifresi" not in cikti
    basarili, cikti = eposta_deneme.gonder("a@ogr.balikesir.edu.tr")
    assert "Message-ID" not in cikti


def test_komisyon_yanit_adresi_kapatilinca_reply_to_eklenmez(smtp_kaydi, monkeypatch):
    assert _gmail_ayari().komisyon_yanit_adresi_kullan is True          # varsayılan 1
    monkeypatch.setenv("KOMISYON_YANIT_ADRESI_KULLAN", "0")
    ayar = _gmail_ayari()
    assert ayar.komisyon_yanit_adresi_kullan is False and ayar.yanit_adresi is None
    eposta_gondericisi(ayar).gonder(Mesaj("a@ogr.balikesir.edu.tr", "Konu", "Metin"))
    assert smtp_kaydi[0]["Reply-To"] is None
    assert smtp_kaydi[0]["Date"] and smtp_kaydi[0]["Message-ID"]      # öteki başlıklar yerinde


def test_eposta_deneme_yanitsiz_reply_to_eklemez(smtp_kaydi, monkeypatch):
    from app import eposta_deneme

    monkeypatch.setattr(eposta_deneme, "yapilandirma", lambda: _gmail_ayari())
    monkeypatch.setattr(eposta_deneme, "eposta_gondericisi", lambda: eposta_gondericisi(_gmail_ayari()))
    monkeypatch.setattr(eposta_deneme, "eposta_yontemi", lambda: "SMTP")
    basarili, cikti = eposta_deneme.gonder("a@ogr.balikesir.edu.tr", goster=True, yanitsiz=True)
    assert basarili
    assert smtp_kaydi[-1]["Reply-To"] is None
    assert "Reply-To" not in cikti and "From:" in cikti
    # Seçenek olmadan Reply-To yine eklenir
    eposta_deneme.gonder("a@ogr.balikesir.edu.tr")
    assert str(smtp_kaydi[-1]["Reply-To"]) == "ceng@balikesir.edu.tr"


def test_eposta_deneme_yanitsiz_smtp_degilken_onizleme(monkeypatch):
    from app import eposta_deneme

    sahte_ayar = _gmail_ayari(bildirim_eposta="sahte")
    monkeypatch.setattr(eposta_deneme, "yapilandirma", lambda: sahte_ayar)
    monkeypatch.setattr(eposta_deneme, "eposta_gondericisi", lambda: eposta_gondericisi(sahte_ayar))
    monkeypatch.setattr(eposta_deneme, "eposta_yontemi", lambda: "Sahte (test)")
    _, cikti = eposta_deneme.gonder("a@ogr.balikesir.edu.tr", goster=True, yanitsiz=True)
    assert "Reply-To" not in cikti
    _, cikti = eposta_deneme.gonder("a@ogr.balikesir.edu.tr", goster=True)
    assert "Reply-To: ceng@balikesir.edu.tr" in cikti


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
