"""Ayarlar ve başlangıç verisi testleri."""

from datetime import date

from sqlalchemy import func, select

from app import ayarlar
from app.baslangic_verisi import yukle
from app.modeller import AyarGecmisi, Donem, Kullanici, Rol, StajTuru
from app.takvim import takvimi_yukle
from app.tarih import bitis_hesapla


def _donem(db, yil):
    d = Donem(yil=yil, staj_turu=StajTuru.yaz)
    db.add(d)
    db.flush()
    ayarlar.varsayilanlari_yaz(db, d)
    return d


def test_2027_ayari_degisince_2026_degismez(db):
    d2026, d2027 = _donem(db, 2026), _donem(db, 2027)

    ayarlar.degistir(db, d2027.id, "teslim_suresi_gun", degistiren_id=None, yeni_deger=45)
    ayarlar.degistir(db, d2027.id, "vlog", degistiren_id=None, yeni_acik=False)
    db.commit()

    assert ayarlar.deger(db, d2027.id, "teslim_suresi_gun") == 45
    assert ayarlar.acik_mi(db, d2027.id, "vlog") is False
    assert ayarlar.deger(db, d2026.id, "teslim_suresi_gun") == 30
    assert ayarlar.acik_mi(db, d2026.id, "vlog") is True


def test_degisiklik_gecmise_yazilir(db):
    d = _donem(db, 2027)
    ayarlar.degistir(db, d.id, "staj_suresi_is_gunu", degistiren_id=None, yeni_deger=25)
    db.commit()

    gecmis = db.scalars(select(AyarGecmisi)).all()
    assert len(gecmis) == 1
    assert (gecmis[0].eski_deger, gecmis[0].yeni_deger) == (20, 25)
    assert gecmis[0].eski_acik is True and gecmis[0].yeni_acik is True


def test_baslangic_verisi_iki_kez_calisinca_cogalmaz(db):
    yukle(db)
    db.commit()
    yukle(db)
    db.commit()

    assert db.scalar(select(func.count()).select_from(Donem)) == 1
    assert db.scalar(select(func.count()).select_from(Kullanici)) == 24     # başkan, komisyon üyesi, danışman, büro + 20 öğrenci
    from app.modeller import KontrolMaddesi

    assert db.scalar(select(func.count()).select_from(KontrolMaddesi)) == 58


def test_baslangic_verisi_donemi_ve_baskani_dogru(db):
    yukle(db)
    db.commit()

    donem = db.scalar(select(Donem))
    assert (donem.acilis, donem.kapanis) == (date(2027, 6, 1), date(2027, 7, 15))      # ilan edilen tarihler
    baskan = db.scalar(select(Kullanici).where(Kullanici.rol == Rol.baskan))
    assert baskan.eposta == "baskan@ornek.test"
    # Bütün uydurma kullanıcılar @ornek.test adresinde
    assert all(k.eposta.endswith("@ornek.test") for k in db.scalars(select(Kullanici)))


def test_veritabanindaki_takvimle_hesap(db):
    yukle(db)
    db.commit()
    assert bitis_hesapla(date(2027, 7, 5), takvimi_yukle(db)) == date(2027, 8, 2)


def test_var_olan_uydurma_hesaplar_ornek_formlara_gore_guncellenir(db):
    db.add(Kullanici(eposta="ogrenci1@ornek.test", ad_soyad="Eski Ad", ogrenci_no="1", rol=Rol.ogrenci))
    db.commit()
    yukle(db)
    db.commit()
    k = db.scalar(select(Kullanici).where(Kullanici.eposta == "ogrenci1@ornek.test"))
    assert (k.ad_soyad, k.ogrenci_no, k.telefon) == ("Deniz Uydurma", "202313709001", "0555 000 00 01")
