"""Yönetim paneli (app.panel, app.panel_api): güncel_ayarlar 12. bölümdeki davranışlar.

- Vlog kapatılınca 40 ve 41 numaralı kontroller durur.
- Eklenen şart, gönderilmiş ("Komisyonda") başvuruyu, şart tutmuyorsa "Eksik var"a döndürür
  (18 Aralık kararı: yalnızca Komisyonda olanlar).
- Başka dönem değişmez. Her değişiklik geçmişe yazılır ve geri alınabilir. Silinmez, kapatılır.
- Paneli yalnızca komisyon başkanı açar; öğrenci, danışman ve büro açamaz.
"""

import pytest
from sqlalchemy import select

from app import ayarlar
from app.kontrol_listesi import maddeleri_yaz, sart_ile_duranlar
from app.modeller import Basvuru, Donem, IslemKaydi, KontrolMaddesi, StajTuru
from app.okuma.alanlar import EK1, belge_tanimi
from tests.test_basvuru import _hazirlik, istemci_ac, okuyucu, onayla_gonder, ornek_basvuru  # noqa: F401
from tests.test_hoca import baskan, buro, danisman

PANEL = "/api/yonetim"


@pytest.fixture
def h():
    return baskan()


@pytest.fixture
def donem_id(h):
    return h.get(f"{PANEL}/panel").json()["donem"]["id"]


def kaydet(h, donem_id, tur, anahtar, deger):
    return h.post(f"{PANEL}/kaydet", json={"donem_id": donem_id, "tur": tur, "anahtar": anahtar, "deger": deger})


def onizle(h, donem_id, tur, anahtar, deger):
    return h.post(f"{PANEL}/onizle", json={"donem_id": donem_id, "tur": tur, "anahtar": anahtar, "deger": deger})


def durum(db, bid):
    db.expire_all()
    return db.get(Basvuru, bid).durum


def _eski_donem(db) -> Donem:
    eski = Donem(yil=2026, staj_turu=StajTuru.yaz)
    db.add(eski)
    db.flush()
    ayarlar.varsayilanlari_yaz(db, eski)
    maddeleri_yaz(db, eski)
    db.commit()
    return eski


# --- yetki -------------------------------------------------------------------------------


@pytest.mark.parametrize("istemci", [lambda: istemci_ac(1), danisman, buro])
def test_paneli_yalnizca_baskan_acar(istemci):
    c = istemci()
    assert c.get(f"{PANEL}/panel").status_code == 403
    govde = {"donem_id": 1, "tur": "ayar", "anahtar": "vlog", "deger": {"acik": False}}
    assert c.post(f"{PANEL}/onizle", json=govde).status_code == 403
    assert c.post(f"{PANEL}/kaydet", json=govde).status_code == 403
    assert c.post(f"{PANEL}/gecmis/1/geri-al").status_code == 403
    assert c.post(f"{PANEL}/maddeler", json={"donem_id": 1, "belge": "EK-1", "aciklama": "x"}).status_code == 403


def test_panel_verisi(h):
    d = h.get(f"{PANEL}/panel").json()
    assert [s["ad"] for s in d["sartlar"]][:2] == ["staj_defteri", "vlog"]
    assert len(d["maddeler"]) == 58 and d["kapatilabilir"] == 56
    assert {m["no"] for m in d["maddeler"] if m["sabit"]} == {15, 19}
    # Başvuru tarihleri hesaplanmaz; ilan edilenler girilir (1 Haziran - 15 Temmuz, sistem 1 gün daha açık)
    assert d["oneri"]["acilis"] == "2027-06-01" and d["oneri"]["kapanis"] == "2027-07-15"
    assert "17 Temmuz 2027" in d["oneri"]["metin"] and "5 Temmuz 2027" in d["oneri"]["metin"]
    assert "basvuru_acilis_is_gunu" not in {x["ad"] for x in d["sayilar"]}
    assert next(x for x in d["sayilar"] if x["ad"] == "teslim_en_az_gun_once")["deger"] == 10
    ek1 = next(f for f in d["formlar"] if f["form"] == "EK-1")
    assert [s["revizyon_no"] for s in ek1["gecerli_surumler"]] == ["00", "01"]


# --- vlog ----------------------------------------------------------------------------


def test_vlog_kapatilinca_40_ve_41_durur(h, donem_id, db):
    assert kaydet(h, donem_id, "ayar", "vlog", {"acik": False}).status_code == 200
    assert set(sart_ile_duranlar(db, donem_id)) >= {40, 41}
    maddeler = {m["no"]: m for m in h.get(f"{PANEL}/panel").json()["maddeler"]}
    assert maddeler[40]["sartla_durdu"] == "Vlog" and maddeler[41]["sartla_durdu"] == "Vlog"
    assert maddeler[39]["sartla_durdu"] is None

    from types import SimpleNamespace

    from app.kontroller import Kontrolcu
    from app.kontrol_listesi import donem_maddeleri

    baglam = SimpleNamespace(sartla_duran=frozenset(sart_ile_duranlar(db, donem_id)))
    k = Kontrolcu(baglam, donem_maddeleri(db, donem_id))
    assert not k._acik(40) and not k._acik(41) and k._acik(39)
    # Madde silinmez, kendi açık bilgisi de değişmez
    assert db.scalar(select(KontrolMaddesi).where(KontrolMaddesi.donem_id == donem_id, KontrolMaddesi.no == 40)).acik


# --- eklenen şart --------------------------------------------------------------------


def test_eklenen_sart_komisyondaki_basvuruyu_geri_acar(h, donem_id, okuyucu, db):
    assert kaydet(h, donem_id, "ayar", "ek2", {"acik": False}).status_code == 200
    c2, ucretli = ornek_basvuru("02", okuyucu)            # ücretli, EK-2 istenmediği için yüklenmedi
    assert onayla_gonder(c2, ucretli).status_code == 200
    c1, ucretsiz = ornek_basvuru("01", okuyucu)
    assert onayla_gonder(c1, ucretsiz).status_code == 200
    assert durum(db, ucretli) == durum(db, ucretsiz) == "komisyonda"

    o = onizle(h, donem_id, "ayar", "ek2", {"acik": True}).json()
    assert o["eksige_donen"] == 1 and o["etkilenen"] == 1
    assert "1 başvuru etkilenir" in o["metin"] and "Eksik var" in o["metin"]
    assert durum(db, ucretli) == "komisyonda"              # önizleme hiçbir şeyi değiştirmez

    cevap = kaydet(h, donem_id, "ayar", "ek2", {"acik": True})
    assert cevap.status_code == 200 and cevap.json()["etkilenen"] == 1
    assert durum(db, ucretli) == "eksik_var"
    assert durum(db, ucretsiz) == "komisyonda"             # şart bu başvuruda tutuyor
    kayit = db.scalars(select(IslemKaydi).where(IslemKaydi.basvuru_id == ucretli, IslemKaydi.islem == "durum")
                       .order_by(IslemKaydi.id.desc())).first()
    assert kayit.yeni == "eksik_var" and "EK-2" in kayit.neden and kayit.kullanici_id is not None


def test_onaylanan_basvuru_degismez(h, donem_id, okuyucu, db):
    kaydet(h, donem_id, "ayar", "ek2", {"acik": False})
    c, bid = ornek_basvuru("02", okuyucu)
    onayla_gonder(c, bid)
    assert h.post(f"/api/hoca/basvurular/{bid}/karar", json={"karar": "onayla"}).status_code == 200
    assert kaydet(h, donem_id, "ayar", "ek2", {"acik": True}).json()["etkilenen"] == 0
    assert durum(db, bid) == "onaylandi"


def test_baska_donem_degismez(h, donem_id, okuyucu, db):
    eski = _eski_donem(db)
    kaydet(h, donem_id, "ayar", "ek2", {"acik": False})
    c, bid = ornek_basvuru("02", okuyucu)
    onayla_gonder(c, bid)
    b = db.get(Basvuru, bid)
    b.donem_id = eski.id                                   # gönderilmiş başvuru önceki dönemde
    ayarlar.degistir(db, eski.id, "ek2", degistiren_id=None, yeni_acik=False)
    db.commit()

    assert kaydet(h, donem_id, "ayar", "ek2", {"acik": True}).json()["etkilenen"] == 0
    assert durum(db, bid) == "komisyonda"
    assert ayarlar.acik_mi(db, eski.id, "ek2") is False
    kaydet(h, donem_id, "ayar", "vlog", {"acik": False})
    assert ayarlar.acik_mi(db, eski.id, "vlog") is True


# --- geçmiş ve geri alma -------------------------------------------------------------


def test_degisiklik_gecmiste_gorunur_ve_geri_alinir(h, donem_id, db):
    assert kaydet(h, donem_id, "ayar", "teslim_suresi_gun", {"deger": 45}).status_code == 200
    son = h.get(f"{PANEL}/panel").json()["gecmis"][0]
    assert son["etiket"] == "Teslim süresi" and son["eski"] == "30 gün" and son["yeni"] == "45 gün"
    assert son["kim"] == "Komisyon Başkanı (deneme)" and son["zaman"]

    onizleme = h.post(f"{PANEL}/gecmis/{son['id']}/geri-al/onizle").json()
    assert onizleme["yeni"] == "30 gün"
    assert h.post(f"{PANEL}/gecmis/{son['id']}/geri-al").status_code == 200
    assert ayarlar.deger(db, donem_id, "teslim_suresi_gun") == 30
    gecmis = h.get(f"{PANEL}/panel").json()["gecmis"]
    assert gecmis[0]["geri_alma"] is True and gecmis[0]["yeni"] == "30 gün"
    # Aynı değere ikinci geri alma "değişiklik yok" der
    assert h.post(f"{PANEL}/gecmis/{son['id']}/geri-al").status_code == 409


def test_sabit_kural_kapatilamaz(h, donem_id):
    cevap = kaydet(h, donem_id, "madde", "15", {"acik": False})
    assert cevap.status_code == 409 and "sabit" in cevap.json()["detail"]["mesaj"]


def test_madde_kapatilir_ve_acilir(h, donem_id, db):
    assert kaydet(h, donem_id, "madde", "8", {"acik": False}).status_code == 200
    m = {x["no"]: x for x in h.get(f"{PANEL}/panel").json()["maddeler"]}
    assert m[8]["acik"] is False


def test_eklenen_madde_silinmez_kapatilir(h, donem_id, db):
    cevap = h.post(f"{PANEL}/maddeler", json={"donem_id": donem_id, "belge": "EK-1", "aciklama": "Deneme şartı"})
    assert cevap.status_code == 200
    no = cevap.json()["no"]
    assert no == 59                       # 1-58 kontrol listesinde
    gecmis_id = cevap.json()["gecmis_id"]
    assert h.post(f"{PANEL}/gecmis/{gecmis_id}/geri-al").status_code == 200
    db.expire_all()
    m = db.scalar(select(KontrolMaddesi).where(KontrolMaddesi.donem_id == donem_id, KontrolMaddesi.no == no))
    assert m is not None and m.acik is False and m.sorun_olursa == "hocaya_duser"


@pytest.mark.parametrize("tur, anahtar, deger, mesaj", [
    ("ayar", "staj_suresi_is_gunu", {"deger": "abc"}, "sayı"),
    ("ayar", "staj_suresi_is_gunu", {"deger": 0}, "en az"),
    ("donem", "kapanis", "2027-01-01", "açılıştan önce"),
    ("takvim", "bahar_butunlemesi", {"baslangic": "2027-07-02", "bitis": "2027-06-28"}, "Bitiş"),
    ("ayar", "form_surumleri:EK-1", {"dokuman_no": ""}, "doküman"),
])
def test_gecersiz_deger_kaydedilmez(h, donem_id, tur, anahtar, deger, mesaj):
    cevap = kaydet(h, donem_id, tur, anahtar, deger)
    assert cevap.status_code == 422 and mesaj in cevap.json()["detail"]["mesaj"]


def test_butunleme_degisince_oneri_degisir(h, donem_id):
    assert kaydet(h, donem_id, "takvim", "bahar_butunlemesi",
                  {"baslangic": "2027-07-05", "bitis": "2027-07-09"}).status_code == 200
    oneri = h.get(f"{PANEL}/panel").json()["oneri"]
    assert oneri["en_erken"] == "2027-07-12"


def test_net_asgari_ucret_girilir(h, donem_id, db):
    assert kaydet(h, donem_id, "ayar", "net_asgari_ucret", {"deger": "22104,67"}).status_code == 200
    assert ayarlar.deger(db, donem_id, "net_asgari_ucret") == 22104.67


# --- form sürümleri ------------------------------------------------------------------


def test_form_surumu_okumaya_ayardan_gider(h, donem_id, db):
    assert belge_tanimi("EK-1", ayarlar.deger(db, donem_id, "form_surumleri")) is EK1
    yeni = {"dokuman_no": "KDYS.FR.0296", "revizyon_no": "01", "revizyon_tarihi": "2026-07-08",
            "ilk_yayin_tarihi": "2025-03-19", "sayfa_no": "1/1",
            "gecerli_surumler": [{"revizyon_no": "01", "revizyon_tarihi": "2026-07-08"}]}
    assert kaydet(h, donem_id, "ayar", "form_surumleri:EK-1", yeni).status_code == 200
    tanim = belge_tanimi("EK-1", ayarlar.deger(db, donem_id, "form_surumleri"))
    soru = next(a for a in tanim.degerlendirmeler if a.anahtar == "baslik_kutusu_gecerli").aciklama
    assert "tek geçerli sürüm" in soru and "Revizyon No 00" not in soru
    assert tanim.gecerli_surumler[3] == (("01", "2026-07-08"),)
    son = h.get(f"{PANEL}/panel").json()["gecmis"][0]
    assert son["etiket"] == "EK-1 form sürümü" and "Rev. 00" in son["eski"] and "Rev. 00" not in son["yeni"]


def test_guncel_surum_gecerliler_arasinda_olmali(h, donem_id):
    yeni = {"dokuman_no": "KDYS.FR.0296", "revizyon_no": "02", "revizyon_tarihi": "2027-01-01",
            "gecerli_surumler": [{"revizyon_no": "01", "revizyon_tarihi": "2026-07-08"}]}
    assert kaydet(h, donem_id, "ayar", "form_surumleri:EK-1", yeni).status_code == 422
