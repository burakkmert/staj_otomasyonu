"""Sistemde doldurulup indirilmiş sayılan örnek formları üretir (ornek_formlar/sistemden/).

Kaynak beklenen.json'daki "sistemden" kayıtlarıdır. Form, uygulamanın kendi kodu ile doldurulur
(backend/app/formlar: resmi şablon, LibreOffice, sistemin basım kuralı); böylece örnek, öğrencinin
sistemden indirdiği PDF'in aynısıdır. Sonra sayfaya imza, kaşe ve elle yazılar mürekkep gibi işlenir
(cizim.py) ve sayfa taranmış PDF olarak kaydedilir. "kimlik" yazan kayıtta PDF'e görünmez kimlik
konur (başka başvurunun formu).

    docker compose -f docker-compose.araclar.yml run --rm --build sistemden-uretici
    docker compose -f docker-compose.araclar.yml run --rm sistemden-uretici --vaka 33
"""

import argparse
import io
import json
import subprocess
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw

import cizim
from uret import COZUNURLUK, TARAMA_BOYUTU, Yerler, ek1_ciz, ek2_ciz

from app.formlar import sablon
from app.okuma.sahte import sistemden_formu

FORMLAR = Path("/ornek_formlar")


def ustunu_ciz_yeniden_yaz(sayfa: Image.Image, yer: Yerler, metin: str) -> None:
    """Basılı yazının üstünü kalemle çizer, aynı yazıyı hemen sağına elle yeniden yazar."""
    sol, ust, sag, alt = yer.bul(metin)
    orta = (ust + alt) / 2
    ImageDraw.Draw(sayfa).line([(sol - 6, orta + 3), (sag + 6, orta - 3)], fill=cizim.MUREKKEP, width=6)
    cizim.kalemle_yaz(sayfa, metin, (sag + 14, ust - 8), 30, el_yazisi=True)


def sayfayi_hazirla(kayit: dict, form: dict, kaseler: dict, gecici: Path) -> Image.Image:
    basili = {k: v["deger"] or "" for k, v in form["alanlar"].items() if k != "ogrenci_onay_tarihi"}
    tur = kayit.get("form", kayit["belge"])
    pdf = b""
    for oran in (1.0, 0.92, 0.84, 0.76):
        pdf = sablon.docx_pdf(sablon.docx_doldur(tur, basili, oran))
        if sablon.sayfa_sayisi(pdf) == 1:
            break
    yol = gecici / "form.pdf"
    yol.write_bytes(pdf)
    subprocess.run(["pdftoppm", "-r", str(COZUNURLUK), "-png", "-singlefile", str(yol), str(gecici / "form")],
                   check=True, capture_output=True)
    sayfa = Image.open(gecici / "form.png").convert("RGB")
    yer = Yerler(yol)
    # Çizim, beklenen.json'daki tarihleri ve adları kullanır (uret.py ile aynı)
    cizilecek = {**form, "alanlar": {**form["alanlar"],
                                      "ogrenci_onay_tarihi": {"deger": kayit.get("ogrenci_onay_tarihi")}}}
    (ek2_ciz if kayit["belge"] == "EK-2" else ek1_ciz)(sayfa, yer, cizilecek, kaseler)
    for alan in kayit.get("elle_degistirilen_alanlar", []):
        ustunu_ciz_yeniden_yaz(sayfa, yer, basili[alan])
    return sayfa


def kaydet(kayit: dict, sayfa: Image.Image) -> Path:
    hedef = FORMLAR / kayit["dosya"]
    hedef.parent.mkdir(parents=True, exist_ok=True)
    cikti = io.BytesIO()
    # Tarih bilgisi yazılmaz: aynı girdi hep aynı dosyayı verir.
    cizim.taranmis(sayfa, kayit["dosya"], TARAMA_BOYUTU).save(
        cikti, "PDF", resolution=170.0, quality=90, creationDate=None, modDate=None)
    pdf = cikti.getvalue()
    if kayit.get("kimlik"):
        k = kayit["kimlik"]
        kimlik = sablon.Kimlik(basvuru_id=k["basvuru"], tur=kayit.get("form", kayit["belge"]),
                               surum=k["surum"], ozet="0123456789abcdef")
        pdf = sablon.kimlik_yaz(pdf, kimlik, f"{kayit['belge']} {kayit['girilen']['ogrenci_no']}")
    hedef.write_bytes(pdf)
    return hedef


def main() -> None:
    ap = argparse.ArgumentParser(description="Sistemden indirilmiş sayılan örnek formları üretir")
    ap.add_argument("--vaka", help="Yalnızca bu numaralı vakanın formları (ör. 33)")
    ap.add_argument("--klasor", default="", help="ornek_formlar altındaki alt klasör (demo verisi için: demo)")
    args = ap.parse_args()
    global FORMLAR
    FORMLAR = FORMLAR / args.klasor
    veri = json.loads((FORMLAR / "beklenen.json").read_text(encoding="utf-8"))
    kayitlar = [k for k in veri.get("sistemden", []) if not args.vaka or k["vaka"] == args.vaka]
    if not kayitlar:
        raise SystemExit(f"'{args.vaka}' numaralı vaka yok.")
    with tempfile.TemporaryDirectory() as g:
        for kayit in kayitlar:
            sayfa = sayfayi_hazirla(kayit, sistemden_formu(kayit), veri["kaseler"], Path(g))
            print(f"{kaydet(kayit, sayfa).relative_to(FORMLAR)} üretildi.")


if __name__ == "__main__":
    main()
