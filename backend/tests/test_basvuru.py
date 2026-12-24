"""Başvurunun arka ucu: günler, yükleme, okuma kuyruğu, kontroller, düzeltme, EK-3, onay, gönderim.

İnternete çıkmaz: okuyucu, örnek formları dosya içeriğinden tanıyan sahte okuyucudur.
"Bugün" 1 Haziran 2027'dir (başvuru dönemi 24 Mayıs - 14 Haziran).
"""

from datetime import date, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select

from app import belge_dosyasi, giris, okuma_isi, saat
from app.baslangic_verisi import yukle
from app.modeller import AkademikTakvim, Belge, IslemKaydi, Onay
from app.okuma.alanlar import BELGELER, EK1
from app.okuma.kontrol import isaret_degerlendir
from app.okuma.sahte import SahteOkuyucu, beklenenden_cevap, ornek_form_cevaplayici
from app.okuma.temel import ServisHatasi

FORMLAR = Path("/ornek_formlar")
pytestmark = pytest.mark.skipif(not (FORMLAR / "beklenen.json").exists(), reason="ornek_formlar bağlı değil")

# form no -> (dosya, öğrenci, başlangıç, cumartesi)
ORNEKLER = {
    "01": ("EK-1_01_hatasiz_ucretsiz.pdf", 1, date(2027, 7, 5), False),
    "02": ("EK-1_02_hatasiz_ucretli.pdf", 2, date(2027, 7, 12), True),
    "03": ("EK-1_03_faks_bos.pdf", 3, date(2027, 7, 19), False),
    "04": ("EK-1_04_dogum_tarihi_bos.pdf", 4, date(2027, 7, 26), False),
    "05": ("EK-1_05_bitis_tarihi_yanlis.pdf", 5, date(2027, 7, 5), False),
    "06": ("EK-1_06_kase_yok.pdf", 6, date(2027, 8, 2), False),
    "07": ("EK-1_07_ucretli_ek2_yok.pdf", 7, date(2027, 7, 5), False),
    "08": ("EK-1_08_bulanik_fotograf.jpg", 8, date(2027, 7, 12), False),
}
EK2_02 = "EK-2_02_hatasiz_ucretli.pdf"


@pytest.fixture(autouse=True)
def _hazirlik(db, tmp_path, monkeypatch):
    yukle(db)
    db.commit()
    saat.bugunu_ayarla(date(2027, 6, 1))
    # Yüklenen dosyalar testte geçici klasöre yazılır; gerçek veri/ klasörüne dokunulmaz.
    monkeypatch.setattr(belge_dosyasi, "kok", lambda: tmp_path)
    monkeypatch.setattr(giris.secrets, "randbelow", lambda _: 123456)


@pytest.fixture
def okuyucu():
    return SahteOkuyucu(ornek_form_cevaplayici(FORMLAR))


def istemci_ac(n: int | None = None, eposta: str | None = None) -> TestClient:
    from app.main import app

    c = TestClient(app)
    eposta = eposta or f"ogrenci{n}@ornek.test"
    assert c.post("/api/giris/kod-iste", json={"eposta": eposta}).status_code == 200
    assert c.post("/api/giris/kod-gir", json={"eposta": eposta, "kod": "123456"}).status_code == 200
    return c


def basvur(c, baslangic, cumartesi=False, kacinci=1, tur="yaz"):
    return c.post("/api/basvurular", json={"staj_turu": tur, "kacinci_staj": kacinci,
                                           "baslangic": baslangic.isoformat(), "cumartesi": cumartesi})


def _ornek_cevabi(icerik: bytes, tur: str) -> dict | None:
    """Dosya örnek formlardan biriyse onun doğru okunmuş cevabı (dosya içeriğinden tanınır)."""
    import hashlib
    import json

    ozet = hashlib.sha256(icerik).hexdigest()
    for form in json.loads((FORMLAR / "beklenen.json").read_text(encoding="utf-8"))["formlar"]:
        yol = FORMLAR / form["dosya"]
        if yol.exists() and hashlib.sha256(yol.read_bytes()).hexdigest() == ozet:
            return beklenenden_cevap(form, BELGELER[tur])
    return None


def girileni_yaz(bid: int, tur: str, girilen: dict) -> int:
    """Öğrencinin sistemde girdiği ve indirdiği form sürümünü doğrudan yazar; sürüm numarasını döndürür.

    girilen: okuma cevabı ({"alanlar": ...}) ya da alan -> değer. Form ekranının biçim denetimi ve
    hesaptan gelen kilitli alanlar atlanır: kontrol maddelerinin girilen veriye uygulanışı sınanır.
    Sürüm, başvurunun bugünkü bilgileriyle eşleşir (indirildikten sonra bilgi değişmemiş sayılır)."""
    from app.formlar import islemler as fi
    from app.modeller import Basvuru, IndirilenForm
    from app.veritabani import OturumYap

    if "alanlar" in girilen:
        girilen = {k: (str(a["deger"]) if a.get("durum") == "dolu" and a.get("deger") is not None else "")
                   for k, a in girilen["alanlar"].items()}
    with OturumYap() as db:
        basvuru = db.get(Basvuru, bid)
        form = fi.form_turu(basvuru, tur)
        son = fi.son_indirilen(db, bid, form)
        surum = son.surum + 1 if son else 1
        db.add(IndirilenForm(basvuru_id=bid, tur=form, surum=surum, degerler=dict(girilen),
                             ozet=fi.ozet(fi.basilacak(form, fi.ham_degerler(db, basvuru, form))),
                             indiren_id=basvuru.ogrenci_id, zaman=saat.simdi()))
        db.commit()
    return surum


def yukle_dosya(c, bid, tur, icerik: bytes, ad="belge.pdf", girilen: dict | None = None):
    """Belgeyi yükler. Önce, öğrenci formu sistemde doldurup indirmiş sayılır: girilen bilgiler
    verilmezse örnek formun kendi bilgileri (belgeyle aynı), bilinmeyen dosyada boş form."""
    if girilen is None:
        girilen = _ornek_cevabi(icerik, tur) or {}
    girileni_yaz(bid, tur, girilen)
    return c.post(f"/api/basvurular/{bid}/belgeler/{tur}", files={"dosya": (ad, icerik, "application/pdf")})


def ornek_basvuru(no: str, okuyucu, ek2=False, girilen_ek1: dict | None = None):
    """Örnek formla başvuru. girilen_ek1 (alan -> değer): öğrencinin sistemde girdiği EK-1 bilgisi
    örnek formdakinden farklıysa (belge girilenle tutmaz)."""
    dosya, ogrenci, baslangic, cumartesi = ORNEKLER[no]
    c = istemci_ac(ogrenci)
    cevap = basvur(c, baslangic, cumartesi)
    assert cevap.status_code == 201, cevap.text
    bid = cevap.json()["id"]
    girilen = None
    if girilen_ek1:
        girilen = beklenenden_cevap(_form(no), EK1)
        for alan, deger in girilen_ek1.items():
            girilen["alanlar"][alan] = {"durum": "dolu", "deger": deger, "emin": "evet"}
    assert yukle_dosya(c, bid, "EK-1", (FORMLAR / dosya).read_bytes(), dosya, girilen=girilen).status_code == 202
    if ek2:
        assert yukle_dosya(c, bid, "EK-2", (FORMLAR / EK2_02).read_bytes(), EK2_02).status_code == 202
    okuma_isi.bekleyenleri_isle(okuyucu=okuyucu)
    return c, bid


def detay(c, bid):
    return c.get(f"/api/basvurular/{bid}").json()


def engelleyen_maddeler(d) -> set[int]:
    return {k["no"] for k in d["kontroller"] if k["sonuc"] in ("ogrenci_duzeltmeli", "durur")}


def onayla_gonder(c, bid):
    onay = c.post(f"/api/basvurular/{bid}/onay")
    assert onay.status_code == 200, onay.text
    return c.post(f"/api/basvurular/{bid}/gonder")


# --- 8 örnek form ---------------------------------------------------------------------


@pytest.mark.parametrize("no, ek2", [("01", False), ("02", True)])
def test_hatasiz_formlar_gonderilebiliyor(no, ek2, okuyucu):
    c, bid = ornek_basvuru(no, okuyucu, ek2)
    d = detay(c, bid)
    assert d["durum"] == "onay_bekliyor"
    assert engelleyen_maddeler(d) == set()
    gonder = onayla_gonder(c, bid)
    assert gonder.status_code == 200, gonder.text
    assert gonder.json()["durum"] == "komisyonda"


def test_02_ek3_isletme_bilgileri_ucretli_stajda_dolu(okuyucu):
    c, bid = ornek_basvuru("02", okuyucu, ek2=True)
    ek3 = c.get(f"/api/basvurular/{bid}/ek3").json()
    assert ek3["ucretli"] and ek3["tamam"]
    hucre = {h["sutun"]: h["deger"] for h in ek3["ogrenci_bilgileri"] + ek3["isletme_bilgileri"]}
    assert hucre["B"] == "Ege Örnekçi" and hucre["K"] == "20" and hucre["M"] == "Yaz stajı 1"
    assert hucre["O"] == "Deneme Cad. No:12 Balıkesir" and hucre["U"] == "•••• 2345"
    assert hucre["N"] == "Körfez Uydurma Bilişim A.Ş."


def test_01_ucretsiz_stajda_isletme_bolumu_yok(okuyucu):
    c, bid = ornek_basvuru("01", okuyucu)
    ek3 = c.get(f"/api/basvurular/{bid}/ek3").json()
    assert not ek3["ucretli"] and ek3["isletme_bilgileri"] == []
    assert [h["sutun"] for h in ek3["ogrenci_bilgileri"]] == list("BCDEFGHIJKLM")


def test_03_faks_bos_mesajsiz_geciyor(okuyucu):
    c, bid = ornek_basvuru("03", okuyucu)
    d = detay(c, bid)
    assert not any(k["sonuc"] == "ogrenci_duzeltmeli" for k in d["kontroller"])
    assert engelleyen_maddeler(d) == set()
    assert onayla_gonder(c, bid).status_code == 200


@pytest.mark.parametrize("no, madde", [("04", 4), ("05", 17), ("06", 24), ("07", 27), ("08", 3)])
def test_hatali_formlar_dogru_maddeye_takiliyor(no, madde, okuyucu):
    c, bid = ornek_basvuru(no, okuyucu)
    d = detay(c, bid)
    assert engelleyen_maddeler(d) == {madde}, d["kontroller"]
    assert d["durum"] == "eksik_var"
    assert not d["gonderilebilir"]
    gonder = c.post(f"/api/basvurular/{bid}/gonder")
    assert gonder.status_code == 409
    assert any(e.startswith(f"{madde}. madde") for e in gonder.json()["detail"]["engeller"])


def test_08_okunamadi_degerler_kullanilmaz_yeni_dosya_istenir(okuyucu):
    c, bid = ornek_basvuru("08", okuyucu)
    d = detay(c, bid)
    assert d["belgeler"]["EK-1"]["okunabildi"] is False
    assert "alanlar" not in d["belgeler"]["EK-1"]
    madde3 = next(k for k in d["kontroller"] if k["no"] == 3)
    assert "net" in madde3["mesaj"] and madde3["duzeltilebilir"] is False
    duzeltme = c.put(f"/api/basvurular/{bid}/duzeltme", json={"belge": "EK-1", "alan": "ad_soyad", "deger": "x"})
    assert duzeltme.status_code == 409


def test_05_yanlis_okunmus_denince_hocaya_isaretli_gidebiliyor(okuyucu):
    # Sistem bitişi 2 Ağustos hesapladı ve forma yazdı; belgede 30 Temmuz okundu.
    girilen = beklenenden_cevap(_form("05"), EK1)
    girilen["alanlar"]["staj_bitis"]["deger"] = "02.08.2027"
    c, bid = _bos_okuyucuyla("05", okuyucu, girilen)
    d = detay(c, bid)
    assert engelleyen_maddeler(d) == {56}
    alan = d["belgeler"]["EK-1"]["alanlar"]["staj_bitis"]
    assert alan["uyum"] == "farkli" and alan["belgede"] == "30.07.2027"
    # Bilgi sistemde girildiği için elle düzeltilmez; öğrenci "yanlış okunmuş" der
    assert c.put(f"/api/basvurular/{bid}/duzeltme",
                 json={"belge": "EK-1", "alan": "staj_bitis", "deger": "2027-08-02"}).status_code == 422
    cevap = c.put(f"/api/basvurular/{bid}/yanlis-okunmus", json={"belge": "EK-1", "alan": "staj_bitis"})
    assert cevap.status_code == 200
    d = cevap.json()
    assert engelleyen_maddeler(d) == set()
    assert d["hocaya_isaretli"]
    # Okunan değer formda yazdığı gibidir (gün.ay.yıl).
    assert {"belge": "EK-1", "alan": "staj_bitis", "okunan": "30.07.2027", "duzeltilen": "02.08.2027"} \
        in d["duzeltilen_bilgiler"]
    gonder = onayla_gonder(c, bid)
    assert gonder.status_code == 200 and gonder.json()["durum"] == "komisyonda"
    assert gonder.json()["hocaya_isaretli"]


def test_yanlis_okunmus_geri_alininca_yeniden_kontrol_edilir(okuyucu):
    girilen = beklenenden_cevap(_form("01"), EK1)
    cevap = beklenenden_cevap(_form("01"), EK1)
    cevap["alanlar"]["telefon"]["deger"] = "0555 000 00 99"
    c, bid = _bos_okuyucuyla("01", SahteOkuyucu(lambda b, t: cevap), girilen)
    assert engelleyen_maddeler(detay(c, bid)) == {56}
    d = c.put(f"/api/basvurular/{bid}/yanlis-okunmus", json={"belge": "EK-1", "alan": "telefon"}).json()
    assert engelleyen_maddeler(d) == set() and d["duzeltilen_bilgiler"]
    d = c.put(f"/api/basvurular/{bid}/yanlis-okunmus",
              json={"belge": "EK-1", "alan": "telefon", "itiraz": False}).json()
    assert engelleyen_maddeler(d) == {56} and not d["duzeltilen_bilgiler"]


def test_06_kase_icin_formumda_var_denebilir(okuyucu):
    c, bid = ornek_basvuru("06", okuyucu)
    d = c.put(f"/api/basvurular/{bid}/duzeltme",
              json={"belge": "EK-1", "alan": "isyeri_kasesi", "deger": "var"}).json()
    assert engelleyen_maddeler(d) == set() and d["hocaya_isaretli"]
    hatali = c.put(f"/api/basvurular/{bid}/duzeltme", json={"belge": "EK-1", "alan": "isyeri_kasesi", "deger": "yok"})
    assert hatali.status_code == 422


# --- gönderim, onay ve kilit -----------------------------------------------------------


def test_17_temmuzda_gonderim_duruyor(okuyucu):
    # 2027 yaz dönemi 1 Haziran - 15 Temmuz ilan edilir; sistem 17 Temmuz 00:00'da kapanır.
    c, bid = ornek_basvuru("01", okuyucu)
    assert c.post(f"/api/basvurular/{bid}/onay").status_code == 200
    saat.bugunu_ayarla(date(2027, 7, 17))
    gonder = c.post(f"/api/basvurular/{bid}/gonder")
    assert gonder.status_code == 409
    assert any(e.startswith("18. madde") for e in gonder.json()["detail"]["engeller"])
    d = detay(c, bid)
    assert d["durum"] == "eksik_var"
    # Başvuru dönemi düzeltmeyle aşılamaz: bu madde için düzeltme yolu yok.
    assert next(k for k in d["kontroller"] if k["no"] == 18)["duzeltilebilir"] is False


def test_16_temmuzda_gonderim_kabul(okuyucu):
    c, bid = ornek_basvuru("01", okuyucu)
    saat.bugunu_ayarla(date(2027, 7, 16))
    assert onayla_gonder(c, bid).status_code == 200


def test_onaydan_sonra_belge_degisince_onay_sifirlaniyor(okuyucu, db):
    c, bid = ornek_basvuru("01", okuyucu)
    assert c.post(f"/api/basvurular/{bid}/onay").json()["onay"] is not None
    yukle_dosya(c, bid, "EK-1", (FORMLAR / ORNEKLER["01"][0]).read_bytes())
    d = detay(c, bid)
    assert d["onay"] is None and d["durum"] == "taslak"
    onay = db.scalar(select(Onay).where(Onay.basvuru_id == bid))
    assert onay.gecerli is False and "EK-1" in onay.sifirlanma_nedeni


def test_onaydan_sonra_bilgi_degisince_onay_sifirlaniyor(okuyucu):
    c, bid = ornek_basvuru("01", okuyucu)
    assert c.post(f"/api/basvurular/{bid}/onay").status_code == 200
    cevap = c.put(f"/api/basvurular/{bid}/formlar/EK-1", json={"degerler": {"telefon": "0555 000 00 11"}})
    assert cevap.status_code == 200, cevap.text
    d = detay(c, bid)
    assert d["onay"] is None
    assert 58 in engelleyen_maddeler(d)          # yüklenen belge artık eski bilgileri taşıyor


def test_gonderilen_basvuru_ogrenciye_kilitlenir(okuyucu):
    c, bid = ornek_basvuru("01", okuyucu)
    assert onayla_gonder(c, bid).status_code == 200
    assert yukle_dosya(c, bid, "EK-1", b"%PDF-1.4 yeni").status_code == 409
    assert c.put(f"/api/basvurular/{bid}/duzeltme",
                 json={"belge": "EK-1", "alan": "telefon", "deger": "1"}).status_code == 409
    assert c.put(f"/api/basvurular/{bid}/gunler",
                 json={"kacinci_staj": 1, "baslangic": "2027-07-12"}).status_code == 409


def test_onaysiz_gonderilemez(okuyucu):
    c, bid = ornek_basvuru("01", okuyucu)
    gonder = c.post(f"/api/basvurular/{bid}/gonder")
    assert gonder.status_code == 409
    assert any(e.startswith("33. madde") for e in gonder.json()["detail"]["engeller"])


def test_sari_alan_tutmadan_onaylanamaz(db):
    form = _form("01")
    girilen = beklenenden_cevap(form, EK1)
    cevap = beklenenden_cevap(form, EK1)
    cevap["alanlar"]["telefon"] = {"durum": "dolu", "deger": "0555 000 00 07", "emin": "evet"}
    okuyucu = SahteOkuyucu(lambda belge, tanim: cevap)
    c, bid = _bos_okuyucuyla("01", okuyucu, girilen)
    ek3 = c.get(f"/api/basvurular/{bid}/ek3").json()
    telefon = next(h for h in ek3["ogrenci_bilgileri"] if h["sutun"] == "F")
    # Hücrede girilen bilgi; belgede başka yazdığı için sarı
    assert telefon["sari"] and telefon["deger"] == "0555 000 00 01" and telefon["okunan"] == "0555 000 00 07"
    assert c.post(f"/api/basvurular/{bid}/onay").status_code == 409
    c.put(f"/api/basvurular/{bid}/yanlis-okunmus", json={"belge": "EK-1", "alan": "telefon"})
    assert onayla_gonder(c, bid).status_code == 200


def _form(no):
    import json

    dosya = ORNEKLER[no][0]
    return next(f for f in json.loads((FORMLAR / "beklenen.json").read_text(encoding="utf-8"))["formlar"]
                if f["dosya"] == dosya)


def _bos_okuyucuyla(no, okuyucu, girilen: dict | None = None):
    """girilen: öğrencinin sistemde girdiği bilgiler (verilmezse örnek formdakiler)."""
    dosya, ogrenci, baslangic, cumartesi = ORNEKLER[no]
    c = istemci_ac(ogrenci)
    bid = basvur(c, baslangic, cumartesi).json()["id"]
    yukle_dosya(c, bid, "EK-1", (FORMLAR / dosya).read_bytes(), girilen=girilen)
    okuma_isi.bekleyenleri_isle(okuyucu=okuyucu)
    return c, bid


# --- günler ve pazartesi dışı başlangıç ---------------------------------------------------


def test_bitisi_kod_hesaplar():
    c = istemci_ac(1)
    d = basvur(c, date(2027, 7, 5)).json()
    assert d["bitis"] == "2027-08-02" and d["durum"] == "taslak"
    d = c.put(f"/api/basvurular/{d['id']}/gunler",
              json={"kacinci_staj": 1, "baslangic": "2027-07-05", "cumartesi": True}).json()
    assert d["bitis"] == "2027-07-28"


def guz_sil(db):
    """Başlangıç verisindeki örnek 2027-2028 güz yarıyılını kaldırır."""
    db.execute(delete(AkademikTakvim).where(AkademikTakvim.akademik_yil == "2027-2028",
                                            AkademikTakvim.olay == "guz_yariyili"))
    db.commit()


def guz_ekle(db, baslangic=date(2027, 9, 27)):
    """2027-2028 güz yarıyılı (uydurma tarih). Yaz stajının son teslim günü buradan sayılır."""
    guz_sil(db)
    db.add(AkademikTakvim(akademik_yil="2027-2028", olay="guz_yariyili", baslangic=baslangic,
                          bitis=date(2028, 1, 14)))
    db.commit()


@pytest.mark.parametrize("baslangic, cumartesi", [
    (date(2027, 7, 5), False), (date(2027, 7, 5), True), (date(2027, 8, 9), True),
])
def test_yaz_staji_son_teslim_guz_yariyilindan_30_gun_sonra(baslangic, cumartesi, db):
    guz_ekle(db)
    c = istemci_ac(1)
    d = basvur(c, baslangic, cumartesi).json()
    assert d["son_teslim"] == "2027-10-27"            # bitiş günü fark etmez
    assert c.get("/api/basvurular").json()[0]["son_teslim"] == "2027-10-27"


def test_guz_yariyili_girilmediyse_son_teslim_yok(db):
    c = istemci_ac(1)
    guz_sil(db)
    assert basvur(c, date(2027, 7, 5)).json()["son_teslim"] is None


def test_pazartesi_disi_gun_sebep_ister_basvuruyu_durdurmaz():
    c = istemci_ac(1)
    assert c.get(f"/api/takvim/staj-gunleri?baslangic=2027-07-06").json()["sebep_gerekli"] is True
    assert c.get(f"/api/takvim/staj-gunleri?baslangic=2027-07-05").json()["sebep_gerekli"] is False
    cevap = c.post("/api/basvurular", json={"staj_turu": "yaz", "kacinci_staj": 1, "baslangic": "2027-07-06",
                                            "baslangic_sebebi": "  "})
    assert cevap.status_code == 422 and cevap.json()["detail"]["kod"] == "sebep_gerekli"
    cevap = c.post("/api/basvurular", json={"staj_turu": "yaz", "kacinci_staj": 1, "baslangic": "2027-07-06",
                                            "baslangic_sebebi": "İşyeri çarşamba başlatıyor."})
    assert cevap.status_code == 201
    d = cevap.json()
    assert d["bitis"] == "2027-08-03" and d["baslangic_sebebi"] == "İşyeri çarşamba başlatıyor."
    assert "izinler" not in d
    madde15 = next(k for k in d["kontroller"] if k["no"] == 15)
    assert madde15["sonuc"] == "hocaya_duser" and "İşyeri çarşamba başlatıyor." in madde15["mesaj"]
    d = c.put(f"/api/basvurular/{d['id']}/gunler", json={"kacinci_staj": 1, "baslangic": "2027-07-05"}).json()
    assert next(k for k in d["kontroller"] if k["no"] == 15)["sonuc"] == "gecti"


@pytest.mark.parametrize("gun, kod", [
    (date(2027, 6, 28), "butunleme_bitmedi"), (date(2027, 8, 30), "is_gunu_degil"),
    (date(2027, 7, 10), "hafta_sonu"),
])
def test_sebeple_de_asilamayan_gunler_reddedilir(gun, kod):
    c = istemci_ac(1)
    cevap = basvur(c, gun)
    assert cevap.status_code == 422
    assert cevap.json()["detail"]["kod"] == kod
    assert cevap.json()["detail"]["uygun_ilk_gun"]


def test_donem_ici_henuz_acik_degil():
    c = istemci_ac(1)
    cevap = basvur(c, date(2027, 7, 5), tur="donem_ici")
    assert cevap.status_code == 422 and "henüz açık değil" in cevap.json()["detail"]["mesaj"]
    donem = c.get("/api/basvuru-donemi").json()
    assert {"tur": "donem_ici", "acik": False, "mesaj": "Dönem içi staj henüz açık değil."} in donem["staj_turleri"]


def test_basvuru_donemi_ve_takvim_uclari():
    c = istemci_ac(1)
    donem = c.get("/api/basvuru-donemi").json()
    assert donem["acilis"] == "2027-06-01" and donem["kapanis"] == "2027-07-15" and donem["acik"]
    assert donem["en_az_gun_once"] == 10
    assert donem["kalan_gun"] == 44                 # ilan edilen son gün 15 Temmuz
    assert donem["baslangic_secenekleri"][:2] == ["2027-07-05", "2027-07-12"]
    assert "2027-08-30" not in donem["baslangic_secenekleri"]       # resmi tatil
    gunler = c.get("/api/takvim/staj-gunleri", params={"baslangic": "2027-07-12", "cumartesi": True}).json()
    assert gunler["bitis"] == "2027-08-04"
    tatil = next(g for g in gunler["gunler"] if g["tarih"] == "2027-07-15")
    assert tatil["sayilir"] is False and tatil["tatil"]


def test_iki_staj_cakisirsa_durur(okuyucu):
    c, bid = ornek_basvuru("01", okuyucu)
    ikinci = basvur(c, date(2027, 7, 12), kacinci=2).json()
    assert next(k for k in ikinci["kontroller"] if k["no"] == 23)["sonuc"] == "durur"


# --- yükleme, erişim ve okuma kuyruğu --------------------------------------------------


def test_uzantisi_degistirilmis_zararli_dosya_reddedilir():
    c = istemci_ac(1)
    bid = basvur(c, date(2027, 7, 5)).json()["id"]
    zararli = b"MZ\x90\x00\x03\x00\x00\x00" + b"\x00" * 100
    cevap = yukle_dosya(c, bid, "EK-1", zararli, "ek1.pdf")
    assert cevap.status_code == 415
    assert detay(c, bid)["belgeler"]["EK-1"] is None


def test_10_mbtan_buyuk_dosya_reddedilir():
    c = istemci_ac(1)
    bid = basvur(c, date(2027, 7, 5)).json()["id"]
    assert yukle_dosya(c, bid, "EK-1", b"%PDF-" + b"0" * (10 * 1024 * 1024)).status_code == 413


def test_png_ve_jpg_kabul_ve_rastgele_adla_saklanir(tmp_path, db):
    c = istemci_ac(1)
    bid = basvur(c, date(2027, 7, 5)).json()["id"]
    cevap = yukle_dosya(c, bid, "EK-1", b"\x89PNG\r\n\x1a\n uydurma", "benim_formum.png")
    assert cevap.status_code == 202 and cevap.json()["belge"]["okuma_durumu"] == "sirada"
    belge = db.scalar(select(Belge))
    assert belge.mime_turu == "image/png" and belge.ozgun_ad == "benim_formum.png"
    assert "benim_formum" not in belge.dosya_adi and (tmp_path / belge.dosya_adi).exists()


def test_baskasinin_belgesi_acilamiyor(okuyucu):
    c1, bid = ornek_basvuru("01", okuyucu)
    belge_id = detay(c1, bid)["belgeler"]["EK-1"]["id"]
    assert c1.get(f"/api/belgeler/{belge_id}/dosya").status_code == 200
    c2 = istemci_ac(2)
    assert c2.get(f"/api/belgeler/{belge_id}/dosya").status_code == 404
    assert c2.get(f"/api/belgeler/{belge_id}").status_code == 404
    assert c2.get(f"/api/basvurular/{bid}").status_code == 404
    baskan = istemci_ac(eposta="baskan@ornek.test")
    assert baskan.get(f"/api/belgeler/{belge_id}/dosya").status_code == 200


def test_danisman_belge_acamaz(okuyucu, db):
    c, bid = ornek_basvuru("01", okuyucu)
    belge_id = detay(c, bid)["belgeler"]["EK-1"]["id"]
    danisman = istemci_ac(eposta="danisman@ornek.test")
    assert danisman.get(f"/api/belgeler/{belge_id}/dosya").status_code == 403


def test_belge_acmalari_kaydedilir(okuyucu, db):
    c, bid = ornek_basvuru("01", okuyucu)
    belge_id = detay(c, bid)["belgeler"]["EK-1"]["id"]
    c.get(f"/api/belgeler/{belge_id}/dosya")
    assert db.scalar(select(IslemKaydi).where(IslemKaydi.islem == "belge_acildi")) is not None


def test_ayni_dosya_ayni_ayarlarla_yeniden_okunmaz(okuyucu, db):
    c, bid = ornek_basvuru("01", okuyucu)
    yukle_dosya(c, bid, "EK-1", (FORMLAR / ORNEKLER["01"][0]).read_bytes())
    okuma_isi.bekleyenleri_isle(okuyucu=okuyucu)
    assert len(okuyucu.okunanlar) == 1
    belgeler = db.scalars(select(Belge).order_by(Belge.id)).all()
    assert len(belgeler) == 2                                # eski belge silinmez
    assert belgeler[1].okuma.onbellekten and belgeler[1].okuma.veri == belgeler[0].okuma.veri
    assert detay(c, bid)["belgeler"]["EK-1"]["id"] == belgeler[1].id   # son yüklenen geçerli


def test_servis_hatasinda_okuma_bekliyor_yeni_dosya_istenmez(okuyucu, db):
    def hata(belge, tanim):
        raise ServisHatasi("Gemini 503 döndü")

    c, bid = _bos_okuyucuyla("01", SahteOkuyucu(hata))
    d = detay(c, bid)
    assert d["belgeler"]["EK-1"]["okuma_durumu"] == "okuma_bekliyor"
    assert d["durum"] == "taslak" and engelleyen_maddeler(d) == set()
    # Zamanı gelince zamanlayıcı yeniden dener.
    belge = db.scalar(select(Belge))
    belge.sonraki_deneme = saat.simdi() - timedelta(minutes=1)
    db.commit()
    okuma_isi.bekleyenleri_isle(okuyucu=okuyucu)
    assert detay(c, bid)["durum"] == "onay_bekliyor"


def test_yarim_kalan_okuma_uygulama_acilinca_surer(okuyucu, db):
    c = istemci_ac(1)
    bid = basvur(c, date(2027, 7, 5)).json()["id"]
    yukle_dosya(c, bid, "EK-1", (FORMLAR / ORNEKLER["01"][0]).read_bytes())
    belge = db.scalar(select(Belge))
    belge.okuma_durumu = "okunuyor"            # okurken kapanmış gibi
    db.commit()
    assert okuma_isi.bekleyenleri_isle(okuyucu=okuyucu) == 0
    assert okuma_isi.yarim_kalanlari_kurtar() == 1
    assert okuma_isi.bekleyenleri_isle(okuyucu=okuyucu) == 1
    assert detay(c, bid)["durum"] == "onay_bekliyor"


def test_durum_gecisleri_kim_ne_zaman_neden_kaydedilir(okuyucu, db):
    c, bid = ornek_basvuru("01", okuyucu)
    onayla_gonder(c, bid)
    gecisler = db.scalars(select(IslemKaydi).where(IslemKaydi.basvuru_id == bid, IslemKaydi.islem == "durum")
                          .order_by(IslemKaydi.id)).all()
    assert [(g.eski, g.yeni) for g in gecisler][-2:] == [("taslak", "onay_bekliyor"), ("onay_bekliyor", "komisyonda")]
    assert all(g.zaman and g.neden for g in gecisler)
    assert gecisler[-1].kullanici_id is not None             # gönderen öğrenci
    assert gecisler[-2].kullanici_id is None                 # okuma bitince sistem


def test_hocaya_dusen_madde_gonderimi_engellemez(okuyucu):
    c, bid = ornek_basvuru("02", okuyucu, ek2=True)
    d = detay(c, bid)
    madde31 = next(k for k in d["kontroller"] if k["no"] == 31)
    assert madde31["sonuc"] == "hocaya_duser" and "asgari" in madde31["mesaj"]
    # 10 ve asgari ücret girilmemişken 31 her başvuruda rutin bakılır; dikkat işareti değildir.
    rutin = {k["no"] for k in d["kontroller"] if k["sonuc"] == "hocaya_duser"}
    assert {10, 31} <= rutin
    assert not any(k["dikkat"] for k in d["kontroller"])
    assert not d["hocaya_isaretli"] and onayla_gonder(c, bid).status_code == 200


def test_yurt_disi_dikkat_isareti_ister(db):
    cevap = beklenenden_cevap(_form("01"), EK1)
    cevap["alanlar"]["yurt_disi"]["deger"] = "E"
    c, bid = _bos_okuyucuyla("01", SahteOkuyucu(lambda belge, tanim: cevap), cevap)
    d = detay(c, bid)
    madde13 = next(k for k in d["kontroller"] if k["no"] == 13)
    assert madde13["sonuc"] == "hocaya_duser" and madde13["dikkat"]
    assert d["hocaya_isaretli"]


def test_ad_soyad_hesaptan_farkliysa_6_numarali_kontrol(okuyucu, db):
    from app.modeller import Kullanici

    kullanici = db.scalar(select(Kullanici).where(Kullanici.eposta == "ogrenci1@ornek.test"))
    kullanici.ad_soyad = "Başka Biri"
    db.commit()
    c, bid = ornek_basvuru("01", okuyucu)
    assert engelleyen_maddeler(detay(c, bid)) == {6}


def test_kapali_madde_calismaz(okuyucu, db):
    from app.modeller import KontrolMaddesi

    madde = db.scalar(select(KontrolMaddesi).where(KontrolMaddesi.no == 4))
    madde.acik = False
    db.commit()
    c, bid = ornek_basvuru("04", okuyucu)
    d = detay(c, bid)
    assert all(k["no"] != 4 for k in d["kontroller"]) and engelleyen_maddeler(d) == set()


# --- kaşe -------------------------------------------------------------------------------


def _ek1_cevabi(kase, metin, firma="Körfez Uydurma Bilişim A.Ş."):
    cevap = beklenenden_cevap(_form("02"), EK1)
    cevap["alanlar"]["isyeri_adi"]["deger"] = firma
    cevap["isaretler"]["isyeri_kasesi"] = kase
    cevap["kase_metinleri"]["isyeri_kasesi"] = metin
    return cevap


@pytest.mark.parametrize("kase, metin, beklenen", [
    ("var", "KÖRFEZ UYDURMA BİLİŞİM ANONİM ŞİRKETİ BALIKESİR", "var"),
    ("var", None, "emin_degil"),                          # var denip metin boş
    ("var", "MAVİ KUTU TEKNOLOJİ LTD", "emin_degil"),     # firma adıyla uyuşmuyor
    ("yok", None, "yok"),
])
def test_kase_metni_firma_adiyla_karsilastirilir(kase, metin, beklenen):
    assert isaret_degerlendir("isyeri_kasesi", _ek1_cevabi(kase, metin), EK1) == beklenen


def test_kase_emin_degilse_hocaya_duser(db):
    cevap = _ek1_cevabi("var", None)
    c, bid = _bos_okuyucuyla("02", SahteOkuyucu(lambda belge, tanim: cevap if tanim.belge == "EK-1" else None))
    d = detay(c, bid)
    madde24 = next(k for k in d["kontroller"] if k["no"] == 24)
    assert madde24["sonuc"] == "hocaya_duser" and madde24["dikkat"] and d["hocaya_isaretli"]


def test_sema_kase_metni_istiyor():
    from app.okuma.sema import TALIMAT, json_semasi

    sema = json_semasi(BELGELER["EK-2"])
    assert set(sema["properties"]["kase_metinleri"]["required"]) == {
        "katki_talebi_firma_imza_kase", "alt_firma_imza_kase"}
    assert "elle atılmış" in TALIMAT and "basılı bir damga" in TALIMAT


# --- B parçası için eklenenler -------------------------------------------------------


def test_bos_form_indirilir(monkeypatch, tmp_path):
    from app.yapilandirma import yapilandirma

    (tmp_path / "EK-1.docx").write_bytes(b"PK\x03\x04bos")
    monkeypatch.setattr(yapilandirma(), "bos_formlar_klasoru", str(tmp_path))
    c = istemci_ac(1)
    cevap = c.get("/api/bos-formlar/ek-1")
    assert cevap.status_code == 200 and cevap.content == b"PK\x03\x04bos"
    assert "EK-1.docx" in cevap.headers["content-disposition"]
    assert c.get("/api/bos-formlar/EK-2").status_code == 404        # dosya yok
    assert c.get("/api/bos-formlar/..%2F.env").status_code == 404    # yalnızca EK-1 ve EK-2


def test_sebep_islem_kaydina_yazilir(db):
    c = istemci_ac(1)
    cevap = c.post("/api/basvurular", json={"staj_turu": "yaz", "kacinci_staj": 1, "baslangic": "2027-07-07",
                                            "cumartesi": False, "baslangic_sebebi": "İşyeri çarşamba başlatıyor."})
    assert cevap.status_code == 201
    kayit = db.scalar(select(IslemKaydi).where(IslemKaydi.islem == "basvuru_olusturuldu"))
    assert "İşyeri çarşamba başlatıyor." in kayit.neden


def test_detayda_alan_ve_kontrol_etiketleri(okuyucu):
    c, bid = ornek_basvuru("05", okuyucu)
    d = detay(c, bid)
    assert d["belgeler"]["EK-1"]["alanlar"]["staj_bitis"]["etiket"] == "Staj bitiş tarihi"
    madde17 = next(k for k in d["kontroller"] if k["no"] == 17)
    assert madde17["belge"] and all("etiket" in a for a in madde17["alanlar"])
