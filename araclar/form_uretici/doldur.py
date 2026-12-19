"""Boş formu (docx) beklenen.json'daki değerlerle doldurur.

Boş bırakılacak alan boş kalır; imza, kaşe ve elle yazılanlar burada değil, sayfa resmine çizilir
(cizim.py). Yerler boş formlardaki tabloların satır ve sütunlarıdır.
"""

import re
from datetime import date

import docx
from docx.oxml.ns import qn
from docx.shared import Pt

YAZI_TIPI = "Liberation Sans"
GUNLER = ["Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi"]
ALT_NOT = "UYDURMA TEST BELGESİ - gerçek kişi ve kurum bilgisi içermez"

# alan: (tablo, satır, sütun)
EK1_HUCRELERI = {
    "ad_soyad": (0, 1, 1), "dogum_tarihi": (0, 2, 1), "ogrenci_no": (0, 3, 1), "onceki_stajlar": (0, 0, 3),
    "isyeri_adi": (1, 0, 1), "faaliyet_alani": (1, 1, 1), "isyeri_telefon": (1, 2, 1), "faks": (1, 3, 1),
    "isyeri_eposta": (1, 4, 1), "calisan_sayisi": (1, 5, 1), "muhendis_sayisi_alani": (1, 6, 1),
    "yurt_disi": (1, 0, 3), "staj_baslama": (1, 1, 3), "staj_bitis": (1, 2, 3), "staj_turu_gun_sayisi": (1, 3, 3),
    "cumartesi": (1, 5, 3), "ucret_aliyor_mu": (1, 6, 3),
    "yetkili_ad": (2, 0, 1), "yetkili_unvan": (2, 1, 1), "yetkili_eposta": (2, 2, 1), "yetkili_telefon": (2, 3, 1),
}
EK2_OGRENCI = {"ad_soyad": 1, "tc_kimlik_no": 2, "dogum_tarihi": 3, "ogrenci_no": 4, "bolum": 5}
EK2_FIRMA = {"vergi_no": 0, "sgk_no": 1, "vergi_dairesi": 2, "firma_adi": 3, "calisan_sayisi": 4,
             "firma_adresi": 6, "banka_sube": 7, "gun_sayisi": 11}


def kagitta(deger: str | None) -> str:
    """ISO tarihi formdaki gibi gün.ay.yıl yazar; diğer değerler olduğu gibi."""
    if deger and re.fullmatch(r"\d{4}-\d{2}-\d{2}", deger):
        return date.fromisoformat(deger).strftime("%d.%m.%Y")
    return deger or ""


def _yaz(paragraf, metin: str, punto: float = 9) -> None:
    parca = paragraf.add_run(metin)
    parca.font.name, parca.font.size = YAZI_TIPI, Pt(punto)
    parca.font.bold = parca.font.italic = False


def _hucreye(hucre, metin: str, punto: float = 9) -> None:
    if metin:
        _yaz(hucre.paragraphs[0], metin, punto)


def _degistir(hucre, metin: str, punto: float = 9) -> None:
    """Hücrenin ilk paragrafındaki yazıyı (ör. 'TR', noktalar) silip yerine metni yazar."""
    for parca in hucre.paragraphs[0].runs:
        parca.text = ""
    _hucreye(hucre, metin, punto)


def _metni_yaz(hucre, metin: str) -> None:
    """Hücredeki yazıyı biçimini bozmadan değiştirir (başlık kutusu). Alan kodları (sayfa no) kalkar."""
    ilk = True
    for p in hucre._tc.iter(qn("w:p")):
        for r in list(p.iter(qn("w:r"))):
            for t in list(r):
                if t.tag in (qn("w:fldChar"), qn("w:instrText")):
                    r.remove(t)
            for t in r.iter(qn("w:t")):
                t.text = metin if ilk else ""
                ilk = False


def _denetimleri_ac(kok) -> None:
    """Word içerik denetimlerini (sdt) kaldırıp içindekileri yerine koyar; LibreOffice birden çok
    paragraflı denetimde satırları birleştiriyor."""
    for sdt in list(kok.iter(qn("w:sdt"))):
        icerik = sdt.find(qn("w:sdtContent"))
        for cocuk in list(icerik if icerik is not None else ()):
            sdt.addprevious(cocuk)
        sdt.getparent().remove(sdt)


def _baslik_kutusu(belge, form: dict) -> None:
    elle = form.get("elle_yazilan", [])
    degerler = [form["dokuman_no"], "19.03.2025",
                "" if "revizyon_tarihi" in elle else kagitta(form["revizyon_tarihi"]), form["revizyon_no"], "1/1"]
    for bolum in belge.sections:
        for ust in (bolum.header, bolum.first_page_header, bolum.even_page_header):
            _denetimleri_ac(ust._element)
            for tablo in ust.tables:
                if len(tablo.rows) == 5:
                    for satir, deger in zip(tablo.rows, degerler):
                        _metni_yaz(satir.cells[-1], deger)


def _bolum_adi(belge, bolum: str) -> None:
    """Giriş metnindeki '……….Mühendisliği Bölümünde' noktalarının yerine bölüm adı."""
    for p in belge.paragraphs:
        if "Mühendisliği Bölümünde" in p.text and p.text.lstrip().startswith("…"):
            yazildi = False
            for parca in p.runs:
                if re.fullmatch(r"[….\s]*", parca.text) and parca.text and not yazildi:
                    parca.text, yazildi = f"{bolum} ", True
                elif "…" in parca.text:
                    temiz = re.sub(r"^[…\s.]+", "", parca.text)
                    parca.text = temiz if yazildi else f"{bolum} {temiz}"
                    yazildi = True
                elif yazildi and parca.text.startswith("."):
                    parca.text = parca.text.lstrip(".")
                if "Mühendisliği" in parca.text:
                    return
            return


def _tarihler(belge_ya_da_hucre, metin: str, desen: str) -> None:
    for p in belge_ya_da_hucre.paragraphs:
        if re.search(desen, p.text):
            tam = re.sub(desen, metin, p.text)
            parcalar = p.runs
            parcalar[0].text = tam
            for parca in parcalar[1:]:
                parca.text = ""


def ek1_doldur(belge, form: dict) -> None:
    a = {k: kagitta(v["deger"]) for k, v in form["alanlar"].items()}
    t = belge.tables
    _bolum_adi(belge, a["bolum"])
    _hucreye(t[0].cell(0, 1), " / ".join(x for x in (a["tc_kimlik_no"], a.get("uyruk", "")) if x))
    _hucreye(t[0].cell(3, 3), f"{a['eposta']} / {a['telefon']}", 7.5)
    for alan, (tablo, satir, sutun) in EK1_HUCRELERI.items():
        uzun = alan in ("isyeri_adi", "muhendis_sayisi_alani")
        _hucreye(t[tablo].cell(satir, sutun), a[alan], 8.5 if uzun else 9)
    if "staj_gunleri" in a:
        for gun in a["staj_gunleri"].split(", "):
            hucre = t[3].cell(1, GUNLER.index(gun))
            hucre.paragraphs[0].alignment = 1
            _hucreye(hucre, "X", 10)


def ek2_doldur(belge, form: dict) -> None:
    a = {k: kagitta(v["deger"]) for k, v in form["alanlar"].items()}
    ogrenci, firma = belge.tables
    tarihler = f"{a['staj_baslama']} - {a['staj_bitis']}"
    for p in belge.paragraphs:
        if "staj tarihleri arasında" in p.text:
            for parca in p.runs:
                parca.text = re.sub(r"[….]+/[….]+/202[….]+\s*-\s*[….]+/[….]+/202[….]+", f" {tarihler}", parca.text)
    for alan, satir in EK2_OGRENCI.items():
        _hucreye(ogrenci.cell(satir, 1), " " + a[alan])
    _degistir(ogrenci.cell(6, 1), f": {a['telefon']}          E-posta: {a['eposta']}")
    for alan, satir in EK2_FIRMA.items():
        _hucreye(firma.cell(satir, 2), a[alan])
    _hucreye(firma.cell(5, 2), " / ".join(x for x in (a["firma_telefon"], a["firma_faks"]) if x))
    iban = a["iban"]
    if iban:
        _degistir(firma.cell(8, 2), " ".join(iban[i:i + 4] for i in range(0, len(iban), 4)))
    _degistir(firma.cell(9, 2), f"{float(a['ucret']):,.2f} TL".replace(",", "_").replace(".", ",").replace("_", "."))
    _degistir(firma.cell(10, 2), tarihler)

    onay = kagitta(form["onay_tarihi"])
    noktali = r"[…. ]+/[…. ]*/\s*20[…. ]*"
    _tarihler(ogrenci.cell(7, 2), onay, noktali)
    if form["katki_talebi_firma_imza_kase"] == "var":
        _tarihler(ogrenci.cell(8, 2), onay, noktali)
    _tarihler(firma.cell(12, 0), onay, noktali)
    _tarihler(firma.cell(12, 3), onay, noktali)


def _alt_not(belge) -> None:
    for bolum in belge.sections:
        altlar = [bolum.footer] + ([bolum.first_page_footer] if bolum.different_first_page_header_footer else [])
        for alt in altlar:
            alt.is_linked_to_previous = False
            p = alt.paragraphs[0]
            for parca in p.runs:
                parca.text = ""
            _yaz(p, ALT_NOT, 7)


def satirlari_kis(belge, oran: float) -> None:
    """Form tek sayfaya sığmazsa satır yüksekliklerini küçültür (gerçek form tek sayfadır)."""
    for tablo in belge.tables:
        for satir in tablo.rows:
            if satir.height:
                satir.height = int(satir.height * oran)
    if oran < 0.9:
        for bolum in belge.sections:
            bolum.bottom_margin = int(bolum.bottom_margin * oran)


def doldur(sablon, hedef, form: dict, oran: float = 1.0) -> None:
    belge = docx.Document(sablon)
    _baslik_kutusu(belge, form)
    (ek2_doldur if form["belge"] == "EK-2" else ek1_doldur)(belge, form)
    _alt_not(belge)
    if oran < 1:
        satirlari_kis(belge, oran)
    belge.save(hedef)
