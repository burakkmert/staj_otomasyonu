"""Görsel karşılaştırma: aynı uydurma bilgilerle LibreOffice ve bindirme çıktısını yan yana üretir.

    python -m app.formlar.bindirme_ornek <çıktı klasörü>

Her form için <form>_libreoffice.pdf, <form>_bindirme.pdf ve ikisinin yan yana PNG'si (<form>_karsilastirma.png)
yazılır. LibreOffice gerekir (Docker'daki backend imajı). Bütün bilgiler uydurmadır.
"""

import io
import sys
from pathlib import Path

from app.formlar import bindirme, sablon
from app.formlar.islemler import basilacak

EK1 = {
    "tc_kimlik_no": "10000000146", "uyruk": "", "ad_soyad": "Deniz Uydurma", "dogum_tarihi": "2005-03-14",
    "ogrenci_no": "202313709001", "onceki_stajlar": "", "eposta": "ogrenci1@ornek.test", "telefon": "0555 000 00 01",
    "bolum": "Bilgisayar", "isyeri_adi": "Çınaraltı Yazılım Ltd. Şti.", "faaliyet_alani": "Mobil uygulama",
    "isyeri_telefon": "0266 000 00 10", "faks": "", "isyeri_eposta": "bilgi@cinaralti.ornek.test",
    "calisan_sayisi": "14", "muhendis_sayisi": "3", "muhendis_alani": "Bilgisayar", "yurt_disi": "H",
    "staj_baslama": "2027-07-05", "staj_bitis": "2027-08-02", "staj_turu_gun_sayisi": "Staj 1 (20 iş günü)",
    "cumartesi": "H", "ucret_aliyor_mu": "E", "staj_gunleri": "Pazartesi, Çarşamba, Cuma",
    "yetkili_ad": "Selin Kurmaca", "yetkili_unvan": "Yazılım Müdürü", "yetkili_eposta": "selin@cinaralti.ornek.test",
    "yetkili_telefon": "0532 000 00 20",
}
EK2 = {
    "ad_soyad": "Deniz Uydurma", "tc_kimlik_no": "10000000146", "dogum_tarihi": "2005-03-14",
    "ogrenci_no": "202313709001", "bolum": "Bilgisayar", "telefon": "0555 000 00 01", "eposta": "ogrenci1@ornek.test",
    "vergi_no": "1234567890", "sgk_no": "", "vergi_dairesi": "Karesi", "firma_adi": "Çınaraltı Yazılım Ltd. Şti.",
    "calisan_sayisi": "14", "firma_telefon": "0266 000 00 10", "firma_faks": "", "firma_adresi": "Deneme Cad. No:12 Balıkesir",
    "banka_sube": "Uydurma Bankası Karesi Şubesi", "iban": "TR330006100519786457841326", "ucret": "17002.5",
    "staj_baslama": "2027-07-05", "staj_bitis": "2027-08-02", "gun_sayisi": "20",
}


def resim(pdf: bytes):
    import pypdfium2 as pdfium

    belge = pdfium.PdfDocument(pdf)
    try:
        return belge[0].render(scale=2).to_pil()
    finally:
        belge.close()


def calistir(klasor: Path) -> None:
    from PIL import Image

    klasor.mkdir(parents=True, exist_ok=True)
    for tur, ham in (("EK-1", EK1), ("EK-1A", EK1), ("EK-2", EK2)):
        degerler = basilacak(tur, ham)
        lo = b""
        for oran in (1.0, 0.92, 0.84, 0.76):
            lo = sablon.docx_pdf(sablon.docx_doldur(tur, degerler, oran))
            if sablon.sayfa_sayisi(lo) == 1:
                break
        bd = bindirme.pdf_uret(tur, degerler)
        (klasor / f"{tur}_libreoffice.pdf").write_bytes(lo)
        (klasor / f"{tur}_bindirme.pdf").write_bytes(bd)
        a, b = resim(lo), resim(bd)
        yan = Image.new("RGB", (a.width + b.width, max(a.height, b.height)), "white")
        yan.paste(a, (0, 0))
        yan.paste(b, (a.width, 0))
        yan.save(klasor / f"{tur}_karsilastirma.png")
        print("yazıldı:", tur)


if __name__ == "__main__":
    calistir(Path(sys.argv[1] if len(sys.argv) > 1 else "/veri/bindirme_ornek"))
