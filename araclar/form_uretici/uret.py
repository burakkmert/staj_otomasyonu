"""Uydurma test formlarını ornek_formlar/beklenen.json'dan üretir.

Tek kaynak beklenen.json'dur: formda yazacak değerler, imza ve kaşeler oradan gelir. Böylece
"formda gerçekte ne yazıyor" ile formun kendisi ayrışamaz.

Adımlar: boş docx doldurulur -> LibreOffice ile PDF -> sayfa resmi -> imza ve kaşe çizilir ->
taranmış PDF (tek sayfa resmi) ya da bulanık fotoğraf (JPG) olarak kaydedilir.

    docker compose -f docker-compose.araclar.yml run --rm --build form-uretici
    docker compose -f docker-compose.araclar.yml run --rm form-uretici --vaka 08
"""

import argparse
import html
import json
import re
import subprocess
import tempfile
from pathlib import Path

from PIL import Image

import cizim
from doldur import doldur, kagitta

SABLONLAR = Path("/bos_formlar")
FORMLAR = Path("/ornek_formlar")
COZUNURLUK = 340                     # çizim bu çözünürlükte yapılır
TARAMA_BOYUTU = (1406, 1988)         # kaydedilen sayfa (A4, 170 nokta/inç)
OLCEK = COZUNURLUK / 72              # PDF noktası -> piksel


def pdfe_cevir(docx: Path) -> Path:
    subprocess.run(["soffice", "--headless", "--convert-to", "pdf", "--outdir", str(docx.parent), str(docx)],
                   check=True, capture_output=True, timeout=180)
    return docx.with_suffix(".pdf")


def sayfa_sayisi(pdf: Path) -> int:
    cikti = subprocess.run(["pdfinfo", str(pdf)], check=True, capture_output=True, text=True).stdout
    return int(re.search(r"Pages:\s+(\d+)", cikti).group(1))


class Yerler:
    """Sayfadaki sözcüklerin yeri (piksel). İmza ve kaşe, formdaki etiketlere göre yerleştirilir."""

    def __init__(self, pdf: Path):
        cikti = subprocess.run(["pdftotext", "-bbox", "-f", "1", "-l", "1", str(pdf), "-"],
                               check=True, capture_output=True, text=True).stdout
        desen = r'<word xMin="([\d.]+)" yMin="([\d.]+)" xMax="([\d.]+)" yMax="([\d.]+)">(.*?)</word>'
        self.sozcukler = [(html.unescape(m[4]), *(float(k) * OLCEK for k in m[:4]))
                          for m in re.findall(desen, cikti)]

    def bul(self, metin: str, kacinci: int = 0) -> tuple[float, float, float, float]:
        """Yan yana sözcüklerden oluşan metnin kutusu (sol, üst, sağ, alt)."""
        aranan = metin.split()
        bulunan = []
        for i in range(len(self.sozcukler) - len(aranan) + 1):
            dilim = self.sozcukler[i:i + len(aranan)]
            if [s[0] for s in dilim] == aranan:
                bulunan.append((dilim[0][1], min(s[2] for s in dilim), dilim[-1][3], max(s[4] for s in dilim)))
        if len(bulunan) <= kacinci:
            raise SystemExit(f"Sayfada '{metin}' ({kacinci + 1}.) bulunamadı.")
        return bulunan[kacinci]


def ek1_ciz(sayfa, yer: Yerler, form: dict, kaseler: dict) -> None:
    a = {k: v["deger"] for k, v in form["alanlar"].items()}
    _, ust, sag, alt = yer.bul("İmza / Kaşe")
    orta = (ust + alt) / 2
    if form["isyeri_kasesi"] == "var":
        cizim.kase(sayfa, a["isyeri_adi"], kaseler[a["isyeri_adi"]], (sag + 45, orta - 135), 640, 225)
    if form["isyeri_imzasi"] == "var":
        cizim.imza(sayfa, a["yetkili_ad"], (sag + 330, orta - 70), 330)
    _, ust, sag, _ = yer.bul("Tarih:")
    if a["ogrenci_onay_tarihi"]:
        cizim.kalemle_yaz(sayfa, kagitta(a["ogrenci_onay_tarihi"]), (sag + 18, ust), 42)
    if form["ogrenci_imzasi"] == "var":
        _, ust, sag, _ = yer.bul("İmza:")
        cizim.imza(sayfa, a["ad_soyad"], (sag + 28, ust - 85), 300)
    if "revizyon_tarihi" in form.get("elle_yazilan", []):
        _, ust, _, _ = yer.bul("Revizyon Tarihi")
        sol = yer.bul(form["dokuman_no"])[0]
        cizim.kalemle_yaz(sayfa, kagitta(form["revizyon_tarihi"]), (sol, ust - 16), 64, el_yazisi=True)


def ek2_ciz(sayfa, yer: Yerler, form: dict, kaseler: dict) -> None:
    a = {k: v["deger"] for k, v in form["alanlar"].items()}
    firma, yetkili = a["firma_adi"], form["yetkili_ad"]

    def ogrenci(baslik, anahtar):
        if form[anahtar] == "var":
            sol, _, _, alt = yer.bul(baslik)
            cizim.kalemle_yaz(sayfa, a["ad_soyad"], (sol - 175, alt + 22), 42)
            cizim.imza(sayfa, a["ad_soyad"], (sol + 150, alt - 5), 290)

    def isletme(baslik, anahtar):
        if form[anahtar] == "var":
            sol, _, _, alt = yer.bul(baslik)
            cizim.kase(sayfa, firma, kaseler[firma], (sol - 190, alt + 4), 620, 190)
            cizim.imza(sayfa, yetkili, (sol + 250, alt + 10), 320)
            cizim.kalemle_yaz(sayfa, yetkili, (sol + 480, alt - 2), 40)

    ogrenci("Öğrenci Ad Soyad İmza", "ucret_talebi_ogrenci_imzasi")
    isletme("Firma Kaşe–Yetkili Ad Soyad İmza", "katki_talebi_firma_imza_kase")
    ogrenci("Stajyer Öğrenci Adı Soyadı İmza", "alt_ogrenci_imzasi")
    isletme("Firma Kaşe İmza Tarih", "alt_firma_imza_kase")


def sayfayi_hazirla(form: dict, kaseler: dict, gecici: Path) -> Image.Image:
    docx = gecici / f"{Path(form['dosya']).stem}.docx"
    for oran in (1.0, 0.92, 0.84, 0.76, 0.68):
        doldur(SABLONLAR / f"{form['belge']}.docx", docx, form, oran)
        pdf = pdfe_cevir(docx)
        if sayfa_sayisi(pdf) == 1:
            break
    else:
        raise SystemExit(f"{form['dosya']} tek sayfaya sığmadı.")
    subprocess.run(["pdftoppm", "-r", str(COZUNURLUK), "-png", "-singlefile", str(pdf), str(docx.with_suffix(""))],
                   check=True, capture_output=True)
    sayfa = Image.open(docx.with_suffix(".png")).convert("RGB")
    (ek2_ciz if form["belge"] == "EK-2" else ek1_ciz)(sayfa, Yerler(pdf), form, kaseler)
    return sayfa


def kaydet(form: dict, sayfa: Image.Image) -> Path:
    hedef = FORMLAR / form["dosya"]
    if hedef.suffix == ".jpg":
        cizim.bulanik_fotograf(sayfa).save(hedef, quality=82)
    else:
        # Tarih bilgisi yazılmaz: aynı girdi hep aynı dosyayı verir.
        cizim.taranmis(sayfa, form["dosya"], TARAMA_BOYUTU).save(
            hedef, "PDF", resolution=170.0, quality=90, creationDate=None, modDate=None)
    return hedef


def main() -> None:
    ap = argparse.ArgumentParser(description="Uydurma test formlarını üretir")
    ap.add_argument("--vaka", help="Yalnızca bu numaralı vakanın formları (ör. 16)")
    args = ap.parse_args()
    veri = json.loads((FORMLAR / "beklenen.json").read_text(encoding="utf-8"))
    formlar = [f for f in veri["formlar"] if not args.vaka or f["vaka"] == args.vaka]
    if not formlar:
        raise SystemExit(f"'{args.vaka}' numaralı vaka yok.")
    with tempfile.TemporaryDirectory() as g:
        for form in formlar:
            if form.get("ayni_gorunum"):
                # Görünüşü aynı, içeriği farklı dosya: sona yalnızca bir PDF yorumu eklenir.
                asil = (FORMLAR / form["ayni_gorunum"]).read_bytes()
                (FORMLAR / form["dosya"]).write_bytes(asil + f"\n% {form['vaka']}\n".encode())
            else:
                kaydet(form, sayfayi_hazirla(form, veri["kaseler"], Path(g)))
            print(f"{form['dosya']} üretildi.")


if __name__ == "__main__":
    main()
