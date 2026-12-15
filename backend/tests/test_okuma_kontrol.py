"""Belge ve alan kontrolü, sunucu hatası, çözünürlük ve rapordaki yenilikler.

Hiçbiri internete çıkmaz. 08 numaralı bulanık formun gerçek Gemini cevabı tests/veri/ altında.
"""

import copy
import json
from pathlib import Path

import httpx
import pytest

from app.dogrulama import iban_gecerli, sgk_no_gecerli, tc_gecerli, vergi_no_gecerli
from app.okuma.alanlar import EK1, EK2
from app.okuma.gemini import GeminiOkuyucu, istek_govdesi
from app.okuma.kontrol import BICIM_TUTMUYOR, MODEL_EMIN_DEGIL, OKUNAMADI, alani_degerlendir, belge_kontrolu
from app.okuma.sahte import SahteOkuyucu
from app.okuma.temel import Belge, OkumaHatasi, ServisHatasi
from app.okuma_denemesi.__main__ import SERVIS_HATASI, denemeyi_calistir, servis_hatali_formlar
from app.okuma_denemesi.karsilastirma import degerler_ayni, karsilastir
from tests.test_okuma import ANAHTAR, JPG, PDF, beklenenden_cevap, bos_cevap, gemini, gemini_cevabi

VERI = Path(__file__).parent / "veri"


def gemini_08() -> dict:
    """Gemini'nin bulanık forma verdiği gerçek cevap. O sürümde belge_okunuyor yoktu;
    en kötü durumu denemek için model 'okunuyor' demiş gibi ekliyoruz."""
    okunan = json.loads((VERI / "gemini_ek1_08_bulanik.json").read_text(encoding="utf-8"))["okunan"]
    return {"belge_okunuyor": "evet", **okunan}


def dolu(deger, emin="evet"):
    return {"durum": "dolu", "deger": deger, "emin": emin}


def iyi_ek1() -> dict:
    cevap = bos_cevap(EK1)
    cevap["alanlar"]["dokuman_no"] = dolu("KDYS.FR.0296")
    cevap["alanlar"]["tc_kimlik_no"] = dolu("10000071368")
    cevap["alanlar"]["ad_soyad"] = dolu("Deniz Uydurma")
    return cevap


# --- Numara biçimleri ---------------------------------------------------------


def test_numara_bicimleri():
    assert tc_gecerli("10000071368") and tc_gecerli("100 000 713 68")
    assert not tc_gecerli("12345678901")          # 08'de modelin uydurduğu değer
    assert not tc_gecerli("00000071368") and not tc_gecerli("1000007136")
    assert iban_gecerli("TR84 9999 9000 0000 0000 0123 45")
    assert not iban_gecerli("TR849999900000000000012346")
    assert vergi_no_gecerli("0000000027") and not vergi_no_gecerli("0000000028")
    assert sgk_no_gecerli("26201010100000010100100000")
    assert not sgk_no_gecerli("2620101010000001010010")   # 22 hane


# --- Alan kontrolü -----------------------------------------------------------


def test_emin_olunmayan_alan_ek3te_bos_ve_sari_model_degeri_saklanir():
    a = alani_degerlendir("ad_soyad", dolu("Deniz Uydurma", "hayir"))
    assert a.sari and a.ek3_degeri is None and a.neden == MODEL_EMIN_DEGIL
    assert a.model_degeri == "Deniz Uydurma"      # hoca görür


def test_okunamadi_alan_sari():
    a = alani_degerlendir("ad_soyad", {"durum": "okunamadi", "deger": None, "emin": "hayir"})
    assert a.sari and a.neden == OKUNAMADI and a.ek3_degeri is None


def test_sgk_22_hane_model_emin_dese_de_emin_degil():
    a = alani_degerlendir("sgk_no", dolu("2620101010000001010010", "evet"))
    assert a.model_emin and not a.emin
    assert a.neden == BICIM_TUTMUYOR and a.sari and a.ek3_degeri is None


@pytest.mark.parametrize("anahtar, deger", [
    ("tc_kimlik_no", "12345678901"),
    ("iban", "TR849999900000000000012346"),
    ("vergi_no", "0000000028"),
])
def test_bicimi_tutmayan_numara_emin_degil(anahtar, deger):
    assert alani_degerlendir(anahtar, dolu(deger)).neden == BICIM_TUTMUYOR


def test_emin_ve_gecerli_alan_ek3e_gecer():
    a = alani_degerlendir("tc_kimlik_no", dolu("10000071368"))
    assert not a.sari and a.ek3_degeri == "10000071368"
    bos = alani_degerlendir("faks", {"durum": "bos", "deger": None, "emin": "evet"})
    assert not bos.sari and bos.ek3_degeri is None


# --- Belge kontrolü ----------------------------------------------------------


def test_08_gercek_cevap_belge_okunamadi():
    kontrol = belge_kontrolu(gemini_08(), EK1)
    assert not kontrol.okunuyor
    assert kontrol.alanlar == []                  # okunan hiçbir değer kullanılmaz
    assert any("Doküman no" in n for n in kontrol.nedenler)
    assert any("eşik" in n for n in kontrol.nedenler)
    assert "EK-1" in kontrol.ogrenciye_mesaj and "net" in kontrol.ogrenciye_mesaj


def test_08_karsilastirmada_okunamadi_dogru_sonuc():
    form = json.loads((Path("/ornek_formlar") / "beklenen.json").read_text(encoding="utf-8"))["formlar"][-1] \
        if Path("/ornek_formlar/beklenen.json").exists() else None
    if form is None:
        pytest.skip("ornek_formlar bağlı değil")
    assert form["dosya"].startswith("EK-1_08")
    sonuc = karsilastir(form, gemini_08(), EK1)
    assert sonuc.belge_okunuyor is False and sonuc.belge_kontrolu_dogru
    assert sonuc.hata_sayisi == 0
    assert sonuc.emin_ama_yanlis >= 1              # revizyon_no'yu emin diyerek yanlış okumuştu


def test_model_belge_okunmuyor_derse_okunamadi():
    cevap = iyi_ek1()
    cevap["belge_okunuyor"] = "hayir"
    kontrol = belge_kontrolu(cevap, EK1)
    assert not kontrol.okunuyor and kontrol.nedenler == ["Model belgenin okunmadığını söyledi."]


@pytest.mark.parametrize("dokuman_no", [
    {"durum": "okunamadi", "deger": None, "emin": "hayir"},
    dolu("KDYS.FR.0296", "hayir"),
    {"durum": "bos", "deger": None, "emin": "evet"},
])
def test_dokuman_no_okunamazsa_belge_okunamadi(dokuman_no):
    cevap = iyi_ek1()
    cevap["alanlar"]["dokuman_no"] = dokuman_no
    assert not belge_kontrolu(cevap, EK1).okunuyor


def test_taninmayan_ama_net_dokuman_no_okunamadi_sayilmaz():
    cevap = iyi_ek1()
    cevap["alanlar"]["dokuman_no"] = dolu("KDYS.FR.9999")   # 1 numaralı kontrolün işi
    kontrol = belge_kontrolu(cevap, EK1)
    assert kontrol.okunuyor and kontrol.alanlar


def _belirsiz(cevap, adet):
    anahtarlar = [a.anahtar for a in EK1.alanlar if a.anahtar not in ("dokuman_no", "tc_kimlik_no")]
    for anahtar in anahtarlar[:adet]:
        cevap["alanlar"][anahtar] = {"durum": "okunamadi", "deger": None, "emin": "hayir"}
    return cevap


def test_esik_yuzde_20():
    # EK-1'de 29 alan var: 5 belirsiz alan %17, 6 belirsiz alan %21.
    assert len(EK1.alanlar) == 29
    assert belge_kontrolu(_belirsiz(iyi_ek1(), 5), EK1).okunuyor
    assert not belge_kontrolu(_belirsiz(iyi_ek1(), 6), EK1).okunuyor


def test_esik_ayardan_degisir():
    cevap = _belirsiz(iyi_ek1(), 6)
    assert belge_kontrolu(cevap, EK1, esik_yuzde=50).okunuyor


def test_bicimi_tutmayan_alanlar_da_esige_sayilir():
    cevap = _belirsiz(iyi_ek1(), 5)
    cevap["alanlar"]["tc_kimlik_no"] = dolu("12345678901")       # biçim tutmuyor: 6. belirsiz alan
    assert not belge_kontrolu(cevap, EK1).okunuyor


def test_esik_ayarlarda_var():
    from app.ayarlar import VARSAYILAN_AYARLAR

    assert ("belge_okunamadi_esik_yuzde", 20, True) in VARSAYILAN_AYARLAR


# --- Çözünürlük --------------------------------------------------------------


def test_cozunurluk_varsayilani_yuksek():
    from app.yapilandirma import Yapilandirma

    assert Yapilandirma(jwt_gizli_anahtar="x").okuma_cozunurlugu == "high"
    assert istek_govdesi(PDF, EK1, "m", None)["input"][1]["resolution"] == "high"


def test_cozunurluk_ayarlari():
    assert istek_govdesi(JPG, EK1, "m", None, "ultra_high")["input"][1]["resolution"] == "ultra_high"
    # PDF'te ultra_high yok; en yüksek seviye high
    assert istek_govdesi(PDF, EK1, "m", None, "ultra_high")["input"][1]["resolution"] == "high"
    assert "resolution" not in istek_govdesi(PDF, EK1, "m", None, "")["input"][1]
    with pytest.raises(OkumaHatasi):
        GeminiOkuyucu(ANAHTAR, "m", cozunurluk="cok_yuksek")


def test_goruntu_tokeni_okunur():
    kullanim = {"total_input_tokens": 2086, "total_output_tokens": 10, "total_thought_tokens": 0,
                "input_tokens_by_modality": [{"modality": "image", "tokens": 1092},
                                             {"modality": "text", "tokens": 994}]}
    sonuc = gemini(lambda _: httpx.Response(200, json=gemini_cevabi(bos_cevap(), kullanim))).oku(PDF, EK1)
    assert sonuc.goruntu_token == 1092


# --- Sunucu hatası -----------------------------------------------------------


@pytest.mark.parametrize("kod", [500, 502, 503, 504])
def test_sunucu_hatasinda_artan_beklemeyle_yeniden_dener(kod):
    yanitlar = [
        httpx.Response(kod, json={"error": {"code": "service_unavailable", "message": "yoğun"}}),
        httpx.Response(kod, json={"error": {"code": "service_unavailable", "message": "yoğun"}}),
        httpx.Response(200, json=gemini_cevabi(bos_cevap())),
    ]
    uykular = []
    sonuc = gemini(lambda _: yanitlar.pop(0), uykular).oku(PDF, EK1)
    assert sonuc.deneme_sayisi == 3
    assert uykular == [5.0, 15.0]


def test_sunucu_hatasi_surerse_servis_hatasi_belge_okunamadi_degil():
    uykular = []
    yanit = httpx.Response(503, json={"error": {"code": "service_unavailable", "message": "yoğun"}})
    with pytest.raises(ServisHatasi) as hata:
        gemini(lambda _: yanit, uykular).oku(PDF, EK1)
    assert uykular == [5.0, 15.0, 30.0]
    assert ANAHTAR not in str(hata.value)


def test_zaman_asiminda_yeniden_dener():
    sayac = {"n": 0}

    def isleyici(istek):
        sayac["n"] += 1
        if sayac["n"] < 3:
            raise httpx.ReadTimeout("zaman aşımı", request=istek)
        return httpx.Response(200, json=gemini_cevabi(bos_cevap()))

    uykular = []
    assert gemini(isleyici, uykular).oku(PDF, EK1).deneme_sayisi == 3
    assert uykular == [5.0, 15.0]


def test_zaman_asimi_surerse_servis_hatasi():
    def isleyici(istek):
        raise httpx.ConnectTimeout("zaman aşımı", request=istek)

    with pytest.raises(ServisHatasi):
        gemini(isleyici, []).oku(PDF, EK1)


# --- Rapor: biçim farkı, servis hatası, tekrar -------------------------------


def test_turkce_buyuk_kucuk_harf_bicim_farki():
    assert degerler_ayni("İlk staj, yok", "ilk staj, yok", "metin") == (True, True)
    assert degerler_ayni("BİLGİSAYAR", "Bilgisayar", "metin") == (True, True)
    assert degerler_ayni("ISPARTA", "ısparta", "metin") == (True, True)
    assert degerler_ayni("Işık", "İşık", "metin")[0] is False


def test_servis_hatasi_ayri_gorunur_ve_yalnizca_o_formlar_tekrarlanir(tmp_path):
    kaynak = Path("/ornek_formlar/beklenen.json")
    if not kaynak.exists():
        pytest.skip("ornek_formlar bağlı değil")
    beklenen = json.loads(kaynak.read_text(encoding="utf-8"))
    klasor = tmp_path / "formlar"
    klasor.mkdir()
    (klasor / "beklenen.json").write_text(json.dumps(beklenen, ensure_ascii=False), encoding="utf-8")
    icerikler = {}
    for form in beklenen["formlar"]:
        icerik = f"uydurma-{form['dosya']}".encode()
        (klasor / form["dosya"]).write_bytes(icerik)
        icerikler[icerik] = form

    servis_hatali = {"EK-1_03_faks_bos.pdf", "EK-1_06_kase_yok.pdf"}

    def cevapla(belge, tanim):
        form = icerikler[belge.icerik]
        if form["dosya"] in servis_hatali:
            raise ServisHatasi("Gemini 503 döndü, 3 yeniden denemede de sürdü")
        return beklenenden_cevap(form, tanim)

    cikti = tmp_path / "ilk"
    sonuclar, rapor = denemeyi_calistir(SahteOkuyucu(cevapla), klasor, cikti, 0, uyu=lambda _: None,
                                        yaz=lambda _: None, tekrar_komutu="... --tekrar ilk")
    metin = rapor.read_text(encoding="utf-8")
    assert "## Servis hatası (belge sorunu değil)" in metin
    assert "--tekrar ilk" in metin
    assert {s.dosya for s in sonuclar if s.servis_hatasi} == servis_hatali
    durumlar = json.loads((cikti / "sonuc.json").read_text(encoding="utf-8"))["formlar"]
    assert {d["dosya"] for d in durumlar if d["durum"] == SERVIS_HATASI} == servis_hatali

    # Tekrar: yalnızca servis hatası alan formlar okunur.
    okuyucu = SahteOkuyucu(lambda belge, tanim: beklenenden_cevap(icerikler[belge.icerik], tanim))
    dosyalar = servis_hatali_formlar(cikti)
    sonuclar2, _ = denemeyi_calistir(okuyucu, klasor, tmp_path / "ikinci", 0, uyu=lambda _: None,
                                     yaz=lambda _: None, dosyalar=dosyalar)
    assert {s.dosya for s in sonuclar2} == servis_hatali
    assert len(okuyucu.okunanlar) == 2
    assert all(not s.hata for s in sonuclar2)
