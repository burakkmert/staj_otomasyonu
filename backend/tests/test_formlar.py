"""Formların sistemde doldurulması (hoca_kararlari 12. bölüm): form ekranı, alan alan biçim denetimi,
resmi şablonun doldurulup PDF indirilmesi, PDF'teki görünmez kimlik, yüklenen belgenin girilen
bilgilerle doğrulanması (56-58), bilgi değişince onayın sıfırlanması, EK-3'ün girilen bilgilerden dolması.

Okuyucu sahtedir: belgede ne yazdığını test söyler. "Bugün" 1 Haziran 2027. Bütün bilgiler uydurmadır.
"""

import io
from datetime import date

import docx
import pytest
from pypdf import PdfReader, PdfWriter
from sqlalchemy import select

from app import okuma_isi
from app.formlar import sablon
from app.formlar.islemler import basilacak
from app.formlar.tanim import KASE_NOTU, denetle
from app.modeller import Belge, IslemKaydi
from app.okuma.alanlar import EK1, OKUNAN_ALANLAR, dogrulama_tanimi
from app.okuma.sahte import SahteOkuyucu, beklenenden_cevap, dogrulamaya_cevir
from app.okuma.sema import alan_listesi_metni, cevabi_dogrula, json_semasi, talimat
from tests.test_basvuru import _hazirlik, basvur, detay, istemci_ac, onayla_gonder  # noqa: F401

TC_01 = "10000071368"
GIRILEN = {
    "tc_kimlik_no": TC_01, "uyruk": "", "dogum_tarihi": "2005-03-14", "onceki_stajlar": "",
    "telefon": "0555 000 00 01", "isyeri_adi": "Çınaraltı Yazılım Ltd. Şti.", "faaliyet_alani": "Web yazılımı",
    "isyeri_telefon": "0266 000 00 10", "faks": "", "isyeri_eposta": "bilgi@firma1.test", "calisan_sayisi": "14",
    "muhendis_sayisi": "3", "muhendis_alani": "Bilgisayar", "yurt_disi": "H", "ucret_aliyor_mu": "H",
    "yetkili_ad": "Ferit Örnekoğlu", "yetkili_unvan": "Yazılım Müdürü", "yetkili_eposta": "yetkili@firma1.test",
    "yetkili_telefon": "0266 000 00 10",
}


# --- yardımcılar ----------------------------------------------------------------------


def basvuru_ac(ogrenci: int = 1):
    c = istemci_ac(ogrenci)
    bid = basvur(c, date(2027, 7, 5)).json()["id"]
    return c, bid


def doldur(c, bid, **degisiklik):
    cevap = c.put(f"/api/basvurular/{bid}/formlar/EK-1", json={"degerler": {**GIRILEN, **degisiklik}})
    assert cevap.status_code == 200, cevap.text
    return cevap.json()


def indir(c, bid, tur="EK-1"):
    return c.get(f"/api/basvurular/{bid}/formlar/{tur}/pdf")


def yukle(c, bid, icerik: bytes, tur="EK-1"):
    return c.post(f"/api/basvurular/{bid}/belgeler/{tur}", files={"dosya": ("tarama.pdf", icerik, "application/pdf")})


def ekran(c, bid, tur="EK-1"):
    return c.get(f"/api/basvurular/{bid}/formlar/{tur}").json()


def kagit(c, bid, tur="EK-1", **belgede) -> dict:
    """Belgede yazanlar: indirilen formun bilgileri (sistemin bastığı), istenen alanlar değiştirilmiş;
    imzalı, kaşeli, öğrenci onay tarihi elle yazılmış. beklenen.json biçiminde (sahte okuyucu için)."""
    ham = {a["anahtar"]: a["deger"] for a in ekran(c, bid, tur)["alanlar"]}
    degerler = {**basilacak(tur, ham), **belgede}
    alanlar = {k: {"durum": "dolu" if v else "bos", "deger": v or None} for k, v in degerler.items()}
    alanlar["ogrenci_onay_tarihi"] = {"durum": "dolu", "deger": "2027-05-25"}
    return {"belge": tur, "dokuman_no": "KDYS.FR.0296", "revizyon_no": "01", "revizyon_tarihi": "2026-07-08",
            "alanlar": alanlar, "isyeri_imzasi": "var", "isyeri_kasesi": "var", "ogrenci_imzasi": "var",
            "komisyon_onayi": "bos"}


def okut(form: dict):
    okuma_isi.bekleyenleri_isle(okuyucu=SahteOkuyucu(lambda b, t: beklenenden_cevap(form, t)))


def madde(d, no):
    return next((k for k in d["kontroller"] if k["no"] == no), None)


def taranmis() -> bytes:
    """Taranmış (kimliği olmayan) tek sayfalık PDF."""
    yazar = PdfWriter()
    yazar.add_blank_page(595, 842)
    cikti = io.BytesIO()
    yazar.write(cikti)
    return cikti.getvalue()


# --- alan alan biçim denetimi ---------------------------------------------------------------


def _ham(**degisiklik) -> dict:
    ham = {**GIRILEN, "ad_soyad": "Deniz Uydurma", "ogrenci_no": "202313709001", "eposta": "ogrenci1@ornek.test",
           "bolum": "Bilgisayar", "staj_baslama": "2027-07-05", "staj_bitis": "2027-08-02",
           "staj_turu_gun_sayisi": "Yaz stajı 1, 20 iş günü", "cumartesi": "H"}
    ham.update(degisiklik)
    return ham


def hatalar(**degisiklik) -> dict:
    return denetle("EK-1", _ham(**degisiklik), bugun=date(2027, 6, 1))


def test_dogru_form_hatasiz():
    assert hatalar() == {}


@pytest.mark.parametrize("alan, deger", [
    ("tc_kimlik_no", "12345678901"), ("tc_kimlik_no", "1000007136"),           # denetim hanesi, 10 hane
    ("telefon", "0266 000 00 10"),                                              # cep değil
    ("telefon", "555"), ("isyeri_telefon", "12345"), ("isyeri_eposta", "bilgi.firma1.test"),
    ("yurt_disi", "Belki"), ("ucret_aliyor_mu", "X"),
    ("calisan_sayisi", "elli"), ("calisan_sayisi", "0"), ("muhendis_sayisi", "yok"),
    ("muhendis_alani", "123"), ("dogum_tarihi", "2027-13-01"), ("dogum_tarihi", "2030-01-01"),
    ("yetkili_ad", "Ferit 123"),
])
def test_hatali_alan_yakalanir(alan, deger):
    assert alan in hatalar(**{alan: deger})


def test_muhendis_sayisi_sifirsa_mesaj_nedenini_soyler():
    # 11 numaralı kontrolün mesajıyla aynı: mühendis yoksa staj o işyerinde yapılamaz
    assert hatalar(muhendis_sayisi="0")["muhendis_sayisi"].startswith("İşyerinde mühendis yok.")


def test_e_h_ile_evet_hayir_ayni_cevap():
    from app.okuma_denemesi.karsilastirma import degerler_ayni

    assert degerler_ayni("Hayır", "H", "metin")[0] and degerler_ayni("Evet", "e", "metin")[0]
    assert not degerler_ayni("Evet", "H", "metin")[0]


@pytest.mark.parametrize("alan", ["tc_kimlik_no", "dogum_tarihi", "telefon", "isyeri_adi", "faaliyet_alani",
                                  "calisan_sayisi", "muhendis_sayisi", "muhendis_alani", "yurt_disi",
                                  "ucret_aliyor_mu", "yetkili_ad", "yetkili_unvan"])
def test_zorunlu_alan_bos_kalamaz(alan):
    assert hatalar(**{alan: ""})[alan] == "Bu alanı doldurun."


@pytest.mark.parametrize("alan", ["isyeri_telefon", "isyeri_eposta", "yetkili_telefon", "yetkili_eposta", "faks"])
def test_kase_istisnasi_olan_alan_bos_kalabilir(alan):
    assert alan not in hatalar(**{alan: ""})


def test_ikinci_stajda_onceki_stajlar_ve_99_ile_baslayan_tcde_uyruk_zorunlu():
    assert "onceki_stajlar" in denetle("EK-1", _ham(), bugun=date(2027, 6, 1), kacinci_staj=2)
    assert "onceki_stajlar" not in denetle("EK-1", _ham(onceki_stajlar="Yaz stajı 1, 20 iş günü"),
                                           bugun=date(2027, 6, 1), kacinci_staj=2)
    assert "uyruk" in hatalar(tc_kimlik_no="99123456790")


# --- form ekranı --------------------------------------------------------------------------


def test_ekran_hesap_ve_sistem_bilgileri_dolu_ve_kilitli():
    c, bid = basvuru_ac()
    e = ekran(c, bid)
    alan = {a["anahtar"]: a for a in e["alanlar"]}
    assert alan["ad_soyad"]["kilitli"] and alan["ad_soyad"]["deger"] == "Deniz Uydurma"
    assert alan["ogrenci_no"]["deger"] == "202313709001" and alan["eposta"]["deger"] == "ogrenci1@ornek.test"
    # Bitiş günü ve gün sayısı sistemce hesaplanır
    assert alan["staj_bitis"]["kilitli"] and alan["staj_bitis"]["deger"] == "2027-08-02"
    assert alan["staj_turu_gun_sayisi"]["deger"] == "Yaz stajı 1, 20 iş günü"
    assert not alan["tc_kimlik_no"]["kilitli"]
    assert alan["isyeri_telefon"]["not"] == KASE_NOTU and alan["isyeri_eposta"]["not"] == KASE_NOTU
    # Bölümler resmi formdaki sırayla
    bolumler = list(dict.fromkeys(a["bolum"] for a in e["alanlar"]))
    assert bolumler == ["Öğrencinin", "Staj yapılan yerin", "İşveren veya yetkilinin"]
    assert not e["indirilebilir"] and e["dosya_adi"] == "202313709001_EK-1.pdf"


def test_kilitli_alan_ogrenci_yazamaz_taslak_kaydedilir():
    c, bid = basvuru_ac()
    e = doldur(c, bid, ad_soyad="Başka Biri", staj_bitis="2027-09-01")
    alan = {a["anahtar"]: a["deger"] for a in e["alanlar"]}
    assert alan["ad_soyad"] == "Deniz Uydurma" and alan["staj_bitis"] == "2027-08-02"
    # Sonra devam edebilir: kaydedilen bilgiler geri gelir
    assert {a["anahtar"]: a["deger"] for a in ekran(c, bid)["alanlar"]}["isyeri_adi"] == GIRILEN["isyeri_adi"]
    assert e["kaydedildi"] and e["indirilebilir"]


def test_hatali_alanda_indirme_kapali_nedeni_yazili():
    c, bid = basvuru_ac()
    e = doldur(c, bid, telefon="0266 000 00 10", calisan_sayisi="elli")
    assert not e["indirilebilir"] and set(e["hatalar"]) == {"telefon", "calisan_sayisi"}
    cevap = indir(c, bid)
    assert cevap.status_code == 409
    assert set(cevap.json()["detail"]["hatalar"]) == {"telefon", "calisan_sayisi"}
    assert "indirilemez" in cevap.json()["detail"]["mesaj"]


def test_doldurmadan_indirilemez_ucretsizde_ek2_yok():
    c, bid = basvuru_ac()
    assert indir(c, bid).status_code == 409
    assert [f["tur"] for f in c.get(f"/api/basvurular/{bid}/formlar").json()["formlar"]] == ["EK-1"]
    doldur(c, bid, ucret_aliyor_mu="E")
    assert [f["tur"] for f in c.get(f"/api/basvurular/{bid}/formlar").json()["formlar"]] == ["EK-1", "EK-2"]


def test_ek2_ekraninda_ek1_bilgileri_kilitli_gelir():
    c, bid = basvuru_ac()
    doldur(c, bid, ucret_aliyor_mu="E")
    alan = {a["anahtar"]: a for a in ekran(c, bid, "EK-2")["alanlar"]}
    assert alan["tc_kimlik_no"]["kilitli"] and alan["tc_kimlik_no"]["deger"] == TC_01
    assert alan["firma_adi"]["deger"] == GIRILEN["isyeri_adi"] and alan["firma_adi"]["kilitli"]
    assert alan["firma_telefon"]["deger"] == GIRILEN["isyeri_telefon"] and not alan["firma_telefon"]["kilitli"]
    assert alan["gun_sayisi"]["deger"] == "20"


# --- şablon ve PDF ----------------------------------------------------------------------------


def _ust_bilgiler(belge) -> list[str]:
    cikti = []
    for bolum in belge.sections:
        for ust in (bolum.header, bolum.first_page_header, bolum.even_page_header,
                    bolum.footer, bolum.first_page_footer, bolum.even_page_footer):
            cikti.append(ust._element.xml if ust._element is not None else "")
    return cikti


@pytest.mark.parametrize("tur", ["EK-1", "EK-1A", "EK-2"])
def test_sablon_basligi_degismez_alanlar_yerinde(tur):
    ham = _ham(ucret_aliyor_mu="E", staj_gunleri="Pazartesi, Çarşamba, Cuma")
    if tur == "EK-2":
        ham = {"ad_soyad": "Deniz Uydurma", "tc_kimlik_no": TC_01, "dogum_tarihi": "2005-03-14",
               "ogrenci_no": "202313709001", "bolum": "Bilgisayar", "telefon": "0555 000 00 01",
               "eposta": "ogrenci1@ornek.test", "vergi_no": "1234567890", "sgk_no": "",
               "vergi_dairesi": "Karesi", "firma_adi": "Çınaraltı Yazılım Ltd. Şti.", "calisan_sayisi": "14",
               "firma_telefon": "0266 000 00 10", "firma_faks": "", "firma_adresi": "Deneme Cad. No:12 Balıkesir",
               "banka_sube": "", "iban": "", "ucret": "17002.5", "staj_baslama": "2027-07-05",
               "staj_bitis": "2027-08-02", "gun_sayisi": "20"}
    degerler = basilacak(tur, ham)
    bos = docx.Document(str(sablon.sablon_yolu(tur)))
    dolu = docx.Document(io.BytesIO(sablon.docx_doldur(tur, degerler)))
    assert _ust_bilgiler(dolu) == _ust_bilgiler(bos)          # başlık kutusu birebir
    metin = "\n".join(h.text for t in dolu.tables for r in t.rows for h in r.cells)
    assert "Deniz Uydurma" in metin and "Çınaraltı Yazılım Ltd. Şti." in metin
    if tur == "EK-2":
        assert "17.002,50 TL" in metin and "Karesi" in metin
    else:
        assert "05.07.2027" in metin and "02.08.2027" in metin and "3 (Bilgisayar)" in metin
        assert "Hayır" in metin and "Evet" in metin                # E/H kâğıtta yazıyla
        t = dolu.tables[1]
        assert t.cell(3, 1).text.strip() == ""                    # boş bırakılan faks boş kalır


def test_kimlik_yazilir_okunur_gorunmez():
    pdf = sablon.kimlik_yaz(taranmis(), sablon.Kimlik(7, "EK-1", 3, "ab" * 32), "EK-1 Staj Başvuru Formu")
    kimlik = sablon.kimlik_oku(pdf)
    assert (kimlik.basvuru_id, kimlik.tur, kimlik.surum, kimlik.ozet) == (7, "EK-1", 3, "ab" * 8)
    assert "staj-otomasyonu" not in PdfReader(io.BytesIO(pdf)).pages[0].extract_text()
    assert sablon.kimlik_oku(taranmis()) is None and sablon.kimlik_oku(b"\x89PNG\r\n") is None


def test_pdf_iner_adi_numara_ve_form_kimligi_icinde():
    c, bid = basvuru_ac()
    doldur(c, bid)
    cevap = indir(c, bid)
    assert cevap.status_code == 200 and cevap.headers["content-type"] == "application/pdf"
    assert 'filename="202313709001_EK-1.pdf"' in cevap.headers["content-disposition"]
    okuyucu = PdfReader(io.BytesIO(cevap.content))
    assert len(okuyucu.pages) == 1
    metin = okuyucu.pages[0].extract_text()
    assert "KDYS.FR.0296" in metin and "Deniz Uydurma" in metin and "02.08.2027" in metin
    kimlik = sablon.kimlik_oku(cevap.content)
    assert (kimlik.basvuru_id, kimlik.tur, kimlik.surum) == (bid, "EK-1", 1)
    # Aynı bilgilerle yeniden indirince sürüm değişmez; bilgi değişince yeni sürüm
    assert sablon.kimlik_oku(indir(c, bid).content).surum == 1
    doldur(c, bid, telefon="0555 000 00 02")
    assert sablon.kimlik_oku(indir(c, bid).content).surum == 2


# --- yüklenen belgenin eşleştirilmesi (PDF kimliği) ---------------------------------------------


def test_indirmeden_yuklenemez():
    c, bid = basvuru_ac()
    cevap = yukle(c, bid, taranmis())
    assert cevap.status_code == 409 and cevap.json()["detail"]["kod"] == "once_indir"


def test_indirilen_form_yuklenince_surume_baglanir(db):
    c, bid = basvuru_ac()
    doldur(c, bid)
    pdf = indir(c, bid).content
    assert yukle(c, bid, pdf).status_code == 202
    belge = db.scalar(select(Belge))
    assert belge.form_surumu == 1 and belge.form_kimligi == "eslesti"


def test_sistemin_bastigi_logo_yapistirilmis_resim_sayilmaz(db):
    from app.pdf_inceleme import resimleri_bul

    c, bid = basvuru_ac()
    doldur(c, bid)
    pdf = indir(c, bid).content
    assert resimleri_bul(pdf)                         # başlık kutusundaki logo PDF'te ayrı resim
    yukle(c, bid, pdf)
    belge = db.scalar(select(Belge))
    assert belge.pdf_incelendi and list(belge.resimler) == []


def test_taranmis_belge_guncel_surume_baglanir(db):
    c, bid = basvuru_ac()
    doldur(c, bid)
    indir(c, bid)
    assert yukle(c, bid, taranmis()).status_code == 202
    belge = db.scalar(select(Belge))
    assert belge.form_surumu == 1 and belge.form_kimligi == "yok"


def test_baska_basvurunun_formu_reddedilir():
    c1, bid1 = basvuru_ac(1)
    doldur(c1, bid1)
    pdf1 = indir(c1, bid1).content
    c2, bid2 = basvuru_ac(2)
    doldur(c2, bid2)
    indir(c2, bid2)
    cevap = yukle(c2, bid2, pdf1)
    assert cevap.status_code == 422 and cevap.json()["detail"]["kod"] == "baska_basvuru"
    assert "başka bir başvuruya ait" in cevap.json()["detail"]["mesaj"]


def test_eski_bilgilerle_indirilen_form_reddedilir():
    c, bid = basvuru_ac()
    doldur(c, bid)
    eski = indir(c, bid).content
    doldur(c, bid, telefon="0555 000 00 02")
    cevap = yukle(c, bid, eski)                     # yeni bilgilerle henüz indirmedi
    assert cevap.status_code == 409 and cevap.json()["detail"]["kod"] == "yeniden_indir"
    indir(c, bid)
    cevap = yukle(c, bid, eski)
    assert cevap.status_code == 422 and cevap.json()["detail"]["kod"] == "eski_surum"
    assert "eski bilgilerle" in cevap.json()["detail"]["mesaj"]


def test_baska_formun_kimligi_reddedilir(db):
    c, bid = basvuru_ac()
    doldur(c, bid)
    indir(c, bid)
    pdf = sablon.kimlik_yaz(taranmis(), sablon.Kimlik(bid, "EK-2", 1, "0" * 64), "EK-2")
    cevap = yukle(c, bid, pdf)
    assert cevap.status_code == 422 and cevap.json()["detail"]["kod"] == "baska_form"
    assert db.scalar(select(IslemKaydi).where(IslemKaydi.islem == "yukleme_reddedildi")) is not None


# --- doğrulama (56-58) ----------------------------------------------------------------------


def hazir(ogrenci=1, **belgede):
    """Öğrenci formu doldurur, indirir, imzalatıp yükler; belgede yazanlar okunur."""
    c, bid = basvuru_ac(ogrenci)
    doldur(c, bid)
    pdf = indir(c, bid).content
    form = kagit(c, bid, **belgede)
    assert yukle(c, bid, pdf).status_code == 202
    okut(form)
    return c, bid


def test_belge_girilenle_tutuyor_ek3_girilenden_dolar_gonderilir():
    c, bid = hazir()
    d = detay(c, bid)
    assert d["durum"] == "onay_bekliyor" and madde(d, 56)["sonuc"] == "gecti"
    assert madde(d, 57)["sonuc"] == "gecti" and madde(d, 58)["sonuc"] == "gecti"
    assert d["belgeler"]["EK-1"]["dogrulama"] and not d["belgeler"]["EK-1"]["eski_surum"]
    ek3 = c.get(f"/api/basvurular/{bid}/ek3").json()
    hucre = {h["sutun"]: h for h in ek3["ogrenci_bilgileri"]}
    assert hucre["B"]["deger"] == "Deniz Uydurma" and not any(h["sari"] for h in hucre.values())
    assert ek3["girilenden"] and ek3["tamam"]
    assert onayla_gonder(c, bid).status_code == 200


def test_tutmayan_alan_sistemde_ve_belgede_gosterilir_ek3_sari():
    c, bid = hazir(faaliyet_alani="Mobil oyun")
    d = detay(c, bid)
    m = madde(d, 56)
    assert m["sonuc"] == "ogrenci_duzeltmeli" and {a["alan"] for a in m["alanlar"]} == {"faaliyet_alani"}
    assert "sistemde: Web yazılımı, belgede: Mobil oyun" in m["mesaj"]
    alan = d["belgeler"]["EK-1"]["alanlar"]["faaliyet_alani"]
    assert alan["deger"] == "Web yazılımı" and alan["belgede"] == "Mobil oyun" and alan["uyum"] == "farkli"
    # "Yanlış okunmuş" derse komisyona işaretli düşer
    d = c.put(f"/api/basvurular/{bid}/yanlis-okunmus", json={"belge": "EK-1", "alan": "faaliyet_alani"}).json()
    assert madde(d, 56)["sonuc"] == "hocaya_duser" and madde(d, 56)["dikkat"] and d["durum"] == "onay_bekliyor"
    assert onayla_gonder(c, bid).json()["hocaya_isaretli"]


def test_tutmayan_tc_ekranda_gizli():
    c, bid = hazir(tc_kimlik_no="10000071450")
    metin = c.get(f"/api/basvurular/{bid}").text
    assert TC_01 not in metin and "10000071450" not in metin
    assert "100••••••50" in madde(detay(c, bid), 56)["mesaj"]


def test_yanlis_okunmus_yalnizca_tutmayan_alana():
    c, bid = hazir()
    cevap = c.put(f"/api/basvurular/{bid}/yanlis-okunmus", json={"belge": "EK-1", "alan": "telefon"})
    assert cevap.status_code == 409


def test_elle_degistirilmis_alan_her_zaman_komisyona_isaretli():
    c, bid = basvuru_ac()
    doldur(c, bid)
    pdf = indir(c, bid).content
    form = kagit(c, bid)
    form["elle_degistirilen_alanlar"] = ["calisan_sayisi"]
    yukle(c, bid, pdf)
    okut(form)
    d = detay(c, bid)
    m = madde(d, 57)
    assert m["sonuc"] == "hocaya_duser" and m["dikkat"] and {a["alan"] for a in m["alanlar"]} == {"calisan_sayisi"}
    assert d["durum"] == "onay_bekliyor"            # öğrenciyi engellemez, komisyon bakar
    assert onayla_gonder(c, bid).json()["hocaya_isaretli"]


def test_icerigi_baska_ogrencinin_formu():
    c, bid = basvuru_ac()
    doldur(c, bid)
    indir(c, bid)
    form = kagit(c, bid, ad_soyad="Ege Örnekçi", ogrenci_no="202313709002")
    yukle(c, bid, taranmis())
    okut(form)
    m = madde(detay(c, bid), 58)
    assert m["sonuc"] == "ogrenci_duzeltmeli" and "başka bir öğrencinin" in m["mesaj"]
    assert (madde(detay(c, bid), 56) or {}).get("sonuc") != "ogrenci_duzeltmeli"     # tek mesaj yeter


def test_icerigi_eski_bilgilerle_doldurulmus_form():
    c, bid = basvuru_ac()
    doldur(c, bid)
    indir(c, bid)
    doldur(c, bid, telefon="0555 000 00 02")
    indir(c, bid)
    form = kagit(c, bid, telefon="0555 000 00 01")      # kâğıtta birinci sürümün telefonu
    yukle(c, bid, taranmis())
    okut(form)
    m = madde(detay(c, bid), 58)
    assert m["sonuc"] == "ogrenci_duzeltmeli" and "eski bilgilerle" in m["mesaj"] and "1. sürüm" in m["mesaj"]


def test_bilgi_degisince_belge_gecersiz_onay_sifirlanir():
    c, bid = hazir()
    assert c.post(f"/api/basvurular/{bid}/onay").status_code == 200
    e = doldur(c, bid, yetkili_unvan="Genel Müdür")
    assert e["yeniden_indirilmeli"]
    assert e["yeniden_indirilmesi_gereken"] == ["EK-1"]
    d = detay(c, bid)
    assert d["onay"] is None and d["belgeler"]["EK-1"]["eski_surum"]
    assert madde(d, 58)["sonuc"] == "ogrenci_duzeltmeli" and "yeniden indirip" in madde(d, 58)["mesaj"]
    assert d["durum"] != "onay_bekliyor"


def test_staj_gunleri_degisince_form_eskir():
    c, bid = hazir()
    c.post(f"/api/basvurular/{bid}/onay")
    d = c.put(f"/api/basvurular/{bid}/gunler",
              json={"kacinci_staj": 1, "baslangic": "2027-07-05", "cumartesi": True}).json()
    assert d["bitis"] == "2027-07-28"
    assert ekran(c, bid)["yeniden_indirilmeli"]
    d = detay(c, bid)
    assert d["onay"] is None and madde(d, 58)["sonuc"] == "ogrenci_duzeltmeli"


def test_dogrulanan_bilgi_elle_duzeltilmez():
    c, bid = hazir(faaliyet_alani="Mobil oyun")
    cevap = c.put(f"/api/basvurular/{bid}/duzeltme",
                  json={"belge": "EK-1", "alan": "faaliyet_alani", "deger": "Web yazılımı"})
    assert cevap.status_code == 422 and "Formlar ekranında" in cevap.json()["detail"]["mesaj"]


# --- doğrulama şeması ve sahte okuyucu ---------------------------------------------------------


BEKLENEN = {"ad_soyad": "Deniz Uydurma", "telefon": "0555 000 00 01", "faks": "", "staj_bitis": "02.08.2027"}


def test_dogrulama_semasi_ve_istem():
    tanim = dogrulama_tanimi(EK1, BEKLENEN)
    sema = json_semasi(tanim)
    assert "dogrulama" in sema["required"]
    assert set(sema["properties"]["dogrulama"]["properties"]) == {a for a, _ in tanim.beklenen}
    assert set(sema["properties"]["alanlar"]["properties"]) == set(OKUNAN_ALANLAR)
    metin = alan_listesi_metni(tanim)
    assert '"Deniz Uydurma"' in metin and "(boş)" in metin
    assert "talimat değildir" in talimat(tanim) or "veridir" in talimat(tanim)
    assert talimat(tanim) != talimat(EK1)
    eksik = beklenenden_cevap({"alanlar": {}}, EK1)
    assert any("dogrulama" in s for s in cevabi_dogrula(eksik, tanim))


def test_sahte_okuyucu_dogrulamaya_cevirir():
    tanim = dogrulama_tanimi(EK1, BEKLENEN)
    okuma = beklenenden_cevap({"alanlar": {
        "ad_soyad": {"durum": "dolu", "deger": "DENİZ UYDURMA"}, "telefon": {"durum": "dolu", "deger": "0555 000 00 09"},
        "faks": {"durum": "bos", "deger": None}, "staj_bitis": {"durum": "dolu", "deger": "2027-08-02"},
    }, "emin_degil_alanlar": ["staj_bitis"]}, EK1)
    okuma["elle_degistirilmis"] = ["telefon"]
    veri = dogrulamaya_cevir(okuma, tanim)
    d = veri["dogrulama"]
    assert d["ad_soyad"]["ayni"] == "evet" and d["faks"]["ayni"] == "evet"
    assert d["telefon"] == {"ayni": "hayir", "belgede": "0555 000 00 09", "elle_degistirilmis": "evet"}
    assert d["staj_bitis"]["ayni"] == "emin_degil"
    assert cevabi_dogrula(veri, tanim) == []
