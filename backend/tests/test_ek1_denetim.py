"""EK-1 denetim kuralları (docs/denetim_kurallari.html; güncel_ayarlar 13. bölüm, 1, 20, 24, 25 ve 44-55).

Beklenen değerler kural sayfasındaki "Doğru" ve "Yanlış" örneklerinden gelir. Okuyucu sahte:
örnek formun doğru cevabı alınır, yalnızca denenen alan değiştirilir. "Bugün" 1 Haziran 2027.
"""

import io
from datetime import date

import pytest
from pypdf import PdfWriter
from pypdf.generic import DictionaryObject, NameObject, NumberObject, StreamObject
from sqlalchemy import delete, select

from app import ayarlar, okuma_isi
from app.ek1_bicim import (
    ad_soyad_gecerli,
    bos_sayilir,
    cep_telefonu_mu,
    dahili_mi,
    eh_coz,
    eposta_gecerli,
    ogrenci_no_sorunu,
    tarih_bicimi_coz,
    telefon_gecerli,
    yetkili_adi_gecerli,
)
from app.kontrol_listesi import KONTROL_LISTESI
from app.modeller import AkademikTakvim, Donem, KontrolMaddesi
from app.okuma.alanlar import BELGELER, EK1
from app.okuma.sahte import SahteOkuyucu, beklenenden_cevap, hepsi_bos, ornek_form_cevaplayici
from app.okuma.sema import cevabi_dogrula, json_semasi
from app.pdf_inceleme import resimleri_bul
from tests.test_basvuru import (  # noqa: F401  (_hazirlik: testin ortak hazırlığı)
    FORMLAR,
    ORNEKLER,
    _form,
    _hazirlik,
    basvur,
    detay,
    istemci_ac,
    onayla_gonder,
    yukle_dosya,
)

pytestmark = pytest.mark.skipif(not (FORMLAR / "beklenen.json").exists(), reason="ornek_formlar bağlı değil")

GECTI, OGRENCI, HOCA, DURUR = "gecti", "ogrenci_duzeltmeli", "hocaya_duser", "durur"


# --- yardımcılar ----------------------------------------------------------------------


def cevap_01(**degisiklik) -> dict:
    """Örnek 01'in doğru okunmuş cevabı; anahtar=değer ile alanlar değiştirilir (None: boş)."""
    cevap = beklenenden_cevap(_form("01"), EK1)
    for anahtar, deger in degisiklik.items():
        cevap["alanlar"][anahtar] = (
            {"durum": "bos", "deger": None, "emin": "evet"} if deger is None
            else {"durum": "dolu", "deger": deger, "emin": "evet"}
        )
    return cevap


def denetle(cevap: dict, icerik: bytes | None = None, ogrenci: int = 1) -> dict:
    """Öğrenci başvurur, EK-1'i yükler, sahte okuyucu bu cevabı verir; başvurunun detayı döner.

    Öğrencinin sistemde girdiği bilgiler, cevaptaki (belgede yazan) değerlerdir; kontroller onlara uygulanır."""
    return yuklet(cevap, icerik, ogrenci)[2]


def yuklet(cevap: dict, icerik: bytes | None = None, ogrenci: int = 1):
    """denetle gibi; (istemci, başvuru no, detay) döndürür."""
    _, _, baslangic, cumartesi = next(v for v in ORNEKLER.values() if v[1] == ogrenci)
    c = istemci_ac(ogrenci)
    bid = basvur(c, baslangic, cumartesi).json()["id"]
    icerik = icerik or (FORMLAR / ORNEKLER["01"][0]).read_bytes()
    assert yukle_dosya(c, bid, "EK-1", icerik, girilen=cevap).status_code == 202
    okuma_isi.bekleyenleri_isle(okuyucu=SahteOkuyucu(lambda b, t: cevap if t.belge == "EK-1" else hepsi_bos(b, t)))
    return c, bid, detay(c, bid)


def alanlari(d: dict, no: int) -> set[str]:
    return {a["alan"] for a in madde(d, no)["alanlar"]}


def madde(d: dict, no: int) -> dict | None:
    return next((k for k in d["kontroller"] if k["no"] == no), None)


def sonuc(d: dict, no: int) -> str | None:
    m = madde(d, no)
    return m["sonuc"] if m else None


def tc_uret(ilk9: str) -> str:
    """İlk 9 haneden geçerli bir (uydurma) kimlik numarası."""
    h = [int(x) for x in ilk9]
    on = ((h[0] + h[2] + h[4] + h[6] + h[8]) * 7 - (h[1] + h[3] + h[5] + h[7])) % 10
    return ilk9 + str(on) + str((sum(h) + on) % 10)


def pdf_uret(kase: bytes, tarama: bytes) -> bytes:
    """Bütün sayfayı kaplayan bir tarama ve küçük bir yapıştırılmış resim içeren PDF."""
    yazar = PdfWriter()
    sayfa = yazar.add_blank_page(595, 842)

    def resim(veri: bytes, kenar: int):
        nesne = StreamObject()
        nesne.set_data(veri)
        nesne.update({
            NameObject("/Type"): NameObject("/XObject"), NameObject("/Subtype"): NameObject("/Image"),
            NameObject("/Width"): NumberObject(kenar), NameObject("/Height"): NumberObject(kenar),
            NameObject("/ColorSpace"): NameObject("/DeviceGray"), NameObject("/BitsPerComponent"): NumberObject(8),
        })
        return yazar._add_object(nesne)

    icerik = StreamObject()
    icerik.set_data(b"q 595 0 0 842 0 0 cm /Tarama Do Q q 120 0 0 60 380 120 cm /Kase Do Q")
    sayfa[NameObject("/Contents")] = yazar._add_object(icerik)
    sayfa[NameObject("/Resources")] = DictionaryObject({NameObject("/XObject"): DictionaryObject({
        NameObject("/Tarama"): resim(tarama, 4), NameObject("/Kase"): resim(kase, 2),
    })})
    cikti = io.BytesIO()
    yazar.write(cikti)
    return cikti.getvalue()


# --- ortak tanımlar (kural sayfasındaki örnekler) ---------------------------------------


@pytest.mark.parametrize("deger, bos", [
    ("", True), ("-", True), ("—", True), ("yok", True), ("Yok", True), (" - ", True),
    ("İlk staj, yok", False), ("0", False),
])
def test_bos_sayilan_deger(deger, bos):
    assert bos_sayilir(deger) is bos


@pytest.mark.parametrize("deger, beklenen", [
    ("E", True), ("Evet", True), ("e", True), ("H", False), ("Hayır", False), ("HAYIR", False),
    ("", None), ("—", None), ("X", None), ("Ekim", None),
])
def test_eh_alani(deger, beklenen):
    assert eh_coz(deger) is beklenen


@pytest.mark.parametrize("deger, beklenen", [
    ("03.08.2026", date(2026, 8, 3)), ("03/08/2026", date(2026, 8, 3)), ("03-08-2026", date(2026, 8, 3)),
    ("3 Ağustos 2026", date(2026, 8, 3)), ("3 ağustos 2026", date(2026, 8, 3)),
    ("2026-08-03", None),             # sıra gün, ay, yıl olmalı
    ("31.02.2026", None),             # takvimde yok
    ("03.08-2026", None),             # ayraç karışık
    ("3 Agust 2026", None),
])
def test_tarih_bicimi(deger, beklenen):
    assert tarih_bicimi_coz(deger) == beklenen


@pytest.mark.parametrize("deger, gecerli", [
    ("ogrenci1@ornek.test", True), ("ad.soyad@gmail.com", True),
    ("ogrenci1@ornek", False), ("ad soyad@gmail.com", False), ("@gmail.com", False), ("a@@gmail.com", False),
])
def test_eposta_bicimi(deger, gecerli):
    assert eposta_gecerli(deger) is gecerli


@pytest.mark.parametrize("deger, gecerli", [
    ("0850 222 07 24", True), ("+90 216 234 3410", True), ("444 1 234", True),     # kural sayfası: doğru
    ("0266 000 00 10", True), ("(0555) 000-00-01", True), ("905550000001", True),
    ("612 1400", False),                                                         # Örnek 06: kısa numara
    ("0612 000 00 00", False), ("10116", False),
])
def test_telefon_bicimi(deger, gecerli):
    assert telefon_gecerli(deger) is gecerli


def test_cep_telefonu_ve_dahili():
    assert cep_telefonu_mu("0555 000 00 01") and cep_telefonu_mu("+90 555 000 0001")
    assert not cep_telefonu_mu("0266 000 00 10") and not cep_telefonu_mu("444 1 234")
    assert dahili_mi("10116") and dahili_mi("Dahili: 116") and not dahili_mi("0266 000 00 10")


@pytest.mark.parametrize("no, sorunlu", [
    ("202313709045", False),                  # kural sayfası: doğru
    ("201213709045", True),                   # yıl 2015'ten önce
    ("20231370904", True),                    # 11 hane
    ("202813709001", True),                   # yıl bu yıldan (2027) sonra
    ("202312709045", True),                   # bölüm kodu yanlış
    ("2023137090A5", True),
])
def test_ogrenci_no_bicimi(no, sorunlu):
    assert (ogrenci_no_sorunu(no, 2027) is not None) is sorunlu


@pytest.mark.parametrize("ad, gecerli", [
    ("Deniz Uydurma", True), ("Çağrı Işıkoğlu Öztürk", True),
    ("Deniz", False), ("D Uydurma", False), ("Deniz Uydurma2", False), ("Deniz-Uydurma", False),
])
def test_ad_soyad_bicimi(ad, gecerli):
    assert ad_soyad_gecerli(ad) is gecerli


@pytest.mark.parametrize("ad, gecerli", [
    ("Doç. Dr. Hüseyin GÜNEŞ", True), ("H. Alper Yılmaz", True), ("Ferit Örnekoğlu", True),   # doğru
    ("Ferit", False), ("Dr. Ferit", False), ("Ferit Örnek0ğlu", False), ("Ferit 2.", False),
])
def test_yetkili_adi_bicimi(ad, gecerli):
    assert yetkili_adi_gecerli(ad) is gecerli


# --- şema ve sahte okuyucu ----------------------------------------------------------------


def test_sema_yeni_alanlari_istiyor():
    sema = json_semasi(EK1)
    alanlar = sema["properties"]["alanlar"]["required"]
    for alan in ("dokuman_no", "ilk_yayin_tarihi", "revizyon_tarihi", "revizyon_no", "sayfa_no", "uyruk",
                 "calisan_sayisi", "muhendis_sayisi_alani", "staj_turu_gun_sayisi", "ogrenci_onay_tarihi"):
        assert alan in alanlar
    assert set(sema["properties"]["degerlendirmeler"]["required"]) == {
        "baslik_kutusu_gecerli", "calisan_sayisi_gecerli", "muhendis_sayisi_ve_alani_gecerli"}
    assert set(sema["properties"]["isaret_incelemeleri"]["required"]) == {
        "isyeri_imzasi", "isyeri_kasesi", "ogrenci_imzasi"}
    assert set(sema["properties"]["kase_bolumleri"]["required"]) == {"firma_bolumu", "yetkili_bolumu"}
    # EK-2'de bu bölümler istenmez
    ek2 = json_semasi(BELGELER["EK-2"])["properties"]
    assert not {"degerlendirmeler", "isaret_incelemeleri", "kase_bolumleri"} & set(ek2)


def test_eksik_cevap_semaya_uymaz():
    cevap = cevap_01()
    del cevap["degerlendirmeler"]
    cevap["isaret_incelemeleri"]["isyeri_kasesi"]["islak"] = "belki"
    sorunlar = cevabi_dogrula(cevap, EK1)
    assert "'degerlendirmeler' yok." in sorunlar and "isyeri_kasesi: inceleme geçersiz." in sorunlar
    assert cevabi_dogrula(cevap_01(), EK1) == [] and cevabi_dogrula(hepsi_bos(None, EK1), EK1) == []


def test_sahte_okuyucu_tarihi_kagittaki_gibi_ve_islak_verir():
    cevap = cevap_01()
    assert cevap["alanlar"]["ogrenci_onay_tarihi"]["deger"] == "25.05.2027"
    assert cevap["alanlar"]["ilk_yayin_tarihi"]["deger"] == "19.03.2025"
    assert cevap["degerlendirmeler"]["baslik_kutusu_gecerli"] == "evet"
    assert cevap["isaret_incelemeleri"]["isyeri_kasesi"] == {"islak": "evet", "duz_zemin": "yok", "keskin_kenar": "hayir"}


def test_sahte_okuyucu_emin_olmadigi_alani_doner():
    form = next(f for f in __import__("json").loads((FORMLAR / "beklenen.json").read_text(encoding="utf-8"))["formlar"]
                if f["dosya"] == "EK-1_09_sari_alan.pdf")
    assert form["emin_degil_alanlar"] == ["dogum_tarihi"]
    cevap = ornek_form_cevaplayici(FORMLAR)(
        type("B", (), {"icerik": (FORMLAR / form["dosya"]).read_bytes()})(), EK1)
    assert cevap["alanlar"]["dogum_tarihi"]["emin"] == "hayir"
    assert all(d["emin"] == "evet" for k, d in cevap["alanlar"].items() if k != "dogum_tarihi")


# --- kontrol listesi ve panel ------------------------------------------------------------


def test_kontrol_listesinde_44_55_acik_kapatilabilir_ve_ek1ada_da_gecerli():
    liste = {no: (belge, aciklama, karar, sorun, sabit) for no, belge, aciklama, karar, sorun, sabit in KONTROL_LISTESI}
    assert set(range(1, 59)) == set(liste)          # 56-58: belgenin girilen bilgilerle doğrulanması
    for no in (56, 57, 58):
        assert liste[no][0] == "EK-1, EK-1A, EK-2" and not liste[no][4]
    for no in range(44, 56):
        assert liste[no][0] == "EK-1, EK-1A" and liste[no][3] == "mesaj" and not liste[no][4]   # EK-1A uyarlaması
    assert liste[50][2] == liste[51][2] == "Yapay zeka"
    assert liste[20][3] == "mesaj"
    assert liste[24][2] == liste[25][2] == "Yapay zeka ve PDF incelemesi"


def test_panelden_kapatilan_yeni_madde_calismaz(db):
    for m in db.scalars(select(KontrolMaddesi).where(KontrolMaddesi.no.in_([44, 47]))):
        m.acik = False
    db.commit()
    d = denetle(cevap_01(ogrenci_no="20231370904", telefon="0266 000 00 10"))
    assert madde(d, 44) is None and madde(d, 47) is None


def test_hatasiz_form_yeni_maddelerden_geciyor():
    d = denetle(cevap_01())
    for no in (1, 24, 25, *range(44, 56)):
        assert sonuc(d, no) == GECTI, (no, madde(d, no))
    assert d["durum"] == "onay_bekliyor"


# --- 1: başlık kutusu (EK-1'de karar modelin) ----------------------------------------------


def test_1_baslik_kutusu_model_hayir_derse_mesaj():
    cevap = cevap_01(revizyon_no="00", revizyon_tarihi="14/07/2026")     # Örnek 02: elle yazılmış tarih
    cevap["degerlendirmeler"]["baslik_kutusu_gecerli"] = "hayir"
    m = madde(denetle(cevap), 1)
    assert m["sonuc"] == OGRENCI and not m["duzeltilebilir"]
    assert "Revizyon no: 00" in m["mesaj"] and "Revizyon tarihi: 14/07/2026" in m["mesaj"]
    assert "İlk yayın tarihi: 19.03.2025" in m["mesaj"] and "Sayfa no: 1/1" in m["mesaj"]


def test_1_ilk_surum_gecerli():
    cevap = cevap_01(revizyon_no="00", revizyon_tarihi=None)
    assert cevap["degerlendirmeler"]["baslik_kutusu_gecerli"] == "evet"   # model iki sürümü de tanır
    assert sonuc(denetle(cevap), 1) == GECTI


def test_1_model_emin_degilse_hocaya():
    cevap = cevap_01()
    cevap["degerlendirmeler"]["baslik_kutusu_gecerli"] = "emin_degil"
    m = madde(denetle(cevap), 1)
    assert m["sonuc"] == HOCA and m["dikkat"]


# --- 20: güz dersleri ---------------------------------------------------------------------


def test_20_guz_baslamadan_bitmiyorsa_mesaj(db):
    db.execute(delete(AkademikTakvim).where(AkademikTakvim.akademik_yil == "2027-2028",
                                            AkademikTakvim.olay == "guz_yariyili"))
    db.add(AkademikTakvim(akademik_yil="2027-2028", olay="guz_yariyili",
                          baslangic=date(2027, 7, 26), bitis=date(2028, 1, 10)))
    db.commit()
    m = madde(denetle(cevap_01()), 20)
    assert m["sonuc"] == OGRENCI and not m["duzeltilebilir"] and "güz" in m["mesaj"]


# --- 24, 25: ıslak, yapıştırılmamış --------------------------------------------------------


def test_19_kase_resim_olarak_eklenmisse_mesaj():
    cevap = cevap_01()
    cevap["isaret_incelemeleri"]["isyeri_kasesi"] = {"islak": "hayir", "duz_zemin": "var", "keskin_kenar": "evet"}
    m = madde(denetle(cevap), 24)
    assert m["sonuc"] == OGRENCI and not m["duzeltilebilir"]
    assert "ıslak değil" in m["mesaj"] and "düz renkli" in m["mesaj"]


def test_22_yesil_zeminli_imza_fotografi_mesaj():
    # Örnek 14: yeşil zeminli bir imza fotoğrafı yapıştırılmış.
    cevap = cevap_01()
    cevap["isaret_incelemeleri"]["ogrenci_imzasi"]["duz_zemin"] = "var"
    d = denetle(cevap)
    assert sonuc(d, 25) == OGRENCI and sonuc(d, 24) == GECTI


def test_20_imza_islakligi_emin_degilse_hocaya():
    cevap = cevap_01()
    cevap["isaret_incelemeleri"]["isyeri_imzasi"]["islak"] = "emin_degil"
    m = madde(denetle(cevap), 24)
    assert m["sonuc"] == HOCA and m["dikkat"]


def test_ogrenci_imzasi_net_degilse_artik_hocaya():
    cevap = cevap_01()
    cevap["isaretler"]["ogrenci_imzasi"] = "emin_degil"
    assert sonuc(denetle(cevap), 25) == HOCA


def test_pdfde_ayri_eklenmis_resim_hocaya():
    d = denetle(cevap_01(), icerik=pdf_uret(b"\x01\x02\x03\x04", bytes(range(16))))
    for no in (24, 25):
        m = madde(d, no)
        assert m["sonuc"] == HOCA and "ayrı eklenmiş 1 resim" in m["mesaj"]


def test_ayni_kase_resmi_baska_ogrencide_birebir_tekrar_ediyor():
    # Örnek 04 ve 15: birebir aynı kaşe görüntüsü. Taramalar farklı, kaşe resmi aynı.
    kase = b"\x09\x08\x07\x06"
    denetle(cevap_01(), icerik=pdf_uret(kase, bytes(range(16))), ogrenci=1)
    m = madde(denetle(cevap_01(), icerik=pdf_uret(kase, bytes(range(1, 17))), ogrenci=2), 24)
    assert m["sonuc"] == HOCA and "başka bir öğrencinin belgesinde" in m["mesaj"]


def test_ayni_ogrencinin_kendi_belgesi_tekrar_sayilmaz():
    kase = b"\x05\x05\x05\x05"
    c = istemci_ac(1)
    bid = basvur(c, ORNEKLER["01"][2]).json()["id"]
    yukle_dosya(c, bid, "EK-1", pdf_uret(kase, bytes(range(16))))
    yukle_dosya(c, bid, "EK-1", pdf_uret(kase, bytes(range(2, 18))))      # aynı öğrenci yeniden yükledi
    okuma_isi.bekleyenleri_isle(okuyucu=SahteOkuyucu(lambda b, t: cevap_01()))
    m = madde(detay(c, bid), 24)
    assert "başka bir öğrencinin" not in m["mesaj"] and "ayrı eklenmiş" in m["mesaj"]


def test_model_yapistirilmis_derse_pdf_bulgusu_ayrica_eklenmez():
    cevap = cevap_01()
    cevap["isaret_incelemeleri"]["isyeri_kasesi"]["keskin_kenar"] = "evet"
    m = madde(denetle(cevap, icerik=pdf_uret(b"\x01\x01\x01\x01", bytes(range(16)))), 24)
    assert m["sonuc"] == OGRENCI and "ayrı eklenmiş" not in m["mesaj"]


def test_pdf_inceleme_taramayi_saymaz():
    resimler = resimleri_bul(pdf_uret(b"\x01\x02\x03\x04", bytes(range(16))))
    assert len(resimler) == 1 and resimler[0]["sayfa"] == 1 and resimler[0]["oran"] < 0.05
    assert resimleri_bul((FORMLAR / ORNEKLER["01"][0]).read_bytes()) == []      # taranmış sayfa
    assert resimleri_bul(b"%PDF-1.4 bozuk") is None


# --- 44-47: öğrenci --------------------------------------------------------------------------


@pytest.mark.parametrize("no, beklenen", [
    ("202313709001", GECTI), ("201213709045", OGRENCI), ("20231370904", OGRENCI),
])
def test_44_ogrenci_no(no, beklenen):
    assert sonuc(denetle(cevap_01(ogrenci_no=no)), 44) == beklenen


@pytest.mark.parametrize("ad, beklenen", [("Deniz Uydurma", GECTI), ("Deniz", OGRENCI), ("Deniz Uydurm4", OGRENCI)])
def test_45_ad_soyad(ad, beklenen):
    assert sonuc(denetle(cevap_01(ad_soyad=ad)), 45) == beklenen


@pytest.mark.parametrize("tc, uyruk, beklenen", [
    (tc_uret("991234567"), None, OGRENCI),         # Örnek 01: 99 ile başlıyor, uyruk yok
    (tc_uret("991234567"), "Suriye", GECTI),
    ("10000071368", None, GECTI),                   # uyruk yalnızca 99'da aranır
])
def test_46_uyruk(tc, uyruk, beklenen):
    d = denetle(cevap_01(tc_kimlik_no=tc, uyruk=uyruk))
    assert sonuc(d, 46) == beklenen and sonuc(d, 5) == GECTI
    assert sonuc(d, 4) == GECTI           # uyruk boş kalabilir


@pytest.mark.parametrize("telefon, beklenen", [
    ("0555 000 00 01", GECTI), ("+90 555 000 0001", GECTI), ("0266 000 00 10", OGRENCI),
])
def test_47_cep_telefonu(telefon, beklenen):
    assert sonuc(denetle(cevap_01(telefon=telefon)), 47) == beklenen


def test_ogrenci_telefonu_bossa_4_soyler():
    # Örnek 03 ve 16: telefon yazılmamış, yalnızca e-posta var.
    d = denetle(cevap_01(telefon=None))
    assert sonuc(d, 4) == OGRENCI and "telefon" in alanlari(d, 4)


# --- 48, 49: firma ve yetkili iletişim, kaşe istisnası ----------------------------------------


def _kase(cevap, bolum, kase="var", telefon=None, eposta=None):
    cevap["kase_bolumleri"][bolum] = {"kase": kase, "telefon": telefon, "eposta": eposta}
    return cevap


@pytest.mark.parametrize("telefon, beklenen", [
    ("0850 222 07 24", GECTI), ("+90 216 234 3410", GECTI), ("444 1 234", GECTI),
    ("612 1400", OGRENCI),                                 # Örnek 06: kısa numara
    ("612 1400 / 0266 000 00 10", GECTI),                  # en az biri biçime uyuyor
])
def test_48_firma_telefonu(telefon, beklenen):
    assert sonuc(denetle(cevap_01(isyeri_telefon=telefon)), 48) == beklenen


def test_48_firma_telefonu_bos_kasede_varsa_gecer():
    cevap = _kase(cevap_01(isyeri_telefon=None), "firma_bolumu", telefon="0266 000 00 10")
    d = denetle(cevap)
    assert sonuc(d, 48) == GECTI and sonuc(d, 4) == GECTI


def test_48_firma_telefonu_bos_kase_yoksa_mesaj():
    d = denetle(cevap_01(isyeri_telefon=None))
    assert sonuc(d, 48) == OGRENCI and sonuc(d, 4) == GECTI      # boşluğa 4 değil 48 bakar


def test_48_kaşe_net_degilse_hocaya():
    assert sonuc(denetle(_kase(cevap_01(isyeri_telefon=None), "firma_bolumu", kase="emin_degil")), 48) == HOCA


def test_48_yetkilide_dahili_firma_numarasi_varken_dogru():
    # Örnek 06: firma numarası yazılıyken dahili numara (10116).
    assert sonuc(denetle(cevap_01(yetkili_telefon="10116")), 48) == GECTI


def test_48_yetkilide_dahili_firma_numarasi_yokken_yanlis():
    assert sonuc(denetle(cevap_01(yetkili_telefon="10116", isyeri_telefon="612 1400")), 48) == OGRENCI


def test_18_yetkili_telefonu_bos_kasede_numara_yok():
    # Örnek 16: alan boş, kaşede de numara yok.
    cevap = _kase(cevap_01(yetkili_telefon=None), "yetkili_bolumu", telefon=None)
    assert sonuc(denetle(cevap), 48) == OGRENCI


def test_49_firma_epostasi_bos_kase_yok():
    # Örnek 11: alan boş, kaşe de yok.
    d = denetle(cevap_01(isyeri_eposta=None))
    assert sonuc(d, 49) == OGRENCI and sonuc(d, 4) == GECTI


def test_49_kasede_eposta_varsa_bos_kalabilir():
    cevap = _kase(cevap_01(isyeri_eposta=None, yetkili_eposta=None), "firma_bolumu", eposta="bilgi@firma1.test")
    _kase(cevap, "yetkili_bolumu", eposta="yetkili@firma1.test")
    assert sonuc(denetle(cevap), 49) == GECTI


def test_49_kase_olsa_da_dolu_alan_kurala_uymali():
    cevap = _kase(cevap_01(isyeri_eposta="bilgi@firma1"), "firma_bolumu", eposta="bilgi@firma1.test")
    assert sonuc(denetle(cevap), 49) == OGRENCI


# --- 50, 51: modelle karar ---------------------------------------------------------------------


@pytest.mark.parametrize("deger, karar, beklenen", [
    ("elli", "evet", OGRENCI), ("0", "hayir", OGRENCI), ("25", "hayir", GECTI), ("çok", "emin_degil", OGRENCI),
])
def test_50_calisan_sayisi_girilen_bilgiden(deger, karar, beklenen):
    """Bilgi sistemde girildiği için modelin kararına bakılmaz; kod girilen sayıya bakar."""
    cevap = cevap_01(calisan_sayisi=deger)
    cevap["degerlendirmeler"]["calisan_sayisi_gecerli"] = karar
    assert sonuc(denetle(cevap), 50) == beklenen


@pytest.mark.parametrize("deger, karar, beklenen", [
    ("2 (Bilgisayar Mühendisi)", "evet", GECTI), ("10 Elektronik, 20 Makine", "evet", GECTI),
    ("18", "hayir", OGRENCI),                                    # Örnek 01: alan belirtilmemiş
])
def test_51_muhendis_sayisi_ve_alani(deger, karar, beklenen):
    cevap = cevap_01(muhendis_sayisi_alani=deger)
    cevap["degerlendirmeler"]["muhendis_sayisi_ve_alani_gecerli"] = karar
    assert sonuc(denetle(cevap), 51) == beklenen


@pytest.mark.parametrize("deger", ["0", "0 (Bilgisayar Müh.)", "yok", "Yok", "YOK"])
def test_muhendis_yok_yazilmissa_yalnizca_11(deger):
    cevap = cevap_01(muhendis_sayisi_alani=deger)
    cevap["degerlendirmeler"]["muhendis_sayisi_ve_alani_gecerli"] = "hayir"
    d = denetle(cevap)
    assert sonuc(d, 11) == DURUR
    assert sonuc(d, 51) is None and sonuc(d, 4) == GECTI


def _net_degil(*anahtarlar, **degisiklik) -> dict:
    cevap = cevap_01(**degisiklik)
    for a in anahtarlar:
        cevap["alanlar"][a]["emin"] = "hayir"
    return cevap


@pytest.mark.parametrize("alan", [
    "ucret_aliyor_mu", "muhendis_sayisi_alani", "yurt_disi", "faaliyet_alani", "isyeri_telefon", "yetkili_ad",
    "isyeri_adi", "calisan_sayisi",
])
def test_net_okunamayan_alan_ogrenciye_yanlis_okunmus_deyince_hocaya(alan):
    """Girilen bilgiyle karşılaştırılan alan belgede net okunamazsa öğrenci görür (56); "Formumda doğru
    yazıyor, yanlış okunmuş" derse komisyona işaretli düşer ve öğrenciyi engellemez."""
    c, bid, d = yuklet(_net_degil(alan))
    assert sonuc(d, 56) == OGRENCI and alanlari(d, 56) == {alan} and "net okunamadı" in madde(d, 56)["mesaj"]
    assert not any(k["dikkat"] for k in d["kontroller"])
    d = c.put(f"/api/basvurular/{bid}/yanlis-okunmus", json={"belge": "EK-1", "alan": alan}).json()
    assert sonuc(d, 56) == HOCA and {k["no"] for k in d["kontroller"] if k["dikkat"]} == {56}
    assert alanlari(d, 56) == {alan} and d["durum"] == "onay_bekliyor"


@pytest.mark.parametrize("alan, no", [("ogrenci_onay_tarihi", 25)])   # sistemde girilmez, belgeden okunur
def test_net_okunamayan_zorunlu_alan_hocaya(alan, no):
    d = denetle(_net_degil(alan))
    assert {k["no"] for k in d["kontroller"] if k["dikkat"]} == {no}
    assert alanlari(d, no) == {alan} and "net okunamadı" in madde(d, no)["mesaj"]
    assert d["durum"] == "onay_bekliyor"                 # öğrenciyi engellemez


@pytest.mark.parametrize("alan", [
    "faks", "onceki_stajlar", "uyruk",                   # boş kalabilir (ilk staj, TC 99 değil)
    "dogum_tarihi", "cumartesi", "staj_turu_gun_sayisi",  # EK-3'te sarı görünür
])
def test_net_okunamayan_diger_alanlar_hocaya_dusmez(alan):
    assert not any(k["dikkat"] for k in denetle(_net_degil(alan))["kontroller"])


def test_net_okunamayan_uyruk_tc_99_ise_ogrenciye():
    """Uyruk sistemde girildi (46 girilene bakar); belgede net okunamaması 56'da öğrenciye gösterilir."""
    d = denetle(_net_degil("uyruk", tc_kimlik_no=tc_uret("991234567"), uyruk="Azerbaycan"))
    assert sonuc(d, 46) == GECTI and sonuc(d, 56) == OGRENCI and alanlari(d, 56) == {"uyruk"}


def test_net_okunamayan_muhendis_51_kapaliysa_11_girilene_bakar(db):
    db.scalar(select(KontrolMaddesi).where(KontrolMaddesi.no == 51)).acik = False
    db.commit()
    d = denetle(_net_degil("muhendis_sayisi_alani"))
    assert sonuc(d, 11) == GECTI and sonuc(d, 51) is None and sonuc(d, 4) == GECTI
    assert sonuc(d, 56) == OGRENCI and alanlari(d, 56) == {"muhendis_sayisi_alani"}


def test_net_okunamayan_alani_ogrenci_bosla_birlikte_engellenir():
    """Aynı maddede boş alan da varsa öğrenci düzeltir; yalnızca net okunamayan kalınca hocaya gider."""
    d = denetle(_net_degil("yurt_disi", faaliyet_alani=None))
    assert sonuc(d, 4) == OGRENCI


def test_muhendis_alani_bossa_yalnizca_51():
    d = denetle(cevap_01(muhendis_sayisi_alani=None))
    assert sonuc(d, 51) == OGRENCI
    assert sonuc(d, 4) == GECTI and sonuc(d, 11) is None


# --- 52, 53 ------------------------------------------------------------------------------------


@pytest.mark.parametrize("deger, beklenen", [("H", GECTI), ("Hayır", GECTI), ("Evet", GECTI), ("X", OGRENCI)])
def test_52_eh_alanlari(deger, beklenen):
    d = denetle(cevap_01(yurt_disi=deger, ucret_aliyor_mu=deger if deger != "Evet" else "H"))
    assert sonuc(d, 52) == beklenen
    if deger == "X":
        assert sonuc(d, 13) == GECTI and sonuc(d, 26) == GECTI      # biçime yalnızca 52 bakar


def test_11_yurt_disi_yalnizca_tire_bos_sayilir():
    # Örnek 10: yalnızca "—". Örnek 13 ve 14: alan boş. Boş sayılır: 4 söyler.
    d = denetle(cevap_01(yurt_disi="—"))
    assert sonuc(d, 4) == OGRENCI and "yurt_disi" in alanlari(d, 4)


@pytest.mark.parametrize("ad, beklenen", [
    ("Doç. Dr. Hüseyin GÜNEŞ", GECTI), ("H. Alper Yılmaz", GECTI), ("Ferit", OGRENCI), ("F3rit Örnek", OGRENCI),
])
def test_53_yetkili_adi(ad, beklenen):
    assert sonuc(denetle(cevap_01(yetkili_ad=ad)), 53) == beklenen


def test_16_gorev_unvani_bossa_4_soyler():
    d = denetle(cevap_01(yetkili_unvan="-"))
    assert "yetkili_unvan" in alanlari(d, 4)


# --- 54: onay tarihi ve 10 gün (23 Aralık 2026) ------------------------------------------------


@pytest.mark.parametrize("tarih, beklenen", [
    ("25.05.2027", GECTI), ("25 Mayıs 2027", GECTI), ("01/06/2027", GECTI),    # yükleme günü de olur
    ("02.06.2027", OGRENCI),                   # yüklemeden sonra
    ("2027-05-25", OGRENCI),                   # biçim: gün, ay, yıl değil
])
def test_54_onay_tarihi(tarih, beklenen):
    assert sonuc(denetle(cevap_01(ogrenci_onay_tarihi=tarih)), 54) == beklenen


def test_54_yukleme_baslangictan_en_az_10_gun_once_degilse_komisyona_duser(db):
    # Staj 5 Temmuz, yükleme 1 Haziran: 34 gün; 10 gün kuralına uyar. Ayar 40 olunca yetmez
    # (sayı ayardan gelir). Geç başvuru engellenmez: uyarıyla komisyona işaretli düşer.
    donem = db.scalar(select(Donem))
    assert ayarlar.deger(db, donem.id, "teslim_en_az_gun_once") == 10
    ayarlar.degistir(db, donem.id, "teslim_en_az_gun_once", degistiren_id=None, yeni_deger=40)
    db.commit()
    m = madde(denetle(cevap_01()), 54)
    assert m["sonuc"] == "hocaya_duser" and m["dikkat"]
    assert "en az 40 gün" in m["mesaj"] and "geçersiz sayılabilir" in m["mesaj"]


# --- 55: staj türü ve gün sayısı -----------------------------------------------------------------


@pytest.mark.parametrize("deger, beklenen", [
    ("Yaz stajı 1, 20 iş günü", GECTI), ("20 gün", GECTI),
    ("Yaz stajı 1, 25 iş günü", OGRENCI),       # Örnek 19: 25 iş günü
])
def test_55_gun_sayisi(deger, beklenen):
    d = denetle(cevap_01(staj_turu_gun_sayisi=deger))
    assert sonuc(d, 55) == beklenen and madde(d, 16) is None       # EK-1'de 16 yerine 55


def test_55_kapaliyken_16_calisir(db):
    db.scalar(select(KontrolMaddesi).where(KontrolMaddesi.no == 55)).acik = False
    db.commit()
    d = denetle(cevap_01(staj_turu_gun_sayisi="Yaz stajı 1, 25 iş günü"))
    assert sonuc(d, 16) == OGRENCI and madde(d, 55) is None


# --- sarı alan (EK-3) ------------------------------------------------------------------------------


def test_sari_alan_ornegi_ek3te_sari_ve_onaylanamaz():
    c = istemci_ac(3)
    bid = basvur(c, ORNEKLER["03"][2], False).json()["id"]
    yukle_dosya(c, bid, "EK-1", (FORMLAR / "EK-1_09_sari_alan.pdf").read_bytes())
    okuma_isi.bekleyenleri_isle(okuyucu=SahteOkuyucu(ornek_form_cevaplayici(FORMLAR)))
    ek3 = c.get(f"/api/basvurular/{bid}/ek3").json()
    hucre = next(h for h in ek3["ogrenci_bilgileri"] if h["alan"] == "dogum_tarihi")
    # EK-3 girilen bilgiden dolar; belgede net okunamayan alan sarıdır
    assert hucre["sari"] and hucre["deger"] and ek3["sari_alanlar"] and not ek3["tamam"]
    assert "yanlış okunmuş" in c.post(f"/api/basvurular/{bid}/onay").json()["detail"]["mesaj"]
    # Bilgi sistemde girildiği için elle düzeltilmez
    assert c.put(f"/api/basvurular/{bid}/duzeltme",
                 json={"belge": "EK-1", "alan": "dogum_tarihi", "deger": "2004-11-02"}).status_code == 422
    c.put(f"/api/basvurular/{bid}/yanlis-okunmus", json={"belge": "EK-1", "alan": "dogum_tarihi"})
    hucre = next(h for h in c.get(f"/api/basvurular/{bid}/ek3").json()["ogrenci_bilgileri"]
                 if h["alan"] == "dogum_tarihi")
    assert not hucre["sari"] and hucre["duzeltildi"]
    assert onayla_gonder(c, bid).status_code == 200
