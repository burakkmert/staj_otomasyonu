"""Uydurma staj sonu belgelerini üretir: staj defteri, sicil fişi, banka dekontu.

Girdi ve beklenen değerler: ornek_formlar/staj_sonu/beklenen.json
  docker compose -f docker-compose.araclar.yml run --rm --build --entrypoint python form-uretici staj_sonu.py
Yalnızca bir dosya: sonuna dosya adını ekle.
"""

import json
import subprocess
import sys
import tempfile
from datetime import date
from pathlib import Path

import docx
import qrcode
from docx.shared import Pt
from PIL import Image, ImageDraw, ImageFont

import cizim
from doldur import ALT_NOT, YAZI_TIPI, kagitta
from uret import COZUNURLUK, SABLONLAR, Yerler, pdfe_cevir, sayfa_sayisi

KLASOR = Path("/ornek_formlar/staj_sonu")
A4 = (2480, 3508)                # çizim: 300 nokta/inç
DEFTER_BOYUTU = (992, 1403)      # kayıt: 120 nokta/inç; defter küçük kalsın
BELGE_BOYUTU = (1406, 1988)      # sicil fişi ve dekont: 170 nokta/inç
GUN_ADLARI = ["Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar"]
ISLER = [
    ("Geliştirme ortamı kuruldu", "Bilgisayara kod düzenleyici, sürüm denetimi ve veritabanı kuruldu. Ekibin klasör "
     "düzeni ve adlandırma kuralları okundu. İlk deneme projesi çalıştırıldı."),
    ("Veritabanı tabloları incelendi", "Uygulamanın tabloları ve aralarındaki bağlar çizildi. Birincil ve yabancı "
     "anahtarların ne işe yaradığı örnek sorgularla denendi."),
    ("Liste ekranı yazıldı", "Kayıtların listelendiği ekran hazırlandı. Sayfalama ve arama kutusu eklendi. Yanlış "
     "girilen değerlerde kullanıcıya açık bir uyarı gösterildi."),
    ("Testler yazıldı", "Hesaplama işlevleri için birim testleri yazıldı. Sınır değerlerde bulunan iki hata "
     "düzeltildi ve testler yeniden çalıştırıldı."),
    ("Kod gözden geçirme", "Yazılan kod ekiple birlikte okundu. Tekrarlanan bölümler tek işlevde toplandı, "
     "açıklama satırları güncellendi."),
]


def _tip(punto: int, kalin: bool = False) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(cizim.KALIN if kalin else cizim.DUZ, punto)


def _sar(metin: str, tip, genislik: int) -> list[str]:
    satirlar, satir = [], ""
    for kelime in metin.split():
        aday = f"{satir} {kelime}".strip()
        if tip.getlength(aday) > genislik and satir:
            satirlar.append(satir)
            satir = kelime
        else:
            satir = aday
    return [*satirlar, satir]


def _bos_sayfa() -> tuple[Image.Image, ImageDraw.ImageDraw]:
    sayfa = Image.new("RGB", A4, "white")
    ciz = ImageDraw.Draw(sayfa)
    ciz.text((A4[0] / 2, A4[1] - 110), ALT_NOT, fill=(120, 120, 120), font=_tip(34), anchor="mm")
    return sayfa, ciz


def _satirlar(ciz, satirlar, x: int, y: int, punto: int, aralik: int) -> int:
    for ad, deger in satirlar:
        ciz.text((x, y), ad, fill="black", font=_tip(punto, True))
        ciz.text((x + 640, y), deger, fill="black", font=_tip(punto))
        y += aralik
    return y


def kapak(d: dict) -> Image.Image:
    sayfa, ciz = _bos_sayfa()
    ciz.rectangle([160, 160, A4[0] - 160, A4[1] - 200], outline="black", width=5)
    for i, yazi in enumerate(("T.C. BALIKESİR ÜNİVERSİTESİ", "MÜHENDİSLİK FAKÜLTESİ", "BİLGİSAYAR MÜHENDİSLİĞİ BÖLÜMÜ")):
        ciz.text((A4[0] / 2, 520 + i * 100), yazi, fill="black", font=_tip(66, True), anchor="mm")
    ciz.text((A4[0] / 2, 1250), "STAJ DEFTERİ", fill="black", font=_tip(130, True), anchor="mm")
    _satirlar(ciz, (("Adı Soyadı", d["ogrenci"]), ("Öğrenci No", d["ogrenci_no"]), ("İşyeri", d["firma"]),
                    ("Staj Tarihleri", d["tarihler"])), 380, 1800, 54, 130)
    return sayfa


def gunluk(d: dict, s: dict, sira: int, kaseler: dict) -> Image.Image:
    sayfa, ciz = _bos_sayfa()
    gun = date.fromisoformat(s["tarih"])
    ciz.rectangle([160, 160, A4[0] - 160, A4[1] - 200], outline="black", width=4)
    ciz.line([160, 420, A4[0] - 160, 420], fill="black", width=4)
    ciz.text((220, 200), "Staj günü", fill="black", font=_tip(46, True))
    ciz.text((220, 290), f"{sira}. gün", fill="black", font=_tip(54))
    ciz.text((1500, 200), "Tarih", fill="black", font=_tip(46, True))
    ciz.text((1500, 290), f"{kagitta(s['tarih'])} {GUN_ADLARI[gun.weekday()]}", fill="black", font=_tip(54))
    baslik, metin = ISLER[(sira - 1) % len(ISLER)]
    ciz.text((220, 500), f"Yapılan iş: {baslik}", fill="black", font=_tip(56, True))
    y = 640
    for parca in (metin, "Öğrenilenler günün sonunda not edildi ve ertesi günün işi planlandı."):
        for satir in _sar(parca, _tip(52), A4[0] - 460):
            ciz.text((220, y), satir, fill="black", font=_tip(52))
            y += 84
        y += 50
    ciz.line([160, 2780, A4[0] - 160, 2780], fill="black", width=4)
    ciz.text((220, 2810), "İşyeri yetkilisi: imza ve kaşe", fill="black", font=_tip(46, True))
    if s["kase"] == "var":
        cizim.kase(sayfa, d["firma"], kaseler[d["firma"]], (260 + sira % 4 * 15, 2920 + sira % 3 * 12), 900, 270)
    if s["imza"] == "var":
        cizim.imza(sayfa, d["yetkili"], (1400 + sira % 5 * 20, 2910 + sira % 3 * 15), 560)
    return sayfa


def son_sayfa(d: dict, s: dict, kaseler: dict) -> Image.Image:
    sayfa, ciz = _bos_sayfa()
    ciz.rectangle([160, 160, A4[0] - 160, A4[1] - 200], outline="black", width=4)
    ciz.text((A4[0] / 2, 500), "STAJ VLOGU", fill="black", font=_tip(90, True), anchor="mm")
    if s["baglanti"]:
        ciz.text((A4[0] / 2, 800), s["baglanti"], fill="black", font=_tip(58), anchor="mm")
    if s["karekod"] == "var":
        kod = qrcode.make(s["baglanti"], box_size=24, border=4).get_image().convert("RGB")
        sayfa.paste(kod, ((A4[0] - kod.width) // 2, 1000))
    if s["kase"] == "var":
        cizim.kase(sayfa, d["firma"], kaseler[d["firma"]], (260, 2920), 900, 270)
    if s["imza"] == "var":
        cizim.imza(sayfa, d["yetkili"], (1400, 2910), 560)
    return sayfa


def defter(d: dict, kaseler: dict) -> None:
    sayfalar, sira = [], 0
    for i, s in enumerate(d["sayfalar"]):
        if s["tur"] == "gunluk":
            sira += 1
            sayfa = gunluk(d, s, sira, kaseler)
        else:
            sayfa = kapak(d) if i == 0 else son_sayfa(d, s, kaseler)
        sayfalar.append(sayfa.resize(DEFTER_BOYUTU, Image.LANCZOS))
    sayfalar[0].save(KLASOR / d["dosya"], "PDF", resolution=120.0, quality=72, save_all=True,
                     append_images=sayfalar[1:], creationDate=None, modDate=None)


# --- sicil fişi ---------------------------------------------------------------------------


def _hucre(hucre, metin: str) -> None:
    """Hücredeki noktaların yerine değeri yazar; değer boşsa noktalar kalır."""
    if not metin:
        return
    for p in hucre.paragraphs:
        for parca in p.runs:
            parca.text = ""
    parca = hucre.paragraphs[0].add_run(metin)
    parca.font.name, parca.font.size = YAZI_TIPI, Pt(10)


def sicil(f: dict, kaseler: dict, gecici: Path) -> None:
    a = {k: kagitta(v["deger"]) for k, v in f["alanlar"].items()}
    belge = docx.Document(SABLONLAR / "Sicil_fisi.docx")
    ogrenci, notlar, amir = belge.tables
    tarihler = f"{a['staj_baslama']}  ---  {a['staj_bitis']}"
    for i, deger in enumerate((a["ad_soyad"], a["ogrenci_no"], a["isletme_adi"], "Web uygulaması geliştirme",
                               "Yazılım birimi", tarihler)):
        _hucre(ogrenci.cell(i, 1), deger)
    for i, k in enumerate(("not_devam", "not_sorumluluk", "not_vaktinde", "not_grup", "not_gelistirme")):
        _hucre(notlar.cell(i, 1), f": {a[k]}" if a[k] else ": ……")
    _hucre(amir.cell(1, 1), a["amir_ad"])
    _hucre(amir.cell(2, 1), a["amir_unvan"])
    for tablo in (ogrenci, notlar, amir):       # yazı tipi farkı formu ikinci sayfaya taşırmasın
        for p in (p for satir in tablo.rows for h in satir.cells for p in h.paragraphs):
            p.paragraph_format.line_spacing = 1.0
            p.paragraph_format.space_after = p.paragraph_format.space_before = Pt(0)
    yol = gecici / f"{Path(f['dosya']).stem}.docx"
    belge.save(yol)
    pdf = pdfe_cevir(yol)
    if sayfa_sayisi(pdf) != 1:
        raise SystemExit(f"{f['dosya']} tek sayfaya sığmadı.")
    subprocess.run(["pdftoppm", "-r", str(COZUNURLUK), "-png", "-singlefile", str(pdf), str(yol.with_suffix(""))],
                   check=True, capture_output=True)
    sayfa = Image.open(yol.with_suffix(".png")).convert("RGB")
    yer = Yerler(pdf)
    if f["fotograf"] == "var":      # uydurma vesikalık: çizilmiş siluet, gerçek kişi değil
        x, y = 2212, 685            # formdaki fotoğraf kutusunun içi (340 nokta/inç)
        ciz = ImageDraw.Draw(sayfa)
        ciz.rectangle([x, y, x + 350, y + 430], fill=(196, 210, 224))
        ciz.ellipse([x + 105, y + 70, x + 245, y + 245], fill=(150, 120, 100))
        ciz.pieslice([x + 30, y + 265, x + 320, y + 620], 180, 360, fill=(70, 84, 110))
        if f["ogrenci_isleri_muhru"] == "var":
            muhur = Image.new("L", (300, 300), 0)
            m = ImageDraw.Draw(muhur)
            m.ellipse([6, 6, 294, 294], outline=235, width=8)
            m.ellipse([60, 60, 240, 240], outline=220, width=4)
            for i, yazi in enumerate(("BALIKESİR ÜNİV.", "ÖĞRENCİ", "İŞLERİ")):
                m.text((150, 108 + i * 42), yazi, fill=235, font=_tip(21 if i == 0 else 32, True), anchor="mm")
            cizim._isle(sayfa, muhur.rotate(-12, resample=Image.BICUBIC), (120, 40, 120), (x - 110, y + 250))
    sol, ust, _, _ = yer.bul("(Kaşe ve İmza)")
    if f["amir_kasesi"] == "var":
        cizim.kase(sayfa, a["isletme_adi"], kaseler[a["isletme_adi"]], (sol - 190, ust - 230), 620, 190)
    if f["amir_imzasi"] == "var":
        cizim.imza(sayfa, a["amir_ad"], (sol + 150, ust - 180), 330)
    cizim.taranmis(sayfa, f["dosya"], BELGE_BOYUTU).save(
        KLASOR / f["dosya"], "PDF", resolution=170.0, quality=88, creationDate=None, modDate=None)


def dekont(d: dict) -> None:
    sayfa, ciz = _bos_sayfa()
    ciz.text((220, 260), "UYDURMA BANK", fill="black", font=_tip(90, True))
    ciz.text((220, 400), "Havale dekontu", fill="black", font=_tip(64))
    ciz.line([200, 520, A4[0] - 200, 520], fill="black", width=4)
    _satirlar(ciz, d["satirlar"], 220, 640, 54, 130)
    cizim.taranmis(sayfa, d["dosya"], BELGE_BOYUTU).save(
        KLASOR / d["dosya"], "PDF", resolution=170.0, quality=80, creationDate=None, modDate=None)


def main() -> None:
    global KLASOR
    secilen = set(sys.argv[1:])
    if "--demo" in secilen:          # deneme (demo) verisinin defteri ve sicil fişi
        secilen.discard("--demo")
        KLASOR = KLASOR.parent / "demo" / "staj_sonu"
    veri = json.loads((KLASOR / "beklenen.json").read_text(encoding="utf-8"))
    kaseler = json.loads((KLASOR.parent / "beklenen.json").read_text(encoding="utf-8"))["kaseler"]
    with tempfile.TemporaryDirectory() as g:
        for tur, uret in (("defterler", lambda x: defter(x, kaseler)),
                          ("sicil_fisleri", lambda x: sicil(x, kaseler, Path(g))), ("dekontlar", dekont)):
            for x in veri[tur]:
                if not secilen or x["dosya"] in secilen:
                    uret(x)
                    print(f"{x['dosya']} üretildi.")


if __name__ == "__main__":
    main()
