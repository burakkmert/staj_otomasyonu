"""PDF'nin iç yapısı: imza ya da kaşe resim olarak mı yapıştırılmış? (EK-1 madde 19, 20, 22)

Kod iki şeye bakar ("Resim olarak yapıştırılmamış" tanımının PDF'le ilgili iki koşulu):
- PDF içinde sayfanın küçük bir parçasını kaplayan ayrı bir resim var mı,
- aynı resim (birebir aynı bayt, SHA-256 özeti) başka öğrencinin belgesinde de var mı.

Taranmış belgede bütün sayfa tek resimdir; sayfanın yarısından fazlasını kaplayan resim
"sayfa taraması" sayılır ve yapıştırılmış resim olarak alınmaz. Hangi resmin hangi imza ya da
kaşe olduğunu kod bilemez; bunu model söyler (düz zemin, keskin kenar), emin olunamazsa
karar hocaya düşer.
"""

import hashlib
import io
import logging

from pypdf import PdfReader

gunluk = logging.getLogger(__name__)

# Sayfanın bu oranından fazlasını kaplayan resim taramadır.
TARAMA_ORANI = 0.5


def _yerlesimler(sayfa) -> dict[str, float]:
    """Sayfaya doğrudan konan resimlerin adı -> sayfada kapladığı alan oranı."""
    genislik, yukseklik = float(sayfa.mediabox.width), float(sayfa.mediabox.height)
    oranlar: dict[str, float] = {}

    def ziyaret(op, args, cm, tm):
        if op == b"Do" and args:
            alan = abs(cm[0] * cm[3] - cm[1] * cm[2])
            ad = str(args[0])
            oranlar[ad] = max(oranlar.get(ad, 0.0), alan / (genislik * yukseklik))

    sayfa.extract_text(visitor_operand_before=ziyaret)
    return oranlar


def resimleri_bul(icerik: bytes) -> list[dict] | None:
    """PDF'deki yapıştırılmış resim adayları: [{"sayfa", "ozet", "oran"}]. Okunamazsa None."""
    try:
        okuyucu = PdfReader(io.BytesIO(icerik))
        bulunan = []
        for no, sayfa in enumerate(okuyucu.pages, start=1):
            kaynaklar = sayfa.get("/Resources") or {}
            nesneler = kaynaklar.get("/XObject") or {}
            if not nesneler:
                continue
            oranlar = _yerlesimler(sayfa)
            for ad, nesne in nesneler.get_object().items():
                nesne = nesne.get_object()
                if nesne.get("/Subtype") != "/Image":
                    continue
                oran = oranlar.get(str(ad), 0.0)
                if oran > TARAMA_ORANI:
                    continue
                bulunan.append({
                    "sayfa": no,
                    "ozet": hashlib.sha256(nesne._data).hexdigest(),
                    "oran": round(oran, 4),
                })
        return bulunan
    except Exception:  # bozuk ya da şifreli PDF: incelenemedi
        gunluk.warning("PDF iç yapısı incelenemedi.")
        return None
