"""Portal (app.portal_api): ana sayfa verisi, boş formlar, duyurular.

- Ana sayfa girişsiz açılır: açık duyurular, başvuru dönemi, EK-1, EK-1A, EK-2.
- EK-3 ve sicil fişi portalda yok. EK-2 panelde kapalıysa listede yok ve inmez.
- Duyuruyu yalnızca komisyon başkanı ekler, düzenler, kapatır; silinmez. Kapatılan duyuru
  ana sayfadan ve chatbot kaynağından çıkar. Her işlem işlem kaydına yazılır.
"""

from datetime import date

import pytest
from sqlalchemy import select

from app import ayarlar
from app.modeller import Donem, Duyuru, IslemKaydi, KaynakParcasi
from app.sohbet import sinir
from tests.test_basvuru import _hazirlik, istemci_ac  # noqa: F401
from tests.test_hoca import baskan, buro, danisman

DUYURU = {"baslik": "Staj defteri teslim yeri değişti",
          "metin": "Staj defterleri bu yıl bölüm sekreterliğine teslim edilecek."}


@pytest.fixture(autouse=True)
def _sinir_sifir():
    sinir.sifirla()


def test_portal_girissiz_acilir(istemci):
    veri = istemci.get("/api/portal").json()
    assert veri["duyurular"] == []
    assert veri["donem"]["yil"] == 2027
    assert veri["donem"]["acilis"] == "2027-06-01" and veri["donem"]["kapanis"] == "2027-07-15"
    assert veri["donem"]["acik"] is True                           # bugün 1 Haziran 2027
    assert veri["donem"]["en_erken_baslangic"] == "2027-07-05"
    assert [f["tur"] for f in veri["formlar"]] == ["EK-1", "EK-1A", "EK-2", "SICIL", "DEFTER-KAPAK", "DEFTER-SAYFA"]
    assert veri["donem"]["acilmadi"] is False
    ek1 = veri["formlar"][0]
    assert ek1["ad"] == "EK-1 kabul formu" and ek1["aciklama"] == "Yaz stajı için"
    assert ek1["dokuman_no"] == "KDYS.FR.0296" and ek1["revizyon_no"] == "01"
    assert veri["sayilar"]["staj_suresi_is_gunu"] == 20 and veri["sayilar"]["teslim_suresi_gun"] == 30
    assert veri["sartlar"] == {"ek2": True, "staj_defteri": True, "vlog": True, "banka_dekontu": True,
                               "sicil_fisi": True}


@pytest.mark.parametrize("tur", ["EK-1", "EK-1A", "EK-2", "ek-1a", "SICIL", "DEFTER-KAPAK", "DEFTER-SAYFA"])
def test_bos_form_girissiz_iner(istemci, tur):
    cevap = istemci.get(f"/api/portal/formlar/{tur}")
    assert cevap.status_code == 200 and cevap.content[:2] == b"PK"      # docx bir zip dosyasıdır


@pytest.mark.parametrize("tur", ["EK-3", "Sicil_fisi", "..%2FCLAUDE.md"])
def test_ek3_portalda_yok_ve_dosya_adiyla_inmez(istemci, tur):
    assert istemci.get(f"/api/portal/formlar/{tur}").status_code == 404


def test_ek2_kapaliysa_listede_yok_ve_inmez(istemci, db):
    donem = db.scalar(select(Donem))
    ayarlar.degistir(db, donem.id, "ek2", degistiren_id=None, yeni_acik=False)
    db.commit()
    veri = istemci.get("/api/portal").json()
    assert "EK-2" not in [f["tur"] for f in veri["formlar"]] and veri["sartlar"]["ek2"] is False
    assert istemci.get("/api/portal/formlar/EK-2").status_code == 404


def test_sicil_ve_defter_kapaliysa_sablonlari_yok(istemci, db):
    donem = db.scalar(select(Donem))
    ayarlar.degistir(db, donem.id, "sicil_fisi", degistiren_id=None, yeni_acik=False)
    ayarlar.degistir(db, donem.id, "staj_defteri", degistiren_id=None, yeni_acik=False)
    db.commit()
    veri = istemci.get("/api/portal").json()
    assert [f["tur"] for f in veri["formlar"]] == ["EK-1", "EK-1A", "EK-2"]
    assert istemci.get("/api/portal/formlar/DEFTER-KAPAK").status_code == 404


def test_donem_yoksa_portal_yine_acilir(istemci):
    from app import saat
    saat.bugunu_ayarla(date(2030, 1, 1))
    veri = istemci.get("/api/portal").json()
    assert veri["donem"] is None and [f["tur"] for f in veri["formlar"]] == ["EK-1", "EK-1A", "EK-2", "SICIL", "DEFTER-KAPAK", "DEFTER-SAYFA"]


# --- duyurular -------------------------------------------------------------------------


def test_baskan_duyuru_ekler_duzenler_kapatir(istemci, db):
    h = baskan()
    d = h.post("/api/yonetim/duyurular", json=DUYURU).json()
    assert d["acik"] is True
    assert [x["baslik"] for x in istemci.get("/api/portal").json()["duyurular"]] == [DUYURU["baslik"]]

    yeni = {"baslik": "Defter teslim yeri", "metin": "Defterler sekreterliğe teslim edilir."}
    duzenlenen = h.put(f"/api/yonetim/duyurular/{d['id']}", json=yeni).json()
    assert duzenlenen["baslik"] == "Defter teslim yeri" and duzenlenen["guncelleme"] is not None

    kapali = h.post(f"/api/yonetim/duyurular/{d['id']}/kapat").json()
    assert kapali["acik"] is False and kapali["kapanis"] is not None
    assert istemci.get("/api/portal").json()["duyurular"] == []
    # Silinmez: panelde kapalı olarak durur; kapalı duyuru düzenlenemez, yeniden kapatılamaz
    assert [x["acik"] for x in h.get("/api/yonetim/duyurular").json()] == [False]
    assert h.put(f"/api/yonetim/duyurular/{d['id']}", json=yeni).status_code == 409
    assert h.post(f"/api/yonetim/duyurular/{d['id']}/kapat").status_code == 409
    islemler = db.scalars(select(IslemKaydi.islem).where(IslemKaydi.islem.like("duyuru_%")).order_by(IslemKaydi.id))
    assert list(islemler) == ["duyuru_eklendi", "duyuru_duzenlendi", "duyuru_kapatildi"]


def test_bos_duyuru_eklenemez():
    h = baskan()
    assert h.post("/api/yonetim/duyurular", json={"baslik": "  ", "metin": "x"}).status_code == 422
    assert h.post("/api/yonetim/duyurular", json={"baslik": "x", "metin": ""}).status_code == 422
    assert h.put("/api/yonetim/duyurular/99", json=DUYURU).status_code == 404


@pytest.mark.parametrize("istemci_yap", [lambda: istemci_ac(1), danisman, buro])
def test_duyuruyu_yalnizca_baskan_yonetir(istemci_yap):
    c = istemci_yap()
    assert c.get("/api/yonetim/duyurular").status_code == 403
    assert c.post("/api/yonetim/duyurular", json=DUYURU).status_code == 403
    assert c.put("/api/yonetim/duyurular/1", json=DUYURU).status_code == 403
    assert c.post("/api/yonetim/duyurular/1/kapat").status_code == 403


def test_girissiz_duyuru_yonetemez(istemci):
    assert istemci.post("/api/yonetim/duyurular", json=DUYURU).status_code == 401


def test_duyuru_soru_cevap_kaynagi_olur_kapaninca_cikar(istemci, db):
    h = baskan()
    d = h.post("/api/yonetim/duyurular", json=DUYURU).json()
    assert db.scalar(select(KaynakParcasi).where(KaynakParcasi.kaynak == "duyuru")).ref_id == d["id"]

    soru = {"soru": "Staj defterleri nereye teslim edilecek, sekreterliğe mi?"}
    cevap = istemci.post("/api/sohbet/sor", json=soru).json()
    assert cevap["durum"] == "yz_cevabi"
    assert cevap["kaynaklar"][0] == {"kaynak": "duyuru", "kaynak_adi": "Duyuru", "bolum": DUYURU["baslik"]}
    assert "sekreterliğine" in cevap["cevap"]

    h.post(f"/api/yonetim/duyurular/{d['id']}/kapat")
    db.expire_all()
    assert db.scalar(select(KaynakParcasi).where(KaynakParcasi.kaynak == "duyuru")) is None
    sonra = istemci.post("/api/sohbet/sor", json=soru).json()
    assert all(k["kaynak"] != "duyuru" for k in sonra["kaynaklar"])
    assert db.scalar(select(Duyuru).where(Duyuru.id == d["id"])) is not None     # silinmedi
