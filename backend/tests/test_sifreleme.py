"""TC kimlik no ve IBAN şifreleme (app.sifreleme) ve göçü (e4f7a9c1b250).

Veritabanındaki ham değer şifreli olmalı, uygulama düz değerle çalışmalı, ekrana gizlenmiş
gitmeli. Anahtar yoksa ya da yanlışsa düz yazılmamalı, hata verilmeli.
"""

import importlib.util
from pathlib import Path

import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from cryptography.fernet import Fernet
from pydantic import SecretStr
from sqlalchemy import select, text

from app import okuma_isi, sifreleme
from app.modeller import IslemKaydi, Okuma, Onay
from app.veritabani import motor
from app.yapilandirma import yapilandirma
from tests.test_basvuru import FORMLAR, _hazirlik, detay, okuyucu, onayla_gonder, ornek_basvuru  # noqa: F401

TC_01 = "10000071368"
IBAN_02 = "TR849999900000000000012345"


def _ham(sorgu: str, **p):
    with motor.connect() as b:
        return b.execute(text(sorgu), p).all()


@pytest.fixture
def anahtarsiz(monkeypatch):
    monkeypatch.setattr(yapilandirma(), "staj_sifreleme_anahtari", SecretStr(""))


# --- yardımcılar --------------------------------------------------------------------


def test_sifrele_coz_gidip_gelir():
    s = sifreleme.sifrele(TC_01)
    assert s.startswith(sifreleme.ONEK) and TC_01 not in s
    assert sifreleme.coz(s) == TC_01
    assert sifreleme.sifrele(s) == s                     # iki kez şifrelenmez
    assert sifreleme.sifrele(None) is None and sifreleme.coz(None) is None
    assert sifreleme.coz("düz değer") == "düz değer"


def test_ayni_deger_her_seferinde_farkli_sifrelenir():
    assert sifreleme.sifrele(TC_01) != sifreleme.sifrele(TC_01)


@pytest.mark.parametrize("deger, beklenen", [
    ("10000071368", "100••••••68"),
    ("123", "•••"),
    (None, None),
])
def test_tc_gizle(deger, beklenen):
    assert sifreleme.tc_gizle(deger) == beklenen


@pytest.mark.parametrize("deger, beklenen", [
    ("TR849999900000000000012345", "•••• 2345"),
    ("TR84 9999 9000 0000 0000 0123 45", "•••• 2345"),
    ("12", "••"),
])
def test_iban_gizle(deger, beklenen):
    assert sifreleme.iban_gizle(deger) == beklenen


def test_gizle_yalnizca_hassas_alanlarda():
    assert sifreleme.gizle("ad_soyad", "Deniz Uydurma") == "Deniz Uydurma"
    assert sifreleme.gizle("tc_kimlik_no", TC_01) == "100••••••68"


# --- anahtar yok ya da yanlış -------------------------------------------------------------


def test_anahtar_yoksa_sifrelenmez_hata_verir(anahtarsiz):
    with pytest.raises(sifreleme.SifrelemeHatasi, match="STAJ_SIFRELEME_ANAHTARI"):
        sifreleme.sifrele(TC_01)


def test_anahtar_yoksa_sifreli_deger_cozulmez(monkeypatch):
    s = sifreleme.sifrele(TC_01)
    monkeypatch.setattr(yapilandirma(), "staj_sifreleme_anahtari", SecretStr(""))
    with pytest.raises(sifreleme.SifrelemeHatasi):
        sifreleme.coz(s)


def test_yanlis_anahtarla_cozulmez(monkeypatch):
    s = sifreleme.sifrele(TC_01)
    monkeypatch.setattr(yapilandirma(), "staj_sifreleme_anahtari", SecretStr(Fernet.generate_key().decode()))
    with pytest.raises(sifreleme.SifrelemeHatasi, match="çözülemedi"):
        sifreleme.coz(s)


def test_gecersiz_anahtar_anlasilir_hata(monkeypatch):
    monkeypatch.setattr(yapilandirma(), "staj_sifreleme_anahtari", SecretStr("kisa"))
    with pytest.raises(sifreleme.SifrelemeHatasi, match="geçerli bir anahtar değil"):
        sifreleme.sifrele(TC_01)


def test_anahtar_yoksa_okuma_servise_gitmez_belge_bekler(okuyucu, monkeypatch, db):
    """Anahtar yokken belge okunmaz (kota harcanmaz), "okuma bekliyor"da kalır; düz TC yazılmaz.
    Anahtar eklenince yeniden okunur."""
    from datetime import timedelta

    from app import saat
    from app.modeller import Belge

    anahtar = yapilandirma().staj_sifreleme_anahtari
    monkeypatch.setattr(yapilandirma(), "staj_sifreleme_anahtari", SecretStr(""))
    cagri = []
    asil_oku = okuyucu.oku
    monkeypatch.setattr(okuyucu, "oku", lambda *a, **k: cagri.append(1))
    c, bid = ornek_basvuru("01", okuyucu)
    assert cagri == []
    belge = db.scalar(select(Belge))
    assert belge.okuma_durumu == "okuma_bekliyor" and "STAJ_SIFRELEME_ANAHTARI" in belge.okuma_hatasi
    assert _ham("SELECT veri::text FROM okumalar") == []

    monkeypatch.setattr(yapilandirma(), "staj_sifreleme_anahtari", anahtar)
    monkeypatch.setattr(okuyucu, "oku", asil_oku)
    db.execute(text("UPDATE belgeler SET sonraki_deneme = :z"), {"z": saat.simdi() - timedelta(minutes=1)})
    db.commit()
    okuma_isi.bekleyenleri_isle(okuyucu=okuyucu)
    assert detay(c, bid)["belgeler"]["EK-1"]["okuma_durumu"] == "okundu"


# --- veritabanında şifreli, uygulamada düz, ekranda gizli -------------------------------------


def test_okuma_veritabaninda_sifreli_uygulamada_duz(okuyucu, db):
    ornek_basvuru("01", okuyucu)
    (ham,) = _ham("SELECT veri::text FROM okumalar")
    assert TC_01 not in ham[0] and sifreleme.ONEK in ham[0]
    okuma = db.scalar(select(Okuma))
    assert okuma.veri["alanlar"]["tc_kimlik_no"]["deger"] == TC_01


def test_ekranda_tc_gizli(okuyucu):
    c, bid = ornek_basvuru("01", okuyucu)
    alan = detay(c, bid)["belgeler"]["EK-1"]["alanlar"]["tc_kimlik_no"]
    assert alan["deger"] == alan["okunan"] == "100••••••68" and alan["gizli"] is True
    ek3 = c.get(f"/api/basvurular/{bid}/ek3").json()
    hucre = next(h for h in ek3["ogrenci_bilgileri"] if h["sutun"] == "C")
    assert hucre["deger"] == "100••••••68" and hucre["gizli"] is True
    assert TC_01 not in c.get(f"/api/basvurular/{bid}").text


def test_ekranda_iban_gizli(okuyucu):
    c, bid = ornek_basvuru("02", okuyucu, ek2=True)
    assert IBAN_02 not in c.get(f"/api/basvurular/{bid}").text
    assert IBAN_02 not in c.get(f"/api/basvurular/{bid}/ek3").text


def test_onay_ozeti_sifreli(okuyucu, db):
    c, bid = ornek_basvuru("02", okuyucu, ek2=True)
    assert onayla_gonder(c, bid).status_code == 200
    (ham,) = _ham("SELECT bilgiler::text FROM onaylar")
    assert TC_01 not in ham[0] and IBAN_02 not in ham[0]
    bilgiler = dict(db.scalar(select(Onay)).bilgiler)
    assert bilgiler["U"] == IBAN_02


def test_tc_duzeltmesi_sifreli_islem_kaydinda_gizli(okuyucu, db):
    c, bid = ornek_basvuru("01", okuyucu)
    yeni = "10000071450"
    cevap = c.put(f"/api/basvurular/{bid}/duzeltme", json={"belge": "EK-1", "alan": "tc_kimlik_no", "deger": yeni})
    assert cevap.status_code == 200, cevap.text
    (ham,) = _ham("SELECT duzeltmeler::text FROM okumalar")
    assert yeni not in ham[0]
    kayit = db.scalar(select(IslemKaydi).where(IslemKaydi.islem == "duzeltme"))
    assert kayit.yeni == "100••••••50" and kayit.ayrinti["okunan"] == "100••••••68"
    assert sifreleme.coz(kayit.ayrinti["sifreli"]["yeni"]) == yeni
    assert yeni not in str(_ham("SELECT eski, yeni, ayrinti::text FROM islem_kaydi"))
    duzeltilen = cevap.json()["duzeltilen_bilgiler"][0]
    assert duzeltilen["duzeltilen"] == "100••••••50"


def test_gizlenmis_deger_duzeltme_olarak_kaydedilmez(okuyucu):
    c, bid = ornek_basvuru("01", okuyucu)
    cevap = c.put(f"/api/basvurular/{bid}/duzeltme",
                  json={"belge": "EK-1", "alan": "tc_kimlik_no", "deger": "100••••••68"})
    assert cevap.status_code == 422
    assert "tamamını" in cevap.json()["detail"]["mesaj"]


# --- göç: var olan kayıtlar ---------------------------------------------------------


def _goc():
    yol = Path(__file__).parents[1] / "alembic" / "versions" / "e4f7a9c1b250_tc_iban_sifreleme.py"
    spec = importlib.util.spec_from_file_location("goc_sifreleme", yol)
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    return modul


def _calistir(islev):
    with motor.begin() as b:
        with Operations.context(MigrationContext.configure(b)):
            islev()


def _duz_yap():
    """Göçten önceki hali: değerleri ham SQL ile düz yazar (eski kayıtlar böyleydi)."""
    with motor.begin() as b:
        for (i, v) in b.execute(text("SELECT id, veri FROM okumalar")).all():
            b.execute(text("UPDATE okumalar SET veri = CAST(:v AS json) WHERE id = :i"),
                      {"v": __import__("json").dumps(sifreleme._okuma_verisi(v, sifreleme.coz)), "i": i})
        for (i, v) in b.execute(text("SELECT id, duzeltmeler FROM okumalar")).all():
            b.execute(text("UPDATE okumalar SET duzeltmeler = CAST(:v AS json) WHERE id = :i"),
                      {"v": __import__("json").dumps(sifreleme._duzeltmeler(v, sifreleme.coz)), "i": i})


def test_goc_ileri_ve_geri(okuyucu, db):
    c, bid = ornek_basvuru("01", okuyucu)
    yeni = "10000071450"
    c.put(f"/api/basvurular/{bid}/duzeltme", json={"belge": "EK-1", "alan": "tc_kimlik_no", "deger": yeni})
    goc = _goc()

    # Geri: her şey düz olur, işlem kaydı eski haline döner.
    _calistir(goc.downgrade)
    (veri,) = _ham("SELECT veri::text, duzeltmeler::text FROM okumalar")
    assert TC_01 in veri[0] and yeni in veri[1] and sifreleme.ONEK not in veri[0] + veri[1]
    (kayit,) = _ham("SELECT yeni, ayrinti::text FROM islem_kaydi WHERE islem = 'duzeltme'")
    assert kayit[0] == yeni and "sifreli" not in kayit[1] and TC_01 in kayit[1]

    # İleri: yeniden şifrelenir, işlem kaydı gizlenir.
    _calistir(goc.upgrade)
    (veri,) = _ham("SELECT veri::text, duzeltmeler::text FROM okumalar")
    assert TC_01 not in veri[0] and yeni not in veri[1]
    (kayit,) = _ham("SELECT yeni, ayrinti::text FROM islem_kaydi WHERE islem = 'duzeltme'")
    assert kayit[0] == "100••••••50" and TC_01 not in kayit[1]
    db.expire_all()
    assert db.scalar(select(Okuma)).duzeltmeler["tc_kimlik_no"]["deger"] == yeni

    # İkinci kez ileri çalışmak bir şey bozmaz.
    _calistir(goc.upgrade)
    db.expire_all()
    assert db.scalar(select(Okuma)).veri["alanlar"]["tc_kimlik_no"]["deger"] == TC_01


def test_goc_anahtar_yoksa_durur_veri_degismez(okuyucu, monkeypatch):
    ornek_basvuru("01", okuyucu)
    _calistir(_goc().downgrade)
    once = _ham("SELECT veri::text FROM okumalar")
    monkeypatch.setattr(yapilandirma(), "staj_sifreleme_anahtari", SecretStr(""))
    with pytest.raises(sifreleme.SifrelemeHatasi):
        _calistir(_goc().upgrade)
    assert _ham("SELECT veri::text FROM okumalar") == once


def test_goc_kayit_yoksa_anahtarsiz_da_gecer(anahtarsiz):
    _calistir(_goc().upgrade)
    _calistir(_goc().downgrade)
