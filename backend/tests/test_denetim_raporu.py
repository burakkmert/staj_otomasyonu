"""Denetim raporu (app.denetim_raporu): hocanın EK-1 maddelerine göre sistemin kararları."""

import io

from openpyxl import load_workbook

from app.denetim_raporu import DEGERLENDIRILEMEDI, DOGRU, ESLEME, HOCAYA, YANLIS, esleme
from app.kontrol_listesi import KONTROL_LISTESI
from tests.test_basvuru import _hazirlik, istemci_ac, okuyucu, ornek_basvuru  # noqa: F401
from tests.test_hoca import baskan, danisman, gonderilmis

HOCA_MADDELERI = [*range(0, 23), 25, 26]


def test_esleme_hocanin_butun_maddelerini_kapsar():
    assert [m.no for m in ESLEME] == HOCA_MADDELERI
    var_olan = {k[0] for k in KONTROL_LISTESI}
    for m in ESLEME:
        assert m.kontroller, m.no
        assert all(no in var_olan for no, _ in m.kontroller), m.no


def test_ek1a_uyarlamasi_haftalik_gunlere_bakar():
    # 23 Aralık 2026: dönem içi stajında (EK-1A) maddeler EK-1A'nın alanlarına uyarlanır
    ek1a = {m.no: m for m in esleme("donem_ici")}
    assert list(ek1a) == HOCA_MADDELERI
    tarih = {no for no, _ in ek1a[26].kontroller}
    assert {21, 22} <= tarih and not {19, 20} & tarih            # yaza özgü kontroller yerine haftalık günler
    assert "staj_gunleri" in ek1a[26].alanlar and "staj_gunleri" in ek1a[13].alanlar
    yaz = {m.no: m for m in esleme("yaz")}
    assert {no for no, _ in yaz[26].kontroller} == {55, 16, 17, 19, 20, 56, 57}   # 56, 57: belgeyle doğrulama
    belgeler = {k[0]: k[1] for k in KONTROL_LISTESI}
    assert all(belgeler[no] == "EK-1, EK-1A" for no in range(44, 56))


def _rapor(c, bid):
    return {r["no"]: r for r in c.get(f"/api/hoca/basvurular/{bid}").json()["denetim_raporu"]}


def test_hatasiz_formda_maddeler_dogru(okuyucu):
    _, bid = gonderilmis("01", okuyucu)
    rapor = _rapor(baskan(), bid)
    assert list(rapor) == HOCA_MADDELERI
    for no in (1, 2, 3, 5, 12, 21, 25):
        assert rapor[no]["karar"] == DOGRU, (no, rapor[no])
    assert "Öğrenci numarası" in rapor[1]["gerekce"]
    # TC gerekçede gizli
    assert "10000071368" not in rapor[3]["gerekce"] and "•" in rapor[3]["gerekce"]
    assert all(r["karar"] in (DOGRU, YANLIS, HOCAYA, DEGERLENDIRILEMEDI) for r in rapor.values())


def test_kase_yoksa_19_yanlis(okuyucu):
    _, bid = ornek_basvuru("06", okuyucu)
    rapor = _rapor(baskan(), bid)
    assert rapor[19]["karar"] == YANLIS and "kaşe" in rapor[19]["gerekce"].lower()
    assert rapor[20]["karar"] != YANLIS


def test_belge_yoksa_degerlendirilemedi():
    c = istemci_ac(1)
    from tests.test_basvuru import basvur
    from datetime import date

    bid = basvur(c, date(2027, 7, 5)).json()["id"]
    rapor = _rapor(baskan(), bid)
    assert {r["karar"] for r in rapor.values()} == {DEGERLENDIRILEMEDI}


def test_donem_excel_yalnizca_baskan(okuyucu):
    _, bid = gonderilmis("01", okuyucu)
    assert danisman().get("/api/hoca/denetim-raporu.xlsx").status_code == 403
    cevap = baskan().get("/api/hoca/denetim-raporu.xlsx")
    assert cevap.status_code == 200
    kitap = load_workbook(io.BytesIO(cevap.content))
    assert kitap.sheetnames == ["Kararlar", "Gerekçeler", "Eşleme"]
    kararlar = kitap["Kararlar"]
    assert kararlar["A2"].value == bid and kararlar["E1"].value == "0. Belge türü"
    assert kitap["Gerekçeler"].max_row == 1 + len(HOCA_MADDELERI)


def test_sistemde_doldurulan_formda_tutmayan_alan_maddesine_yazilir():
    """Formu sistemde dolduran öğrencinin belgesinde faaliyet alanı başka yazıyor: 6. madde yanlış,
    gerekçede girilen ve belgedeki değer; imza ve kaşe maddeleri belgeden doğru."""
    from tests.test_formlar import hazir

    c, bid = hazir(faaliyet_alani="Mobil oyun")
    rapor = _rapor(baskan(), bid)
    assert rapor[6]["karar"] == YANLIS and "Girilen: Faaliyet alanı: Web yazılımı (belgede: Mobil oyun)" \
        in rapor[6]["gerekce"]
    assert rapor[19]["karar"] == rapor[20]["karar"] == rapor[22]["karar"] == DOGRU
    assert rapor[5]["karar"] == DOGRU and rapor[0]["karar"] == DOGRU
