"""LibreOffice olmadan form PDF'i: şablonun hazır PDF'inin üzerine yazı bindirilir (Vercel; docs/vercel.md).

Vercel'in ücretsiz planında LibreOffice çalıştırılamadığı için iki adım vardır:

1. Hazırlık (bir kez, LibreOffice'li Docker'da; şablon değişince yeniden):
       python -m app.formlar.bindirme hazirla <çıktı klasörü>
   Her form için (EK-1, EK-1A, EK-2) LibreOffice'le iki PDF üretilir:
   - ölçüm PDF'i: her doldurulacak hücreye ayrı bir işaret (ör. WZ07ZW) yazılır; işaretlerin sayfadaki yeri,
     puntosu ve hücrenin genişliği <form>.json'a yazılır,
   - boş PDF: aynı doldurma yapılır ama hücrelere hiçbir şey yazılmaz (yer tutucular yine silinir). Bölüm adı
     sabit olduğu için bu PDF'te yazılıdır. Bu, <form>.pdf olur.
   Çıktı bos_formlar/bindirme/ klasörüne konur ve depoya girer.
2. Form indirilirken: aynı doldurma kodu (app.formlar.sablon) docx'e dokunmadan izlenir; her hücrenin yazısı
   reportlab ile ölçülen yere, aynı yazı tipiyle (Liberation Sans, formdaki Arial'ın ölçüleri) ve puntoyla
   yazılır, boş PDF'in üzerine bindirilir.

Fark: Word'deki gibi uzun yazı hücreyi büyütmez. Hücreye sığmayan yazı önce küçültülür (en çok 5,5 punto),
yine sığmazsa alt satıra kaydırılır. Kısa yazılarda görünüm LibreOffice çıktısıyla aynıdır.
"""

from __future__ import annotations

import hashlib
import io
import json
import sys
from functools import lru_cache
from pathlib import Path

import docx

from app.formlar import sablon
from app.formlar.tanim import GUNLER

FORMLAR = ("EK-1", "EK-1A", "EK-2")
YAZI_TIPI_DOSYASI = Path(__file__).parent / "yazi_tipi" / "LiberationSans-Regular.ttf"
YAZI_TIPI_ADI = "LiberationSans"
EN_KUCUK_PUNTO = 5.5
SATIR_ARALIGI = 1.15
# LibreOffice'in hücre iç boşluğu (iki yan) ve küçük bir güvenlik payı, punto cinsinden
HUCRE_PAYI = 2 * 5.4 + 1.0
EMU_PUNTO = 12700
# Paragraftaki staj tarihleri (EK-2): ölçümde bu rakamlar, boş PDF'te aynı genişlikte boşluklar
OLCUM_TARIHLERI = ("11.11.1111", "22.22.2222")
RAKAM_BOSLUGU, NOKTA_BOSLUGU = "\u2007", "\u2008"     # rakam ve nokta genişliğinde boşluk


def bindirme_klasoru() -> Path:
    from app.yapilandirma import yapilandirma

    return Path(yapilandirma().bos_formlar_klasoru) / "bindirme"


def sablon_ozeti(tur: str) -> str:
    return hashlib.sha256(sablon.sablon_yolu(tur).read_bytes()).hexdigest()


def _hucre_anahtarlari(belge) -> dict:
    """Hücrenin XML öğesi -> "t0r1c1" (birleşik hücre ilk göründüğü yerle anılır)."""
    anahtarlar: dict = {}
    for ti, tablo in enumerate(belge.tables):
        for ri, satir in enumerate(tablo.rows):
            for ci, hucre in enumerate(satir.cells):
                anahtarlar.setdefault(hucre._tc, f"t{ti}r{ri}c{ci}")
    return anahtarlar


class _Izleyici:
    """sablon._hucreye ve _degistir'e gelen her yazıyı kaydeder; yazılacak yazıyı kip belirler.
    kip: "kayit" (yazma, yalnızca kaydet), "olcum" (işaret yaz), "bos" (hiçbir şey yazma)."""

    def __init__(self, belge, kip: str):
        self.anahtarlar = _hucre_anahtarlari(belge)
        self.kip = kip
        self.yazilar: dict[str, dict] = {}
        self.yer_tutucular: dict[str, str] = {}
        self.tarihler: tuple[str, str] | None = None
        self.genislikler: dict[str, float] = {}

    def isaret(self, anahtar: str) -> str:
        return f"WZ{list(self.yazilar).index(anahtar):02d}ZW"

    def hucre(self, hucre, metin: str, punto: float, degistir: bool) -> str:
        anahtar = self.anahtarlar[hucre._tc]
        hizali = hucre.paragraphs[0].alignment == 1
        onceki = self.yazilar.get(anahtar)
        if onceki is not None and self.kip == "kayit":       # aynı (birleşik) hücreye ikinci yazı: docx'te de ardına
            onceki["metin"] += metin
            return metin
        self.yazilar[anahtar] = {"metin": metin, "punto": punto, "orta": hizali, "degistir": degistir}
        if hucre.width:
            self.genislikler[anahtar] = hucre.width / EMU_PUNTO
        if self.kip == "olcum":
            return self.isaret(anahtar)
        if self.kip == "bos":
            return ""
        return metin

    def yer_tutucu(self, hucre, metin: str) -> None:
        self.yer_tutucular[self.anahtarlar[hucre._tc]] = metin

    def tarih(self, baslama: str, bitis: str) -> str:
        self.tarihler = (baslama, bitis)
        if self.kip == "olcum":
            return " - ".join(OLCUM_TARIHLERI)
        if self.kip == "bos":
            bosluk = "".join(RAKAM_BOSLUGU if c.isdigit() else NOKTA_BOSLUGU for c in OLCUM_TARIHLERI[0])
            return f"{bosluk} - {bosluk}"
        return f"{baslama} - {bitis}"


def _izle(tur: str, degerler: dict, kip: str, oran: float = 1.0) -> tuple[_Izleyici, bytes]:
    """Şablonu bu kipte doldurur; izleyiciyi ve docx baytlarını döndürür. oran < 1: tek sayfaya sığdırmak
    için satır yükseklikleri (sablon.satirlari_kis, LibreOffice yolundaki gibi)."""
    belge = docx.Document(str(sablon.sablon_yolu(tur)))
    iz = _Izleyici(belge, kip)
    jeton = sablon.izleyici.set(iz)
    try:
        (sablon.ek2_doldur if tur == "EK-2" else sablon.ek1_doldur)(belge, degerler)
    finally:
        sablon.izleyici.reset(jeton)
    if oran < 1:
        sablon.satirlari_kis(belge, oran)
    cikti = io.BytesIO()
    belge.save(cikti)
    return iz, cikti.getvalue()


# --- hazırlık (LibreOffice'li ortamda) -----------------------------------------------------------


def _tam_degerler(tur: str) -> dict:
    """Her hücrenin en az bir kez yazıldığı değerler (koşullu alanlar da: IBAN, ücret, staj günleri)."""
    from app.formlar.tanim import alanlar

    anahtarlar = {a.anahtar for a in alanlar(tur)}
    degerler = {anahtar: "x" for anahtar in anahtarlar}
    degerler.update({"bolum": sablon_bolum(), "staj_baslama": OLCUM_TARIHLERI[0], "staj_bitis": OLCUM_TARIHLERI[1],
                     "muhendis_sayisi_alani": "x"})
    if "staj_gunleri" in anahtarlar:
        tablolar = docx.Document(str(sablon.sablon_yolu(tur))).tables
        sutun = len(tablolar[3].rows[1].cells) if len(tablolar) > 3 else 0
        degerler["staj_gunleri"] = ", ".join(GUNLER[:sutun])
    else:
        degerler.pop("staj_gunleri", None)
    return degerler


def sablon_bolum() -> str:
    from app.formlar.islemler import BOLUM

    return BOLUM


def ham_koken(metin, sira: int) -> tuple[float, float]:
    """Karakterin taban çizgisindeki başlangıç noktası (yazının yazıldığı nokta)."""
    import ctypes

    import pypdfium2.raw as ham

    x, y = ctypes.c_double(), ctypes.c_double()
    ham.FPDFText_GetCharOrigin(metin, sira, ctypes.byref(x), ctypes.byref(y))
    return x.value, y.value


def _genislik(yazi: str, punto: float) -> float:
    from reportlab.pdfbase.pdfmetrics import stringWidth

    return stringWidth(yazi, _yazi_tipi(), punto)


def _isaret_yerleri(pdf: bytes, isaretler: list[str]) -> tuple[dict, tuple[float, float]]:
    import pypdfium2 as pdfium
    import pypdfium2.raw as ham

    belge = pdfium.PdfDocument(pdf)
    try:
        if len(belge) != 1:
            raise sablon.SablonHatasi(f"Ölçüm PDF'i {len(belge)} sayfa; tek sayfa olmalı.")
        sayfa = belge[0]
        metin = sayfa.get_textpage()
        yerler = {}
        for isaret in isaretler:
            arayici = metin.search(isaret, match_case=True)
            bulunan = arayici.get_next()
            if not bulunan:
                raise sablon.SablonHatasi(f"İşaret PDF'te bulunamadı: {isaret}")
            ilk, adet = bulunan
            x0, y0 = ham_koken(metin, ilk)
            _, _, sag, _ = metin.get_charbox(ilk + adet - 1)
            punto = round(ham.FPDFText_GetFontSize(metin, ilk), 2)
            # Yatay ölçek: işaretin ilk ve son harfinin başlangıç noktaları arası / normal genişlik
            # (ör. EK-2'nin üst paragrafı daraltılmış yazılmış). Hücrelerde 1'dir.
            xs, _ = ham_koken(metin, ilk + adet - 1)
            beklenen = _genislik(isaret[:-1], punto)
            olcek = round((xs - x0) / beklenen, 4) if beklenen else 1.0
            if abs(olcek - 1) < 0.01:
                olcek = 1.0
            yerler[isaret] = {"x": round(x0, 2), "y": round(y0, 2), "sag": round(sag, 2), "punto": punto,
                              "olcek": olcek}
        return yerler, tuple(round(v, 2) for v in sayfa.get_size())
    finally:
        belge.close()


def hazirla(tur: str) -> tuple[bytes, dict]:
    """(boş PDF, ölçüler). LibreOffice gerekir."""
    degerler = _tam_degerler(tur)
    for oran in (1.0, 0.92, 0.84, 0.76):
        olcum, olcum_docx = _izle(tur, degerler, "olcum", oran)
        olcum_pdf = sablon.docx_pdf(olcum_docx)
        if sablon.sayfa_sayisi(olcum_pdf) == 1:
            break
    _, bos_docx = _izle(tur, degerler, "bos", oran)
    isaretler = {anahtar: olcum.isaret(anahtar) for anahtar in olcum.yazilar}
    aranan = list(isaretler.values()) + (list(OLCUM_TARIHLERI) if olcum.tarihler else [])
    yerler, boyut = _isaret_yerleri(olcum_pdf, aranan)
    bos_pdf = sablon.docx_pdf(bos_docx)
    if sablon.sayfa_sayisi(bos_pdf) != 1:
        raise sablon.SablonHatasi("Boş PDF tek sayfa değil.")
    yuvalar = {}
    for anahtar, isaret in isaretler.items():
        y = yerler[isaret]
        bilgi = olcum.yazilar[anahtar]
        genislik = olcum.genislikler.get(anahtar)
        yuvalar[anahtar] = {
            "x": y["x"], "y": y["y"], "orta_x": round((y["x"] + y["sag"]) / 2, 2), "punto": bilgi["punto"],
            "olcek": y["olcek"],
            "orta": bilgi["orta"], "genislik": round(genislik - HUCRE_PAYI, 2) if genislik else None,
            "yer_tutucu": olcum.yer_tutucular.get(anahtar, "").strip() or None,
        }
    olculer = {"form": tur, "sablon_ozeti": sablon_ozeti(tur), "oran": oran, "sayfa": boyut, "yuvalar": yuvalar,
               "tarihler": [yerler[t] for t in OLCUM_TARIHLERI] if olcum.tarihler else []}
    return bos_pdf, olculer


def hepsini_hazirla(klasor: Path) -> list[str]:
    klasor.mkdir(parents=True, exist_ok=True)
    yazilan = []
    for tur in FORMLAR:
        bos_pdf, olculer = hazirla(tur)
        (klasor / f"{tur}.pdf").write_bytes(bos_pdf)
        (klasor / f"{tur}.json").write_text(json.dumps(olculer, ensure_ascii=False, indent=1), encoding="utf-8")
        yazilan += [f"{tur}.pdf", f"{tur}.json"]
    return yazilan


# --- form indirilirken (LibreOffice gerekmez) ----------------------------------------------------


@lru_cache
def _olculer(tur: str) -> tuple[dict, bytes]:
    klasor = bindirme_klasoru()
    try:
        olculer = json.loads((klasor / f"{tur}.json").read_text(encoding="utf-8"))
        bos_pdf = (klasor / f"{tur}.pdf").read_bytes()
    except (OSError, ValueError):
        raise sablon.SablonHatasi(f"{tur} bindirme şablonu yok (bos_formlar/bindirme/).") from None
    if olculer.get("sablon_ozeti") != sablon_ozeti(tur):
        raise sablon.SablonHatasi(f"{tur} şablonu değişmiş; bindirme şablonu yeniden hazırlanmalı.")
    return olculer, bos_pdf


def bos_pdf(tur: str) -> bytes:
    return _olculer(tur)[1]


@lru_cache
def _yazi_tipi() -> str:
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont

    pdfmetrics.registerFont(TTFont(YAZI_TIPI_ADI, str(YAZI_TIPI_DOSYASI)))
    return YAZI_TIPI_ADI


def _satirlar(metin: str, punto: float, genislik: float | None) -> tuple[list[str], float]:
    """Sığdırma: önce küçült (en çok EN_KUCUK_PUNTO), sığmazsa sözcük sözcük alt satıra kaydır."""
    from reportlab.pdfbase.pdfmetrics import stringWidth

    ad = _yazi_tipi()
    if not genislik or stringWidth(metin, ad, punto) <= genislik:
        return [metin], punto
    kucuk = max(EN_KUCUK_PUNTO, punto * genislik / stringWidth(metin, ad, punto))
    if stringWidth(metin, ad, kucuk) <= genislik:
        return [metin], kucuk
    satirlar, satir = [], ""
    for sozcuk in metin.split(" "):
        aday = f"{satir} {sozcuk}" if satir else sozcuk
        if stringWidth(aday, ad, kucuk) <= genislik or not satir:
            satir = aday
        else:
            satirlar.append(satir)
            satir = sozcuk
    return satirlar + ([satir] if satir else []), kucuk


def _yaz(c, x: float, y: float, yazi: str, punto: float, olcek: float) -> None:
    t = c.beginText(x, y)
    t.setFont(_yazi_tipi(), punto)
    if abs(olcek - 1) > 0.005:
        t.setHorizScale(olcek * 100)
    t.textOut(yazi)
    c.drawText(t)


def ust_katman(tur: str, degerler: dict) -> bytes:
    """Yalnızca doldurulan yazıların bulunduğu, şablonla aynı boyutta tek sayfalık PDF."""
    from reportlab.pdfgen import canvas

    olculer, _ = _olculer(tur)
    iz, _ = _izle(tur, degerler, "kayit")
    tampon = io.BytesIO()
    c = canvas.Canvas(tampon, pagesize=tuple(olculer["sayfa"]))
    for anahtar, yuva in olculer["yuvalar"].items():
        yazi = iz.yazilar.get(anahtar)
        metin = yazi["metin"] if yazi else ""
        if not metin and yuva.get("yer_tutucu") and (yazi is None or not yazi["degistir"]):
            metin = yuva["yer_tutucu"]        # koşullu alan (IBAN, ücret) yazılmadıysa şablondaki yer tutucu
        if not metin:
            continue
        punto = yazi["punto"] if yazi else yuva["punto"]
        olcek = yuva.get("olcek", 1.0)
        genislik = yuva.get("genislik")
        satirlar, punto = _satirlar(metin, punto, genislik / olcek if genislik else None)
        for i, satir in enumerate(satirlar):
            y = yuva["y"] - i * punto * SATIR_ARALIGI
            x = yuva["orta_x"] - _genislik(satir, punto) * olcek / 2 if yuva["orta"] else yuva["x"]
            _yaz(c, x, y, satir, punto, olcek)
    if olculer["tarihler"] and iz.tarihler:
        for yer, tarih in zip(olculer["tarihler"], iz.tarihler):
            if tarih:
                _yaz(c, yer["x"], yer["y"], tarih, yer["punto"], yer.get("olcek", 1.0))
    c.showPage()
    c.save()
    return tampon.getvalue()


def pdf_uret(tur: str, degerler: dict) -> bytes:
    """Boş PDF + doldurulan yazılar = tek sayfalık form (kimlik sonra yazılır)."""
    from pypdf import PdfReader, PdfWriter

    _, bos = _olculer(tur)
    sayfa = PdfReader(io.BytesIO(bos)).pages[0]
    sayfa.merge_page(PdfReader(io.BytesIO(ust_katman(tur, degerler))).pages[0])
    yazici = PdfWriter()
    yazici.add_page(sayfa)
    cikti = io.BytesIO()
    yazici.write(cikti)
    return cikti.getvalue()


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] != "hazirla":
        print("Kullanım: python -m app.formlar.bindirme hazirla <çıktı klasörü>")
        sys.exit(1)
    for ad in hepsini_hazirla(Path(sys.argv[2])):
        print("yazıldı:", ad)
