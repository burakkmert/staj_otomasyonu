"""Deneme (demo) modu: sabit kod yalnız demo hesaplarında geçer, demo adreslerine e-posta gitmez,
demo hesapları gerçek verileri göremez; demo verisi komutu tekrar çalıştırılabilir."""

from datetime import date

import pytest
from sqlalchemy import func, select

from app import baslangic_verisi, demo, demo_verisi, saat, uretim_denetimi
from app.bildirim.saglayici import sahte as sahte_gonderici
from app.modeller import Basvuru, BasvuruDurumu, Belge, KontrolSonucuKaydi, Kullanici, Rol, SohbetSorusu
from app.yapilandirma import yapilandirma

KOD = "101010"
ADRESLER = [h[0] for h in demo.HESAPLAR]


@pytest.fixture
def ayarlar_(monkeypatch):
    """Demo modunu açar ya da kapatır."""
    def kur(acik: bool):
        monkeypatch.setenv("DEMO_MODU", "1" if acik else "0")
        monkeypatch.setenv("DEMO_GIRIS_KODU", KOD)
        yapilandirma.cache_clear()
    yield kur
    monkeypatch.undo()
    yapilandirma.cache_clear()


@pytest.fixture
def veri(db):
    baslangic_verisi.yukle(db)
    db.commit()
    return demo_verisi.kur(db)


def _iste(istemci, eposta):
    return istemci.post("/api/giris/kod-iste", json={"eposta": eposta})


def _dogrula(istemci, eposta, kod):
    return istemci.post("/api/giris/kod-gir", json={"eposta": eposta, "kod": kod})


def _gir(istemci, eposta):
    """Oturum çerezi istemcide kalır."""
    istemci.cookies.clear()
    assert _iste(istemci, eposta).status_code == 200
    y = _dogrula(istemci, eposta, KOD)
    assert y.status_code == 200, y.text


# --- giriş -----------------------------------------------------------------

def test_her_demo_hesabi_sabit_kodla_girer_ve_eposta_gitmez(db, istemci, ayarlar_, veri):
    ayarlar_(True)
    sahte_gonderici.sifirla()
    assert istemci.get("/api/giris/secenekler").json()["demo_kodu"] == KOD
    for eposta in ADRESLER:
        _gir(istemci, eposta)
        ben = istemci.get("/api/ben").json()
        assert ben["demo"] is True
    assert sahte_gonderici.GIDENLER["eposta"] == []


def test_demo_ogrenci_numarayla_girer(istemci, ayarlar_, veri):
    ayarlar_(True)
    sahte_gonderici.sifirla()
    govde = {"ogrenci_no": "202313709991"}
    assert istemci.post("/api/giris/kod-iste", json=govde).status_code == 200
    assert istemci.post("/api/giris/kod-gir", json={**govde, "kod": KOD}).status_code == 200
    assert sahte_gonderici.GIDENLER["eposta"] == []


def test_demo_kodu_gercek_hesapta_gecmez(db, istemci, ayarlar_, veri):
    ayarlar_(True)
    for eposta in ("baskan@ornek.test", "ogrenci1@ornek.test"):
        sahte_gonderici.sifirla()
        assert _iste(istemci, eposta).status_code == 200
        assert len(sahte_gonderici.GIDENLER["eposta"]) == 1          # gerçek hesaba kod e-postayla gider
        assert _dogrula(istemci, eposta, KOD).status_code == 400


def test_demo_modu_kapaliyken_sabit_kod_yok(istemci, ayarlar_, veri):
    ayarlar_(False)
    secenekler = istemci.get("/api/giris/secenekler").json()
    assert "demo_kodu" not in secenekler
    assert _iste(istemci, "demo-baskan@ornek.test").status_code == 200
    assert _dogrula(istemci, "demo-baskan@ornek.test", KOD).status_code == 400


def test_demo_adresine_mod_kapaliyken_de_eposta_gitmez(istemci, ayarlar_, veri):
    ayarlar_(False)
    sahte_gonderici.sifirla()
    _iste(istemci, "demo-baskan@ornek.test")
    assert sahte_gonderici.GIDENLER["eposta"] == []


def test_demo_modu_kapaliyken_ben_demo_false(istemci, ayarlar_, db):
    ayarlar_(False)
    baslangic_verisi.yukle(db)
    db.commit()
    sahte_gonderici.sifirla()
    assert _iste(istemci, "baskan@ornek.test").status_code == 200
    kod = sahte_gonderici.GIDENLER["eposta"][-1].metin
    import re
    assert _dogrula(istemci, "baskan@ornek.test", re.search(r"\b\d{6}\b", kod).group()).status_code == 200
    assert istemci.get("/api/ben").json()["demo"] is False


# --- ayrım -----------------------------------------------------------------

def test_demo_baskan_gercek_basvuruyu_goremez(db, istemci, ayarlar_, veri):
    ayarlar_(True)
    _gir(istemci, "demo-baskan@ornek.test")
    gercek = db.scalar(select(Kullanici).where(Kullanici.eposta == "ogrenci1@ornek.test"))
    from app import basvuru_islemleri as bi
    saat.bugunu_ayarla(date(2027, 6, 1))
    b = bi.basvuru_olustur(db, gercek, "yaz", 1, date(2027, 7, 5), False)
    b.durum = BasvuruDurumu.komisyonda.value
    db.commit()
    assert istemci.get(f"/api/hoca/basvurular/{b.id}").status_code == 404
    assert istemci.get(f"/api/basvurular/{b.id}").status_code in (403, 404)
    for yol in ("/api/yonetim/personel",):
        metin = istemci.get(yol).text
        assert "ogrenci1@ornek.test" not in metin and '"baskan@ornek.test"' not in metin


def test_sorular_demo_ve_gercek_ayri(db, istemci, ayarlar_, veri):
    ayarlar_(True)
    for adres, soru in (("ogrenci1@ornek.test", "Gerçek soru?"), ("demo-ogrenci@ornek.test", "Deneme sorusu?")):
        soran = db.scalar(select(Kullanici).where(Kullanici.eposta == adres))
        db.add(SohbetSorusu(soran_id=soran.id, soru=soru, durum="komisyonda"))
    db.commit()
    _gir(istemci, "demo-baskan@ornek.test")
    y = istemci.get("/api/hoca/sorular")
    assert y.status_code == 200
    assert [s["soru"] for s in y.json()["sorular"]] == ["Deneme sorusu?"]


def test_demo_hesabi_ayar_degistiremez(istemci, ayarlar_, veri):
    ayarlar_(True)
    _gir(istemci, "demo-baskan@ornek.test")
    y = istemci.post("/api/yonetim/test-eposta")
    assert y.status_code == 403


# --- demo verisi -----------------------------------------------------------

def _durumlar(db):
    return {(b.ogrenci.eposta, b.kacinci_staj): b.durum for b in db.scalars(select(Basvuru))}


def test_demo_verisi_beklenen_durumlari_kurar(db, veri):
    d = {anahtar: b.durum for anahtar, b in veri.items()}
    assert d["ogrenci_bitmis"] == "belgeler_bekleniyor"
    assert d["ogrenci_incelemede"] == "komisyonda"
    assert d["duzeltme"] == "duzeltme_istendi"
    assert d["reddedilen"] == "reddedildi"
    assert d["yeni"] == "komisyonda"
    assert d["iptal_talebi"] == "buroda"
    assert d["tamamlanan"] == "tamamlandi"
    from app import basvuru_islemleri as bi
    bitmis, tamam = veri["ogrenci_bitmis"], veri["tamamlanan"]
    assert bi.son_teslim_gunu(db, bitmis) > date.today()          # defter ve sicil fişi teslim aşamasında
    kimlik = list(db.scalars(select(KontrolSonucuKaydi).where(
        KontrolSonucuKaydi.basvuru_id == tamam.id, KontrolSonucuKaydi.madde_no == 34)))
    assert kimlik and not any("aynı değil" in (k.mesaj or "") for k in kimlik)
    for b in veri.values():
        assert b.belgeler and all(x.okuma_durumu == "okundu" for x in b.belgeler)


def test_demo_verisi_iki_kez_calisinca_bozulmaz_ve_gercek_veri_kalir(db, veri):
    def say():
        return tuple(db.scalar(select(func.count()).select_from(m)) for m in (Kullanici, Basvuru, Belge, SohbetSorusu))

    gercek = db.scalar(select(Kullanici).where(Kullanici.eposta == "ogrenci1@ornek.test"))
    db.add(SohbetSorusu(soran_id=gercek.id, soru="Staj kaç gün?", durum="komisyonda"))
    db.commit()
    once, durumlar = say(), _durumlar(db)
    demo_verisi.kur(db)
    db.expire_all()
    assert say() == once
    assert _durumlar(db) == durumlar


def test_numara_gercek_hesaptaysa_kurulmaz(db):
    baslangic_verisi.yukle(db)
    db.commit()
    db.add(Kullanici(eposta="biri@ornek.test", ad_soyad="Biri", rol=Rol.ogrenci, ogrenci_no="202313709993"))
    db.commit()
    with pytest.raises(demo_verisi.DemoHatasi):
        demo_verisi.kur(db)


# --- canlıdaki alan adı ayarlarıyla (ornek.test izinli değil) ---------------

@pytest.mark.parametrize("govde", [{"eposta": a} for a in ADRESLER] + [{"ogrenci_no": "202313709991"}])
def test_canli_alan_adlariyla_da_girilir(istemci, ayarlar_, veri, monkeypatch, govde):
    monkeypatch.setenv("IZINLI_ALAN_ADLARI", "balikesir.edu.tr,ogr.balikesir.edu.tr")
    monkeypatch.setenv("OGRENCI_ALAN_ADLARI", "ogr.balikesir.edu.tr")
    ayarlar_(True)
    assert istemci.post("/api/giris/kod-iste", json=govde).status_code == 200
    y = istemci.post("/api/giris/kod-gir", json={**govde, "kod": KOD})
    assert y.status_code == 200, y.text
    assert istemci.get("/api/ben").json()["demo"] is True


# --- üretim denetimi --------------------------------------------------------

def test_uretim_denetimi_demo_alani(ayarlar_, monkeypatch):
    monkeypatch.setenv("IZINLI_ALAN_ADLARI", "balikesir.edu.tr,ornek.test")

    def hatalar():
        return [m for s, m in uretim_denetimi.denetle(yapilandirma()) if s == uretim_denetimi.HATA]

    ayarlar_(False)
    assert any("ornek.test" in m for m in hatalar())
    ayarlar_(True)
    assert not any("ornek.test" in m for m in hatalar())
