"""LibreOffice'siz form PDF'i (app.formlar.bindirme; Vercel). Şablonun hazır PDF'i ve ölçüleri
bos_formlar/bindirme/ altındadır; bu testler LibreOffice gerektirmez. Bütün bilgiler uydurmadır.
"""

import io
import json

import pytest
from pypdf import PdfReader

from app.formlar import bindirme, sablon
from app.formlar.islemler import basilacak
from app.yapilandirma import yapilandirma
from tests.test_basvuru import _hazirlik  # noqa: F401
from tests.test_formlar import TC_01, _ham, basvuru_ac, doldur, indir  # noqa: F401

EK2 = {"ad_soyad": "Deniz Uydurma", "tc_kimlik_no": TC_01, "dogum_tarihi": "2005-03-14",
       "ogrenci_no": "202313709001", "bolum": "Bilgisayar", "telefon": "0555 000 00 01",
       "eposta": "ogrenci1@ornek.test", "vergi_no": "1234567890", "sgk_no": "", "vergi_dairesi": "Karesi",
       "firma_adi": "Çınaraltı Yazılım Ltd. Şti.", "calisan_sayisi": "14", "firma_telefon": "0266 000 00 10",
       "firma_faks": "", "firma_adresi": "Deneme Cad. No:12 Balıkesir", "banka_sube": "",
       "iban": "TR330006100519786457841326", "ucret": "17002.5", "staj_baslama": "2027-07-05",
       "staj_bitis": "2027-08-02", "gun_sayisi": "20"}


def _metin(pdf: bytes) -> str:
    okuyucu = PdfReader(io.BytesIO(pdf))
    assert len(okuyucu.pages) == 1
    return okuyucu.pages[0].extract_text()


@pytest.mark.parametrize("tur", bindirme.FORMLAR)
def test_hazir_sablon_guncel_docx_ile_ayni(tur):
    """Şablon (docx) değişince bindirme şablonu yeniden hazırlanmalı: python -m app.formlar.bindirme hazirla"""
    olculer = json.loads((bindirme.bindirme_klasoru() / f"{tur}.json").read_text(encoding="utf-8"))
    assert olculer["sablon_ozeti"] == bindirme.sablon_ozeti(tur)
    assert olculer["yuvalar"] and all(y["punto"] > 0 for y in olculer["yuvalar"].values())
    bos = _metin(bindirme.bos_pdf(tur))
    assert "KDYS.FR." in bos and "WZ" not in bos and "Bilgisayar" in bos


@pytest.mark.parametrize("tur", ["EK-1", "EK-1A", "EK-2"])
def test_bindirme_yazilari_yerinde_tek_sayfa(tur):
    ham = EK2 if tur == "EK-2" else _ham(ucret_aliyor_mu="E", staj_gunleri="Pazartesi, Çarşamba, Cuma")
    pdf = bindirme.pdf_uret(tur, basilacak(tur, ham))
    metin = _metin(pdf)
    assert "Deniz Uydurma" in metin and "Çınaraltı Yazılım Ltd. Şti." in metin and "WZ" not in metin
    if tur == "EK-2":
        assert "17.002,50 TL" in metin and "05.07.2027 - 02.08.2027" in metin and "TR33 0006" in metin
    else:
        assert "05.07.2027" in metin and "02.08.2027" in metin and "Evet" in metin


def test_bos_birakilan_alan_bos_kalir_kosullu_yer_tutucu_basilir():
    ham = dict(EK2, iban="", ucret="")
    metin = _metin(bindirme.pdf_uret("EK-2", basilacak("EK-2", ham)))
    assert "TR33" not in metin and "Deniz Uydurma" in metin


def test_uzun_yazi_kucultulur_ya_da_kaydirilir():
    uzun = "Çok Uzun Adlı Uydurma Yazılım Danışmanlık Bilişim Teknolojileri Sanayi ve Ticaret Anonim Şirketi"
    ham = _ham(isyeri_adi=uzun)
    pdf = bindirme.pdf_uret("EK-1", basilacak("EK-1", ham))
    assert "Anonim" in _metin(pdf)
    satirlar, punto = bindirme._satirlar(uzun, 8.5, 150)
    assert punto >= bindirme.EN_KUCUK_PUNTO and len(satirlar) >= 2
    assert bindirme._satirlar("Kısa", 9, 150) == (["Kısa"], 9)


def test_indirilen_form_bindirmeyle_kimlikli(monkeypatch):
    monkeypatch.setattr(yapilandirma(), "pdf_uretici", "bindirme")
    monkeypatch.setattr(sablon, "docx_pdf", lambda _: pytest.fail("LibreOffice çağrılmamalı"))
    c, bid = basvuru_ac()
    doldur(c, bid)
    cevap = indir(c, bid)
    assert cevap.status_code == 200 and cevap.headers["content-type"] == "application/pdf"
    metin = _metin(cevap.content)
    assert "KDYS.FR.0296" in metin and "Deniz Uydurma" in metin and "02.08.2027" in metin
    kimlik = sablon.kimlik_oku(cevap.content)
    assert (kimlik.basvuru_id, kimlik.tur, kimlik.surum) == (bid, "EK-1", 1)


def test_sablon_degisirse_anlasilir_hata(monkeypatch):
    bindirme._olculer.cache_clear()
    monkeypatch.setattr(bindirme, "sablon_ozeti", lambda tur: "baska")
    try:
        with pytest.raises(sablon.SablonHatasi, match="yeniden hazırlanmalı"):
            bindirme.pdf_uret("EK-1", {})
    finally:
        bindirme._olculer.cache_clear()


def test_bindirmede_logo_bos_sablondan(monkeypatch):
    monkeypatch.setattr(yapilandirma(), "pdf_uretici", "bindirme")
    monkeypatch.setattr(sablon, "_SABLON_RESIMLERI", {})
    assert sablon.sablon_resimleri("EK-1")              # üniversite logosu boş şablon PDF'inden bulunur
