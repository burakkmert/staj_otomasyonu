"""Toplu işlem (taslak 7) ve staj bürosunun SGK işareti (app.toplu_islem, app.toplu_api).

Kararlar (18 Aralık 2026): başkan EK-3 Excel'ini indirince "Onaylandı" -> "Büroda"; büro yalnızca
onaylanmış başvuruları görür, Excel indirir (durum değişmez), SGK işaretler ("Büroda" -> "Stajda").
"""

import io

import pytest
from openpyxl import load_workbook
from pypdf import PdfReader, PdfWriter
from sqlalchemy import select

from app.modeller import Basvuru, Belge, IslemKaydi
from tests.test_basvuru import _hazirlik, okuyucu  # noqa: F401
from tests.test_hoca import TC_01, baskan, buro, danisman, gonderilmis

TOPLU = "/api/hoca/toplu"


@pytest.fixture
def h():
    """Komisyon başkanı (bir kez girer; giriş kodu isteği sınırlıdır)."""
    return baskan()


def onaylanmis(no, okuyucu, h):
    c, bid = gonderilmis(no, okuyucu, ek2=no == "02")
    cevap = h.post(f"/api/hoca/basvurular/{bid}/karar", json={"karar": "onayla"})
    assert cevap.status_code == 200, cevap.text
    return c, bid


def durum(db, bid):
    db.expire_all()
    return db.get(Basvuru, bid).durum


def _pdf(sayfa: int) -> bytes:
    yazici = PdfWriter()
    for _ in range(sayfa):
        yazici.add_blank_page(width=595, height=842)
    tampon = io.BytesIO()
    yazici.write(tampon)
    return tampon.getvalue()


# --- yetki ----------------------------------------------------------------------------


@pytest.mark.parametrize("istemci", [danisman, lambda: __import__("tests.test_basvuru").test_basvuru.istemci_ac(1)])
def test_danisman_ve_ogrenci_toplu_isleme_giremez(istemci):
    c = istemci()
    assert c.get(TOPLU).status_code == 403
    assert c.get(f"{TOPLU}/ek3.xlsx").status_code == 403
    assert c.get(f"{TOPLU}/ek1.pdf").status_code == 403


def test_buro_yalnizca_onaylananlari_gorur(h, okuyucu):
    _, onayli = onaylanmis("01", okuyucu, h)
    _, bekleyen = gonderilmis("02", okuyucu, ek2=True)
    d = buro().get(TOPLU).json()
    idler = [s["id"] for s in d["basvurular"]]
    assert onayli in idler and bekleyen not in idler


def test_buro_karar_veremez_belge_acamaz_yazdiramaz(h, okuyucu):
    c, bid = onaylanmis("01", okuyucu, h)
    b = buro()
    assert b.post(f"/api/hoca/basvurular/{bid}/karar", json={"karar": "reddet", "gerekce": "x"}).status_code == 403
    belge_id = c.get(f"/api/basvurular/{bid}").json()["belgeler"]["EK-1"]["id"]
    assert b.get(f"/api/belgeler/{belge_id}/dosya").status_code == 403
    assert b.get(f"{TOPLU}/ek1.pdf").status_code == 403
    assert b.post(f"{TOPLU}/tarama", files={"dosya": ("t.pdf", _pdf(1))}).status_code == 403


# --- EK-3 Excel ---------------------------------------------------------------------------


def test_baskan_excel_indirince_buroya_gecer(h, okuyucu, db):
    _, bid = onaylanmis("01", okuyucu, h)
    cevap = h.get(f"{TOPLU}/ek3.xlsx")
    assert cevap.status_code == 200
    assert cevap.headers["content-type"].startswith("application/vnd.openxmlformats")
    sayfa = load_workbook(io.BytesIO(cevap.content)).worksheets[0]
    assert sayfa["A3"].value == 1
    assert sayfa["C3"].value == TC_01                       # büroya tam TC gider
    assert sayfa["I3"].value == "05.07.2027"
    assert sayfa["A4"].value is None
    assert durum(db, bid) == "buroda"
    kayit = db.scalars(select(IslemKaydi).where(IslemKaydi.basvuru_id == bid, IslemKaydi.islem == "durum")
                       .order_by(IslemKaydi.id.desc())).first()
    assert kayit.eski == "onaylandi" and kayit.yeni == "buroda" and kayit.kullanici_id is not None


def test_buro_excel_indirince_durum_degismez(h, okuyucu, db):
    _, bid = onaylanmis("01", okuyucu, h)
    assert buro().get(f"{TOPLU}/ek3.xlsx").status_code == 200
    assert durum(db, bid) == "onaylandi"


def test_onayli_yoksa_excel_inmez(h):
    cevap = h.get(f"{TOPLU}/ek3.xlsx")
    assert cevap.status_code == 409


# --- SGK -----------------------------------------------------------------------------


def test_sgk_isareti_stajda_ve_kaydedilir(h, okuyucu, db):
    _, bid = onaylanmis("01", okuyucu, h)
    h.get(f"{TOPLU}/ek3.xlsx")
    b = buro()
    satir = next(s for s in b.get(TOPLU).json()["basvurular"] if s["id"] == bid)
    assert satir["sgk_isaretlenebilir"] is True and satir["sgk"] is None
    cevap = b.post(f"{TOPLU}/basvurular/{bid}/sgk")
    assert cevap.status_code == 200, cevap.text
    d = cevap.json()
    assert d["durum"] == "stajda"
    assert d["sgk"]["kim"] == "Staj Bürosu (deneme)" and d["sgk"]["rol"] == "Staj bürosu" and d["sgk"]["zaman"]
    satir = next(s for s in b.get(TOPLU).json()["basvurular"] if s["id"] == bid)
    assert satir["sgk"] is not None and satir["sgk_isaretlenebilir"] is False
    # ikinci kez işaretlenemez
    assert b.post(f"{TOPLU}/basvurular/{bid}/sgk").status_code == 409


def test_sgk_buroya_iletilmeden_isaretlenmez(h, okuyucu, db):
    _, bid = onaylanmis("01", okuyucu, h)
    cevap = buro().post(f"{TOPLU}/basvurular/{bid}/sgk")
    assert cevap.status_code == 409
    assert "büroya iletilmedi" in cevap.json()["detail"]["mesaj"]
    assert durum(db, bid) == "onaylandi"


def test_sgk_yalnizca_buro_isaretler(h, okuyucu):
    _, bid = onaylanmis("01", okuyucu, h)
    h.get(f"{TOPLU}/ek3.xlsx")
    assert h.post(f"{TOPLU}/basvurular/{bid}/sgk").status_code == 403
    assert danisman().post(f"{TOPLU}/basvurular/{bid}/sgk").status_code == 403


# --- EK-1 yazdırma, tarama, dağıtım ---------------------------------------------------------


def test_yazdirma_ve_dagitim(h, okuyucu, db):
    c1, b1 = onaylanmis("01", okuyucu, h)
    c2, b2 = onaylanmis("02", okuyucu, h)
    assert h.get(TOPLU).json()["imzalanacak_sayisi"] == 2
    pdf = h.get(f"{TOPLU}/ek1.pdf")
    assert pdf.status_code == 200 and pdf.headers["content-type"] == "application/pdf"
    sayfa = len(PdfReader(io.BytesIO(pdf.content)).pages)
    assert h.get(TOPLU).json()["son_yazdirma"]["sayfa"] == sayfa

    # Sayfa sayısı tutmazsa hiçbiri dağıtılmaz
    yanlis = h.post(f"{TOPLU}/tarama", files={"dosya": ("t.pdf", _pdf(sayfa + 1), "application/pdf")})
    assert yanlis.status_code == 422
    assert "Hiçbir form dağıtılmadı" in yanlis.json()["detail"]["mesaj"]
    assert db.scalars(select(Belge).where(Belge.tur == "EK-1-imza")).all() == []

    dogru = h.post(f"{TOPLU}/tarama", files={"dosya": ("t.pdf", _pdf(sayfa), "application/pdf")})
    assert dogru.status_code == 200, dogru.text
    d = dogru.json()
    assert [s["basvuru_id"] for s in d["dagilim"]] == [b1, b2]
    assert d["dagilim"][0]["ilk_sayfa"] == 1 and d["dagilim"][-1]["son_sayfa"] == sayfa
    # Göstermeden dağıtılmaz: yükleme tek başına belge eklemez
    assert db.scalars(select(Belge).where(Belge.tur == "EK-1-imza")).all() == []

    assert h.post(f"{TOPLU}/tarama/{d['tarama_id']}/dagit").json() == {"dagitilan": 2}
    assert h.post(f"{TOPLU}/tarama/{d['tarama_id']}/dagit").status_code == 409
    # Öğrenci kendi imzalı formunu açabilir
    imzali = c1.get(f"/api/basvurular/{b1}").json()["imzali_ek1"]
    assert imzali is not None
    assert c1.get(f"/api/belgeler/{imzali['id']}/dosya").status_code == 200
    assert h.get(TOPLU).json()["imzalanacak_sayisi"] == 0
    assert h.get(f"{TOPLU}/ek1.pdf").status_code == 409


def test_tarama_yazdirmadan_once_yuklenmez(h, okuyucu):
    onaylanmis("01", okuyucu, h)
    cevap = h.post(f"{TOPLU}/tarama", files={"dosya": ("t.pdf", _pdf(1), "application/pdf")})
    assert cevap.status_code == 409
