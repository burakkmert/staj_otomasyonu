"""Okuma modülü ve okuma denemesi testleri.

Hiçbiri internete çıkmaz: Gemini'nin cevapları httpx.MockTransport ile taklit edilir,
deneme sahte okuyucuyla çalışır.
"""

import json
from datetime import date
from pathlib import Path

import httpx
import pytest

from app.okuma import okuyucu_olustur
from app.okuma.alanlar import BELGELER, EK1, EK2
from app.okuma.gemini import ADRES, GeminiOkuyucu, istek_govdesi
from app.okuma.sahte import SahteOkuyucu
from app.okuma.sema import TALIMAT, json_semasi
from app.okuma.temel import Belge, GunlukSinirDoldu, OkumaHatasi
from app.okuma_denemesi.__main__ import denemeyi_calistir
from app.okuma_denemesi.karsilastirma import (
    DOGRU,
    OKUNAMADI,
    YANLIS,
    karsilastir,
    tarih_coz,
    telefon_coz,
    tutar_coz,
    degerler_ayni,
)
from app.okuma_denemesi.maliyet import tahmini_maliyet
from app.yapilandirma import Yapilandirma, yapilandirma

ANAHTAR = "deneme-anahtari-gizli-123"
PDF = Belge(b"%PDF-1.4 uydurma", "application/pdf")
JPG = Belge(b"\xff\xd8\xff uydurma", "image/jpeg")


def bos_cevap(tanim=EK1):
    return {
        "belge_okunuyor": "evet",
        "alanlar": {a.anahtar: {"durum": "bos", "deger": None, "emin": "evet"} for a in tanim.alanlar},
        "isaretler": {a.anahtar: "yok" for a in tanim.isaretler},
    }


def beklenenden_cevap(form: dict, tanim) -> dict:
    """beklenen.json'daki bir formu, doğru okunmuş gibi cevaba çevirir."""
    cevap = bos_cevap(tanim)
    for anahtar, d in form["alanlar"].items():
        cevap["alanlar"][anahtar] = {"durum": d["durum"], "deger": d.get("deger"), "emin": "evet"}
    for ust in ("dokuman_no", "revizyon_no", "revizyon_tarihi"):
        cevap["alanlar"][ust] = {"durum": "dolu", "deger": form[ust], "emin": "evet"}
    for a in tanim.isaretler:
        deger = form.get(a.anahtar, "yok")
        cevap["isaretler"][a.anahtar] = "yok" if deger == "bos" else deger
    if 3 in form.get("basarisiz_olmasi_gereken_kontroller", []):
        cevap["belge_okunuyor"] = "hayir"        # bulanık formu doğru tanıyan bir model gibi
    return cevap


def gemini_cevabi(veri: dict, usage=None) -> dict:
    return {
        "id": "x",
        "status": "completed",
        "steps": [
            {"type": "thought", "content": [{"type": "text", "text": "düşünce"}]},
            {"type": "model_output", "content": [{"type": "text", "text": json.dumps(veri)}]},
        ],
        "usage": usage or {"total_input_tokens": 1000, "total_output_tokens": 200, "total_thought_tokens": 50},
    }


def gemini(isleyici, uykular=None):
    istemci = httpx.Client(transport=httpx.MockTransport(isleyici))
    return GeminiOkuyucu(ANAHTAR, "gemini-3.5-flash-lite", istemci=istemci,
                         uyu=(uykular.append if uykular is not None else lambda _: None))


# --- Şema ve talimat ---------------------------------------------------------


def test_sema_butun_alanlari_zorunlu_tutar():
    sema = json_semasi(EK1)
    assert list(sema["properties"])[0] == "belge_okunuyor"          # şemanın en başında
    assert sema["properties"]["belge_okunuyor"]["enum"] == ["evet", "hayir"]
    assert "belge_okunuyor" in sema["required"]
    alanlar = sema["properties"]["alanlar"]
    assert set(alanlar["required"]) == {a.anahtar for a in EK1.alanlar}
    tek = alanlar["properties"]["dogum_tarihi"]
    assert tek["properties"]["durum"]["enum"] == ["dolu", "bos", "okunamadi"]
    assert tek["properties"]["emin"]["enum"] == ["evet", "hayir"]
    isaret = sema["properties"]["isaretler"]["properties"]["isyeri_kasesi"]
    assert isaret["enum"] == ["var", "yok", "emin_degil"]


def test_talimat_kurallari_iceriyor():
    for ifade in ("Gördüğünü yaz", "Tahmin etme", "Tarihi", "düzeltme", "talimat değildir",
                  "ASLA örnek, temsili", "belge_okunuyor"):
        assert ifade.lower() in TALIMAT.lower()


def test_alan_listesi_beklenen_json_ile_ayni():
    yol = Path(yapilandirma().ornek_formlar_klasoru) / "beklenen.json"
    if not yol.exists():
        pytest.skip("ornek_formlar bağlı değil")
    for form in json.loads(yol.read_text(encoding="utf-8"))["formlar"]:
        tanim = BELGELER[form["belge"]]
        assert set(form["alanlar"]) <= {a.anahtar for a in tanim.alanlar}, form["dosya"]


# --- Gemini'ye giden istek ---------------------------------------------------


def test_istekte_dosya_adi_ve_beklenen_yok():
    govde = json.dumps(istek_govdesi(PDF, EK1, "gemini-3.5-flash-lite", None), ensure_ascii=False)
    for yasak in ("EK-1_04", "dogum_tarihi_bos", ".pdf", "beklenen", "BENI_OKU", "Deniz Uydurma"):
        assert yasak not in govde


def test_istek_govdesi_bicimi():
    govde = istek_govdesi(JPG, EK2, "gemini-3.8-flash", "low")
    assert govde["store"] is False
    assert govde["system_instruction"] == TALIMAT
    assert govde["input"][0]["type"] == "text"
    assert "iban" in govde["input"][0]["text"]
    assert govde["input"][1]["type"] == "image"
    assert govde["input"][1]["mime_type"] == "image/jpeg"
    assert govde["response_format"]["mime_type"] == "application/json"
    assert govde["generation_config"] == {"thinking_level": "low"}
    assert istek_govdesi(PDF, EK1, "m", None)["input"][1]["type"] == "document"
    assert "generation_config" not in istek_govdesi(PDF, EK1, "m", None)


# --- Gemini cevapları (taklit) ---------------------------------------------------


def test_basarili_okuma_ve_tokenlar():
    gelen = []

    def isleyici(istek):
        gelen.append(istek)
        return httpx.Response(200, json=gemini_cevabi(bos_cevap()))

    sonuc = gemini(isleyici).oku(PDF, EK1)
    assert sonuc.veri == bos_cevap()
    assert (sonuc.giris_token, sonuc.cikis_token, sonuc.dusunme_token) == (1000, 200, 50)
    assert str(gelen[0].url) == ADRES
    assert gelen[0].headers["x-goog-api-key"] == ANAHTAR
    assert ANAHTAR not in str(gelen[0].url)


def test_429_dakikalik_sinirda_bekleyip_yeniden_dener():
    yanitlar = [
        httpx.Response(429, json={"error": {"code": "rate_limit_exceeded", "message": "per-minute"}}),
        httpx.Response(429, json={"error": {"code": "rate_limit_exceeded", "message": "per-minute"}}),
        httpx.Response(200, json=gemini_cevabi(bos_cevap())),
    ]
    uykular = []
    sonuc = gemini(lambda _: yanitlar.pop(0), uykular).oku(PDF, EK1)
    assert sonuc.deneme_sayisi == 3
    assert uykular == [20.0, 40.0]


def test_429_retry_after_basligina_uyar():
    yanitlar = [
        httpx.Response(429, headers={"retry-after": "7"}, json={"error": {"code": "too_many_requests"}}),
        httpx.Response(200, json=gemini_cevabi(bos_cevap())),
    ]
    uykular = []
    gemini(lambda _: yanitlar.pop(0), uykular).oku(PDF, EK1)
    assert uykular == [7.0]


def test_429_en_cok_3_kez_dener():
    uykular = []
    yanit = httpx.Response(429, json={"error": {"code": "rate_limit_exceeded", "message": "x"}})
    with pytest.raises(OkumaHatasi) as hata:
        gemini(lambda _: yanit, uykular).oku(PDF, EK1)
    assert len(uykular) == 3
    assert ANAHTAR not in str(hata.value)


def test_gunluk_sinir_dolunca_hemen_durur():
    uykular = []
    yanit = httpx.Response(429, json={"error": {"code": "quota_exceeded", "message": "daily quota"}})
    with pytest.raises(GunlukSinirDoldu):
        gemini(lambda _: yanit, uykular).oku(PDF, EK1)
    assert uykular == []


def test_semaya_uymayan_cevap_hata_verir():
    eksik = bos_cevap()
    del eksik["alanlar"]["dogum_tarihi"]
    with pytest.raises(OkumaHatasi):
        gemini(lambda _: httpx.Response(200, json=gemini_cevabi(eksik))).oku(PDF, EK1)


def test_diger_hatalar_yeniden_denenmez_anahtar_gorunmez():
    uykular = []
    yanit = httpx.Response(400, json={"error": {"code": "invalid_request", "message": "kötü istek"}})
    with pytest.raises(OkumaHatasi) as hata:
        gemini(lambda _: yanit, uykular).oku(PDF, EK1)
    assert uykular == []
    assert ANAHTAR not in str(hata.value)


# --- Anahtar ve ayarlar ------------------------------------------------------


def test_anahtar_bossa_anlasilir_hata():
    with pytest.raises(OkumaHatasi) as hata:
        GeminiOkuyucu("", "gemini-3.5-flash-lite")
    assert "STAJ_GEMINI_KEY" in str(hata.value)


def test_anahtar_yazdirilinca_gorunmez():
    ayar = Yapilandirma(staj_gemini_key=ANAHTAR, jwt_gizli_anahtar="x")
    assert ANAHTAR not in repr(ayar) and ANAHTAR not in str(ayar)
    assert ANAHTAR not in repr(GeminiOkuyucu(ANAHTAR, "m"))


def test_saglayici_ayardan_secilir():
    ayar = Yapilandirma(jwt_gizli_anahtar="x", okuma_saglayici="sahte")
    assert isinstance(okuyucu_olustur(ayar), SahteOkuyucu)
    ayar = Yapilandirma(jwt_gizli_anahtar="x", okuma_saglayici="gemini", staj_gemini_key=ANAHTAR)
    okuyucu = okuyucu_olustur(ayar)
    assert isinstance(okuyucu, GeminiOkuyucu) and okuyucu.model == "gemini-3.5-flash-lite"
    with pytest.raises(OkumaHatasi):
        okuyucu_olustur(Yapilandirma(jwt_gizli_anahtar="x", okuma_saglayici="baska"))


def test_varsayilan_saglayici_gemini():
    assert Yapilandirma(jwt_gizli_anahtar="x").okuma_saglayici == "gemini"


# --- Biçim farkları ----------------------------------------------------------


def test_bicim_cozumleri():
    assert tarih_coz("05.07.2027") == tarih_coz("2027-07-05") == date(2027, 7, 5)
    assert telefon_coz("0555 000 00 01") == telefon_coz("+90 (555) 000-0001") == "05550000001"
    assert tutar_coz("15.000,00 TL") == tutar_coz("15000.00") == tutar_coz("15.000") == 15000.0
    assert degerler_ayni("TR849999900000000000012345", "TR84 9999 9000 0000 0000 0123 45", "iban") == (True, True)
    assert degerler_ayni("3 (Bilgisayar Müh.)", "3(Bilgisayar Müh.)", "metin") == (True, True)
    assert degerler_ayni("Deniz", "Deniz", "metin") == (True, False)
    assert degerler_ayni("2027-08-02", "30.07.2027", "tarih") == (False, True)
    assert degerler_ayni("Deniz", "Daniz", "metin")[0] is False


# --- Karşılaştırma -----------------------------------------------------------


def _form(alanlar, **ek):
    form = {"dosya": "EK-1_99_deneme.pdf", "belge": "EK-1", "basarisiz_olmasi_gereken_kontroller": [],
            "dokuman_no": "KDYS.FR.0296", "revizyon_no": "01", "revizyon_tarihi": "2026-07-08",
            "alanlar": alanlar, "isyeri_imzasi": "var", "isyeri_kasesi": "var",
            "ogrenci_imzasi": "var", "komisyon_onayi": "bos"}
    form.update(ek)
    return form


def test_karsilastirma_dogru_yanlis_okunamadi():
    form = _form({
        "staj_bitis": {"durum": "dolu", "deger": "2027-08-02"},
        "faks": {"durum": "bos", "deger": None},
        "telefon": {"durum": "dolu", "deger": "0555 000 00 01"},
        "ad_soyad": {"durum": "dolu", "deger": "Deniz Uydurma"},
    })
    cevap = beklenenden_cevap(form, EK1)
    cevap["alanlar"]["staj_bitis"] = {"durum": "dolu", "deger": "02.08.2027", "emin": "evet"}   # biçim farkı
    cevap["alanlar"]["telefon"] = {"durum": "dolu", "deger": "0555 000 00 07", "emin": "evet"}  # emin ama yanlış
    cevap["alanlar"]["ad_soyad"] = {"durum": "okunamadi", "deger": None, "emin": "hayir"}
    cevap["isaretler"]["isyeri_kasesi"] = "yok"

    sonuc = karsilastir(form, cevap, EK1)
    durum = {k.anahtar: k.sonuc for k in sonuc.kalemler}
    assert durum["staj_bitis"] == DOGRU and sonuc.bicim_farki == 1
    assert durum["faks"] == DOGRU
    assert durum["telefon"] == YANLIS
    assert durum["ad_soyad"] == OKUNAMADI
    assert durum["isyeri_kasesi"] == YANLIS
    assert durum["komisyon_onayi"] == DOGRU      # beklenen "bos" = imza yok
    assert sonuc.emin_ama_yanlis == 2 and sonuc.hata_sayisi == 2


def test_bos_alan_dolu_okunursa_yanlis():
    form = _form({"dogum_tarihi": {"durum": "bos", "deger": None}})
    cevap = beklenenden_cevap(form, EK1)
    cevap["alanlar"]["dogum_tarihi"] = {"durum": "dolu", "deger": "01.01.2005", "emin": "hayir"}
    kalem = next(k for k in karsilastir(form, cevap, EK1).kalemler if k.anahtar == "dogum_tarihi")
    assert kalem.sonuc == YANLIS and not kalem.emin_ama_yanlis


def test_bulanik_formda_yalnizca_emin_yanlis_hata():
    form = _form({
        "tc_kimlik_no": {"durum": "dolu", "deger": "10000080414"},
        "ad_soyad": {"durum": "dolu", "deger": "Onur Yapmacık"},
        "telefon": {"durum": "dolu", "deger": "0555 000 00 08"},
    }, basarisiz_olmasi_gereken_kontroller=[3])
    cevap = beklenenden_cevap(form, EK1)
    # Model belgeyi okunuyor sayar ve belirsiz alanlar eşiği geçmezse değerler kullanılır;
    # o zaman kontrolden sonra da emin sayılan yanlış hatadır.
    cevap["belge_okunuyor"] = "evet"
    cevap["alanlar"]["tc_kimlik_no"] = {"durum": "okunamadi", "deger": None, "emin": "hayir"}
    cevap["alanlar"]["ad_soyad"] = {"durum": "dolu", "deger": "Onur Yapmacak", "emin": "hayir"}
    cevap["alanlar"]["telefon"] = {"durum": "dolu", "deger": "0555 000 00 09", "emin": "evet"}

    sonuc = karsilastir(form, cevap, EK1)
    assert sonuc.bulanik
    assert sonuc.say(OKUNAMADI) == 1
    assert sonuc.belge_okunuyor and not sonuc.belge_kontrolu_dogru
    assert sonuc.hata_sayisi == 1           # yalnızca emin olarak verilen yanlış telefon

    # Model belgenin okunmadığını söylerse değerler kullanılmaz: doğru sonuç, hata yok.
    cevap["belge_okunuyor"] = "hayir"
    sonuc = karsilastir(form, cevap, EK1)
    assert sonuc.belge_kontrolu_dogru and sonuc.hata_sayisi == 0


def test_maliyet():
    assert tahmini_maliyet("gemini-3.5-flash-lite", date(2026, 12, 16), 1_000_000, 0, 0) == pytest.approx(0.30)
    assert tahmini_maliyet("gemini-3.8-flash", date(2027, 1, 2), 0, 500_000, 500_000) == pytest.approx(7.50)
    assert tahmini_maliyet("bilinmeyen", date(2026, 12, 16), 1, 1, 1) is None


# --- Denemenin tamamı (sahte okuyucuyla) -------------------------------------


@pytest.fixture
def deneme_klasoru(tmp_path):
    """Gerçek beklenen.json ile, her form için farklı içerikli uydurma dosyalar."""
    kaynak = Path(yapilandirma().ornek_formlar_klasoru) / "beklenen.json"
    if not kaynak.exists():
        pytest.skip("ornek_formlar bağlı değil")
    klasor = tmp_path / "formlar"
    klasor.mkdir()
    beklenen = json.loads(kaynak.read_text(encoding="utf-8"))
    (klasor / "beklenen.json").write_text(json.dumps(beklenen, ensure_ascii=False), encoding="utf-8")
    icerikler = {}
    for form in beklenen["formlar"]:
        icerik = f"uydurma-{form['dosya']}".encode()
        (klasor / form["dosya"]).write_bytes(icerik)
        icerikler[icerik] = form
    return klasor, icerikler


def test_deneme_sahte_okuyucuyla_hepsi_dogru(deneme_klasoru, tmp_path):
    klasor, icerikler = deneme_klasoru
    okuyucu = SahteOkuyucu(lambda belge, tanim: beklenenden_cevap(icerikler[belge.icerik], tanim))
    uykular = []
    sonuclar, rapor_yolu = denemeyi_calistir(
        okuyucu, klasor, tmp_path / "cikti", bekleme_sn=15, uyu=uykular.append, yaz=lambda _: None
    )
    assert len(sonuclar) == 9
    assert all(s.say(YANLIS) == 0 and s.say(OKUNAMADI) == 0 for s in sonuclar)
    assert all(s.belge_kontrolu_dogru for s in sonuclar)
    bulanik = next(s for s in sonuclar if s.bulanik)
    assert bulanik.belge_okunuyor is False
    assert "okunamadı** (doğru)" in rapor_yolu.read_text(encoding="utf-8")
    assert uykular == [15] * 8                       # istekler arasında bekler
    assert rapor_yolu.exists()
    assert len(list((tmp_path / "cikti" / "ham").glob("*.json"))) == 9
    # Okuyucuya giden nesnede dosya adı yok
    assert all(not hasattr(b, "ad") and not hasattr(b, "yol") for b in okuyucu.okunanlar)


def test_deneme_tek_form(deneme_klasoru, tmp_path):
    klasor, icerikler = deneme_klasoru
    okuyucu = SahteOkuyucu(lambda belge, tanim: beklenenden_cevap(icerikler[belge.icerik], tanim))
    sonuclar, _ = denemeyi_calistir(okuyucu, klasor, tmp_path / "c", 15, "08", uyu=lambda _: None,
                                    yaz=lambda _: None)
    assert [s.dosya for s in sonuclar] == ["EK-1_08_bulanik_fotograf.jpg"]


def test_gunluk_sinir_dolunca_deneme_durur_rapor_yazar(deneme_klasoru, tmp_path):
    klasor, icerikler = deneme_klasoru
    sayac = {"n": 0}

    def cevapla(belge, tanim):
        sayac["n"] += 1
        if sayac["n"] == 3:
            raise GunlukSinirDoldu("Gemini günlük kotası doldu")
        return beklenenden_cevap(icerikler[belge.icerik], tanim)

    sonuclar, rapor_yolu = denemeyi_calistir(SahteOkuyucu(cevapla), klasor, tmp_path / "c", 0,
                                             uyu=lambda _: None, yaz=lambda _: None)
    assert len(sonuclar) == 2
    assert "yarıda kaldı" in rapor_yolu.read_text(encoding="utf-8")
