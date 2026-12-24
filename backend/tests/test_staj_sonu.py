"""Staj sonu (7. aşama): defterin örnek sayfalarla okunması, sayfa sayısı, komisyonun defterde
düzeltme istemesi, sicil fişi puanı ve stajın kapanması. Belgeler ornek_formlar/staj_sonu'dan."""

import hashlib
import io
from datetime import date

import pytest
from pypdf import PdfReader, PdfWriter
from sqlalchemy import select

from app import okuma_isi, saat, staj_sonu
from app.bildirim import gonderim
from app.bildirim.saglayici.sahte import GIDENLER
from app.modeller import Basvuru, Bildirim
from app.okuma import defter
from app.okuma.sahte import SahteOkuyucu, ornek_defter_cevaplayici, ornek_form_cevaplayici
from app.okuma.temel import Belge as OkunacakBelge, OkumaSonucu
from tests.test_basvuru import _hazirlik, detay, guz_ekle, istemci_ac  # noqa: F401
from tests.test_hoca import baskan, danisman, gonderilmis, uye
from tests.test_panel import kaydet

FORMLAR = "/ornek_formlar"
STAJ_SONU = f"{FORMLAR}/staj_sonu"
VLOG = "https://video.ornek.test/izle/deniz-staj"


@pytest.fixture
def okuyucu():
    return SahteOkuyucu(ornek_form_cevaplayici(FORMLAR), defterci=ornek_defter_cevaplayici(FORMLAR))


def dosya(ad: str) -> bytes:
    with open(f"{STAJ_SONU}/{ad}", "rb") as f:
        return f.read()


def bos_pdf(sayfa: int) -> bytes:
    yazici = PdfWriter()
    for _ in range(sayfa):
        yazici.add_blank_page(width=595, height=842)
    tampon = io.BytesIO()
    yazici.write(tampon)
    return tampon.getvalue()


def stajı_bitir(db, okuyucu):
    """01 numaralı başvuru (5 Temmuz - 2 Ağustos 2027) onaylanır, staj biter."""
    guz_ekle(db)
    c, bid = gonderilmis("01", okuyucu)
    assert baskan().post(f"/api/hoca/basvurular/{bid}/karar", json={"karar": "onayla"}).status_code == 200
    saat.bugunu_ayarla(date(2027, 8, 3))
    db.expire_all()
    staj_sonu.gunu_gelenleri_isle(db, saat.bugun())
    db.commit()
    return c, bid


def yukle(c, bid, tur, icerik, okuyucu, ad="belge.pdf"):
    cevap = c.post(f"/api/basvurular/{bid}/belgeler/{tur}", files={"dosya": (ad, icerik, "application/pdf")})
    assert cevap.status_code == 202, cevap.text
    okuma_isi.bekleyenleri_isle(okuyucu=okuyucu)
    return cevap


def sicil_ver(bid, okuyucu, ad="sicil_01_hatasiz.pdf"):
    h = baskan()
    assert h.put(f"/api/hoca/basvurular/{bid}/zarf", json={"gun": "2027-08-03"}).status_code == 200
    cevap = h.post(f"/api/hoca/basvurular/{bid}/sicil-fisi", files={"dosya": ("s.pdf", dosya(ad), "application/pdf")})
    assert cevap.status_code == 202, cevap.text
    okuma_isi.bekleyenleri_isle(okuyucu=okuyucu)


def hepsini_teslim_et(db, okuyucu):
    c, bid = stajı_bitir(db, okuyucu)
    yukle(c, bid, "DEFTER", dosya("defter_01_hatasiz.pdf"), okuyucu)
    assert c.put(f"/api/basvurular/{bid}/vlog", json={"baglanti": VLOG}).status_code == 200
    sicil_ver(bid, okuyucu)
    return c, bid


def durum(db, bid) -> str:
    db.expire_all()
    return db.get(Basvuru, bid).durum


# --- örnek sayfalar ---------------------------------------------------------------------------


@pytest.mark.parametrize("toplam", [1, 3, 5])
def test_kisa_defterin_butun_sayfalarina_bakilir(toplam):
    assert defter.ornek_sayfalar(toplam, "ab" * 32) == list(range(1, toplam + 1))


def test_uzun_defterde_ilk_son_ve_rastgele_uc_sayfa():
    for n in range(20):
        ozet = hashlib.sha256(str(n).encode()).hexdigest()
        secilen = defter.ornek_sayfalar(22, ozet)
        assert len(secilen) == 5 and secilen[0] == 1 and secilen[-1] == 22
        assert secilen == sorted(set(secilen)) and all(1 < s < 22 for s in secilen[1:-1])
        assert defter.ornek_sayfalar(22, ozet) == secilen          # aynı dosya, aynı sayfalar
    farkli = {tuple(defter.ornek_sayfalar(22, hashlib.sha256(str(n).encode()).hexdigest())) for n in range(20)}
    assert len(farkli) > 1                                          # rastgele: hep aynı sayfalar değil


def test_saglayiciya_yalnizca_secilen_sayfalar_gider():
    icerik = bos_pdf(22)
    secilen = defter.ornek_sayfalar(22, hashlib.sha256(icerik).hexdigest())
    gonderilen = []

    def sor(parca: OkunacakBelge, adet: int) -> OkumaSonucu:
        gonderilen.append(len(PdfReader(io.BytesIO(parca.icerik)).pages))
        sayfalar = [{"sayfa": n, "tur": "gunluk", "tarih": None, "tarih_emin": "hayir", "imza": "var",
                     "kase": "var", "baglanti": None, "baglanti_emin": "evet", "karekod": "yok"}
                    for n in range(1, adet + 1)]
        return OkumaSonucu(veri={"sayfalar": sayfalar}, saglayici="deneme", model="deneme")

    sonuc = defter.parcalari_oku(OkunacakBelge(icerik, "application/pdf"), sor)
    assert gonderilen == [5]
    assert [s["sayfa"] for s in sonuc.veri["sayfalar"]] == secilen
    assert sonuc.veri["toplam"] == 22


def test_sahte_okuyucu_da_ornek_sayfalara_bakar(okuyucu):
    icerik = dosya("defter_01_hatasiz.pdf")
    sonuc = okuyucu.defter_oku(OkunacakBelge(icerik, "application/pdf"))
    assert [s["sayfa"] for s in sonuc.veri["sayfalar"]] == defter.ornek_sayfalar(22, hashlib.sha256(icerik).hexdigest())


# --- defter kontrolleri ------------------------------------------------------------------------


def test_hatasiz_belgelerle_degerlendirmeye_gecer(okuyucu, db):
    c, bid = hepsini_teslim_et(db, okuyucu)
    assert durum(db, bid) == "degerlendirmede"
    ss = detay(c, bid)["staj_sonu"]
    assert ss["defter"]["teslim"] and ss["vlog"]["teslim"] and ss["sicil"]["zarf_teslim"] == "2027-08-03"
    assert ss["staj_gunu"] == 20 and ss["duzeltme"] is None and ss["sonuc"] is None
    # Sicil fişi öğrenciye gösterilmez
    assert "sicil_fisi" not in detay(c, bid) or detay(c, bid).get("sicil_fisi") is None
    # Komisyon imza ve kaşeye bakılan sayfaları görür
    inceleme = baskan().get(f"/api/hoca/basvurular/{bid}").json()
    k39 = next(k for k in inceleme["kontroller"] if k["no"] == 39)
    assert "İmza ve kaşeye bakılan sayfalar: 1, " in k39["mesaj"] and ", 22 (ilk, son" in k39["mesaj"]


def test_sayfa_sayisi_staj_gununden_azsa_ogrenci_duzeltir(okuyucu, db):
    c, bid = stajı_bitir(db, okuyucu)
    yukle(c, bid, "DEFTER", bos_pdf(12), okuyucu)
    k38 = next(k for k in detay(c, bid)["kontroller"] if k["no"] == 38)
    assert k38["sonuc"] == "ogrenci_duzeltmeli" and not k38["duzeltilebilir"]
    assert k38["mesaj"] == "Staj defterinde 12 sayfa var; 20 staj gününün her biri için en az bir sayfa olmalı."
    assert not detay(c, bid)["staj_sonu"]["defter"]["teslim"]


def test_sayfa_sayisi_yetiyorsa_tarihler_tek_tek_aranmaz(okuyucu, db):
    # 14 Temmuz'un sayfası olmayan defter 21 sayfa: sayfa sayısı yeter, 38 geçer
    c, bid = stajı_bitir(db, okuyucu)
    yukle(c, bid, "DEFTER", dosya("defter_01_eksik.pdf"), okuyucu)
    k38 = next(k for k in detay(c, bid)["kontroller"] if k["no"] == 38)
    assert k38["sonuc"] == "gecti"
    k40 = next(k for k in detay(c, bid)["kontroller"] if k["no"] == 40)     # son sayfada karekod yok
    assert k40["sonuc"] == "ogrenci_duzeltmeli" and "karekod" in k40["mesaj"]


def test_defter_yalnizca_pdf(okuyucu, db):
    c, bid = stajı_bitir(db, okuyucu)
    cevap = c.post(f"/api/basvurular/{bid}/belgeler/DEFTER",
                   files={"dosya": ("d.png", b"\x89PNG\r\n\x1a\n" + b"0" * 100, "image/png")})
    assert cevap.status_code in (415, 422)


# --- komisyonun defterde düzeltme istemesi -----------------------------------------------------


def test_komisyon_defterde_duzeltme_ister_ogrenci_yeniden_yukler(okuyucu, db):
    c, bid = hepsini_teslim_et(db, okuyucu)
    GIDENLER["eposta"].clear()
    cevap = uye().post(f"/api/hoca/basvurular/{bid}/defter-duzeltme", json={"gerekce": "12. sayfada kaşe silik."})
    assert cevap.status_code == 200, cevap.text
    assert durum(db, bid) == "belgeler_bekleniyor"
    gonderim.bekleyenleri_gonder(db)
    ss = detay(c, bid)["staj_sonu"]
    assert ss["duzeltme"]["gerekce"] == "12. sayfada kaşe silik." and not ss["defter"]["teslim"]
    mesaj = next(m for m in GIDENLER["eposta"] if m.konu == "Staj defterinizde düzeltme istendi")
    assert "12. sayfada kaşe silik." in mesaj.metin
    # Yeni defter yüklenince istek kapanır, başvuru yeniden değerlendirmeye geçer
    yukle(c, bid, "DEFTER", dosya("defter_01_hatasiz.pdf"), okuyucu, ad="duzeltilmis.pdf")
    assert detay(c, bid)["staj_sonu"]["duzeltme"] is None
    assert durum(db, bid) == "degerlendirmede"


def test_defter_duzeltme_kurallari(okuyucu, db):
    c, bid = stajı_bitir(db, okuyucu)
    h = baskan()
    yol = f"/api/hoca/basvurular/{bid}/defter-duzeltme"
    assert h.post(yol, json={"gerekce": "Kaşe yok."}).status_code == 409          # defter yüklenmedi
    yukle(c, bid, "DEFTER", dosya("defter_01_hatasiz.pdf"), okuyucu)
    assert h.post(yol, json={"gerekce": "  "}).status_code == 422
    assert c.post(yol, json={"gerekce": "Kaşe yok."}).status_code == 403
    assert danisman().post(yol, json={"gerekce": "Kaşe yok."}).status_code == 403


# --- sicil fişi puanı ve stajın kapanması --------------------------------------------------------


def test_sicil_puani_yalnizca_komisyona(okuyucu, db):
    c, bid = hepsini_teslim_et(db, okuyucu)
    puan = baskan().get(f"/api/hoca/basvurular/{bid}").json()["sicil_fisi"]["puan"]
    assert puan["notlar"] == {"not_devam": "A", "not_sorumluluk": "A", "not_vaktinde": "B",
                              "not_grup": "A", "not_gelistirme": "B"}
    assert puan["ortalama"] == 3.6 and puan["sinir"] == 2 and puan["geciyor"] is True
    # Geçme sınırı panelden değişir
    h = baskan()
    donem_id = h.get("/api/yonetim/panel").json()["donem"]["id"]
    assert kaydet(h, donem_id, "ayar", "sicil_gecme_ortalama", {"deger": 3.8}).status_code == 200
    puan = baskan().get(f"/api/hoca/basvurular/{bid}").json()["sicil_fisi"]["puan"]
    assert puan["sinir"] == 3.8 and puan["geciyor"] is False
    assert "puan" not in str(detay(c, bid).get("staj_sonu"))


def test_komisyon_stajı_basarili_kapatir_danisman_obsye_isler(okuyucu, db):
    c, bid = hepsini_teslim_et(db, okuyucu)
    GIDENLER["eposta"].clear()
    yol = f"/api/hoca/basvurular/{bid}/staj-sonucu"
    assert danisman().get(f"/api/hoca/basvurular/{bid}").status_code in (403, 404)
    cevap = baskan().post(yol, json={"sonuc": "basarili", "kabul_gun": 20})
    assert cevap.status_code == 200, cevap.text
    assert cevap.json()["staj_sonucu"]["kabul_gun"] == 20 and not cevap.json()["sonuc_verilebilir"]
    assert durum(db, bid) == "tamamlandi"
    gonderim.bekleyenleri_gonder(db)
    ss = detay(c, bid)["staj_sonu"]
    assert ss["sonuc"]["sonuc"] == "basarili" and ss["sonuc"]["kabul_gun"] == 20
    mesaj = next(m for m in GIDENLER["eposta"] if m.konu == "Stajınız başarıyla tamamlandı")
    assert "20 iş günü olarak kabul etti" in mesaj.metin
    # Danışman başarılı stajı görür ve OBS'ye işlendi der
    d = danisman()
    satir = next(s for s in d.get("/api/hoca/basvurular?sekme=hepsi").json()["basvurular"] if s["id"] == bid)
    assert satir["staj_sonucu"] == "basarili" and satir["kabul_gun"] == 20
    assert d.post(f"/api/hoca/basvurular/{bid}/obs").json()["obs"] is not None
    # Kapanan staj yeniden kapatılmaz
    assert baskan().post(yol, json={"sonuc": "basarisiz", "not": "x"}).status_code == 409


def test_basarisiz_staj_gerekcesiz_olmaz_ve_danismana_gorunmez(okuyucu, db):
    c, bid = hepsini_teslim_et(db, okuyucu)
    yol = f"/api/hoca/basvurular/{bid}/staj-sonucu"
    assert baskan().post(yol, json={"sonuc": "basarisiz"}).status_code == 422
    assert baskan().post(yol, json={"sonuc": "belki"}).status_code == 422
    assert uye().post(yol, json={"sonuc": "basarisiz", "not": "Defter staj yeriyle uyuşmuyor."}).status_code == 200
    assert detay(c, bid)["staj_sonu"]["sonuc"]["sonuc"] == "basarisiz"
    db.expire_all()
    assert db.scalar(select(Bildirim).where(Bildirim.basvuru_id == bid, Bildirim.tur == "staj_basarisiz")) is not None
    liste = danisman().get("/api/hoca/basvurular?sekme=hepsi").json()["basvurular"]
    assert bid not in [s["id"] for s in liste]


def test_kabul_gunu_kurallari(okuyucu, db):
    c, bid = stajı_bitir(db, okuyucu)
    yol = f"/api/hoca/basvurular/{bid}/staj-sonucu"
    assert baskan().post(yol, json={"sonuc": "basarili", "kabul_gun": 20}).status_code == 409   # belgeler eksik
    yukle(c, bid, "DEFTER", dosya("defter_01_hatasiz.pdf"), okuyucu)
    assert c.put(f"/api/basvurular/{bid}/vlog", json={"baglanti": VLOG}).status_code == 200
    sicil_ver(bid, okuyucu)
    assert baskan().post(yol, json={"sonuc": "basarili"}).status_code == 422
    assert baskan().post(yol, json={"sonuc": "basarili", "kabul_gun": 21}).status_code == 422
    assert c.post(yol, json={"sonuc": "basarili", "kabul_gun": 20}).status_code == 403
    assert danisman().post(yol, json={"sonuc": "basarili", "kabul_gun": 20}).status_code == 403
    assert baskan().post(yol, json={"sonuc": "basarili", "kabul_gun": 18, "not": "İki gün sayılmadı."}).status_code == 200


# --- sunucuda hesap açma ----------------------------------------------------------------------


def test_hesap_ekle_hoca_hesabi_acar_ve_rolunu_degistirir(db):
    from app.hesap_ekle import hesap_ekle
    from app.modeller import Kullanici

    assert hesap_ekle("uye", "Yeni.Uye@ornek.test", "Yeni Üye") == "yeni.uye@ornek.test hesabı açıldı (uye)."
    assert hesap_ekle("danisman", "yeni.uye@ornek.test", None) == "yeni.uye@ornek.test hesabı güncellendi (danisman)."
    db.expire_all()
    k = db.scalar(select(Kullanici).where(Kullanici.eposta == "yeni.uye@ornek.test"))
    assert getattr(k.rol, "value", k.rol) == "danisman" and k.ad_soyad == "Yeni Üye"
    with pytest.raises(ValueError):
        hesap_ekle("ogrenci", "a@ornek.test", None)
