"""Sayfa resmine imza, kaşe ve elle yazılmış yazı çizer; taranmış ve fotoğraf çekilmiş görünüm verir.

Çizimler ayrı resim olarak eklenmez, sayfanın kendisine mürekkep gibi işlenir: altındaki yazı ve
çizgiler görünür kalır (gerçek ıslak imzada olduğu gibi). Rastgelelik isimden gelir; aynı isim hep
aynı imzayı atar, araç yeniden çalışınca aynı dosya çıkar.
"""

import hashlib
import math
import random

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

MUREKKEP = (28, 52, 140)
KASE_RENGI = (62, 76, 170)
DUZ = "/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf"
KALIN = "/usr/share/fonts/truetype/liberation2/LiberationSans-Bold.ttf"
EL_YAZISI = "/usr/share/fonts/truetype/breip/Breip.ttf"


def _rastgele(metin: str) -> random.Random:
    return random.Random(int(hashlib.sha256(metin.encode()).hexdigest()[:12], 16))


def _isle(sayfa: Image.Image, maske: Image.Image, renk, yer: tuple[int, int]) -> None:
    """Maskeyi (0-255 mürekkep yoğunluğu) sayfaya çarparak işler: koyu yazı altta görünür kalır."""
    x, y = int(yer[0]), int(yer[1])
    kutu = (x, y, x + maske.width, y + maske.height)
    alan = sayfa.crop(kutu)
    renkli = ImageChops.multiply(alan, Image.new("RGB", alan.size, renk))
    sayfa.paste(Image.composite(renkli, alan, maske), kutu[:2])


def _lekeli(maske: Image.Image, tohum: int, en_az: float) -> Image.Image:
    """Mürekkebin yer yer açılıp koyulaşması."""
    r = np.random.default_rng(tohum)
    kucuk = r.uniform(en_az, 1.0, (max(2, maske.height // 14), max(2, maske.width // 14)))
    doku = Image.fromarray((kucuk * 255).astype("uint8")).resize(maske.size, Image.BICUBIC)
    return ImageChops.multiply(maske, doku)


def _ara(dizi: list[float], sira: int, pay: float) -> float:
    """İki ilmek arasında yumuşak geçiş."""
    return dizi[sira] * (1 - pay) + dizi[sira + 1] * pay


def imza(sayfa: Image.Image, ad: str, yer: tuple[float, float], genislik: int) -> None:
    """Adın harf sayısına göre ilmekli, kalınlığı değişen bir kalem çizgisi."""
    r = _rastgele(ad)
    yukseklik = int(genislik * 0.42)
    maske = Image.new("L", (genislik + 40, yukseklik + 40), 0)
    ciz = ImageDraw.Draw(maske)
    ilmek = r.randint(3, 5)
    boy = [r.uniform(0.25, 1.0) if i else 1.0 for i in range(ilmek)]     # her ilmeğin yüksekliği
    en = [r.uniform(-0.05, 0.11) for _ in range(ilmek)]                  # genişliği; eksi: ters yöne dönük
    taban = [r.uniform(-0.22, 0.22) for _ in range(ilmek)]
    faz, egim = r.uniform(0, 1.5), r.uniform(0.15, 0.4)
    tur, kayma = r.uniform(0.9, 1.25), r.uniform(-0.12, 0.12)
    nokta = []
    adim = 420
    for i in range(adim):
        t = i / adim
        konum = t * (ilmek - 1)
        sira, pay = min(int(konum), ilmek - 2), 0.5 - 0.5 * math.cos(math.pi * (konum % 1))
        sonum = 1 - 0.45 * t
        aci = faz + 2 * math.pi * ilmek * tur * t
        yy = math.sin(aci) * _ara(boy, sira, pay) * sonum + _ara(taban, sira, pay)
        xx = t * 0.78 + 0.10 + _ara(en, sira, pay) * math.cos(aci) + egim * 0.12 * yy
        nokta.append((20 + xx * genislik, 20 + yukseklik * (0.5 - 0.42 * yy + kayma * t)))
    # Son çizgi: geriye doğru alt çizgi ya da ileri uzanan kuyruk
    bx, by = nokta[-1]
    yon = -1 if r.random() < 0.5 else 1
    for i in range(1, 90):
        t = i / 90
        nokta.append((min(bx + yon * t * genislik * (0.7 if yon < 0 else 0.16), genislik + 25),
                      by + yukseklik * (0.30 * math.sin(t * 2.2) if yon < 0 else -0.25 * t)))
    onceki = nokta[0]
    for i, n in enumerate(nokta[1:]):
        hiz = math.dist(onceki, n)
        kalinlik = max(2.4, 6.2 - hiz * 0.28 + 1.2 * math.sin(i / 23))
        ciz.line([onceki, n], fill=245, width=round(kalinlik))
        yari = kalinlik / 2
        ciz.ellipse([n[0] - yari, n[1] - yari, n[0] + yari, n[1] + yari], fill=245)
        onceki = n
    maske = maske.filter(ImageFilter.GaussianBlur(0.9))
    _isle(sayfa, _lekeli(maske, r.randint(0, 9999), 0.72), MUREKKEP, (yer[0] - 20, yer[1] - 20))


def kase(sayfa: Image.Image, firma: str, bilgi: dict, yer: tuple[float, float], genislik: int, yukseklik: int) -> None:
    r = _rastgele(firma + str(yer))
    maske = Image.new("L", (genislik, yukseklik), 0)
    ciz = ImageDraw.Draw(maske)
    ciz.rectangle([3, 3, genislik - 4, yukseklik - 4], outline=235, width=5)
    satirlar = [(firma, KALIN, 0.185), (bilgi["adres"], DUZ, 0.145), (f"Tel: {bilgi['telefon']}", DUZ, 0.145),
                (f"{bilgi['vergi_dairesi']} V.D. {bilgi['vergi_no']}", DUZ, 0.145)]
    y = yukseklik * 0.09
    for metin, yazi, oran in satirlar:
        punto = int(yukseklik * oran)
        tip = ImageFont.truetype(yazi, punto)
        while tip.getlength(metin) > genislik * 0.92:
            punto -= 1
            tip = ImageFont.truetype(yazi, punto)
        ciz.text(((genislik - tip.getlength(metin)) / 2, y), metin, fill=240, font=tip)
        y += yukseklik * 0.22
    maske = _lekeli(maske, r.randint(0, 9999), 0.55)
    maske = maske.rotate(r.uniform(-2.6, 2.6), resample=Image.BICUBIC, expand=True).filter(ImageFilter.GaussianBlur(0.8))
    _isle(sayfa, maske, KASE_RENGI, yer)


def kalemle_yaz(sayfa: Image.Image, metin: str, yer: tuple[float, float], punto: int, el_yazisi: bool = False) -> None:
    """Kalemle yazılmış yazı. el_yazisi: el yazısı biçimli harfler, hafif eğik."""
    tip = ImageFont.truetype(EL_YAZISI if el_yazisi else DUZ, punto)
    maske = Image.new("L", (int(tip.getlength(metin)) + 40, int(punto * 1.8)), 0)
    ImageDraw.Draw(maske).text((15, punto * 0.25), metin, fill=245, font=tip, stroke_width=1 if el_yazisi else 0,
                               stroke_fill=245)
    if el_yazisi:
        maske = _lekeli(maske.rotate(1.8, resample=Image.BICUBIC), 7, 0.75).filter(ImageFilter.GaussianBlur(0.8))
    _isle(sayfa, maske, MUREKKEP, (yer[0] - 15, yer[1] - punto * 0.25))


def taranmis(sayfa: Image.Image, ad: str, boyut: tuple[int, int]) -> Image.Image:
    """Tarayıcıdan çıkmış görünüm: çok hafif eğiklik ve kâğıt dokusu."""
    r = _rastgele("tarama" + ad)
    sayfa = sayfa.rotate(r.uniform(-0.25, 0.25), resample=Image.BICUBIC, fillcolor="white").resize(boyut, Image.LANCZOS)
    doku = np.random.default_rng(r.randint(0, 99999)).normal(0, 1.6, (boyut[1], boyut[0], 1))
    return Image.fromarray(np.clip(np.asarray(sayfa, dtype=float) * 0.995 + doku, 0, 255).astype("uint8"))


def _donusum(kaynak, hedef):
    """PIL'in perspektif katsayıları: hedefteki dört köşe kaynaktaki dört köşeye gider."""
    m = []
    for (x, y), (u, v) in zip(hedef, kaynak):
        m += [[x, y, 1, 0, 0, 0, -u * x, -u * y], [0, 0, 0, x, y, 1, -v * x, -v * y]]
    return np.linalg.solve(np.array(m, dtype=float), np.array(kaynak, dtype=float).reshape(8))


def bulanik_fotograf(sayfa: Image.Image) -> Image.Image:
    """Telefonla, titreyerek ve yandan çekilmiş fotoğraf: yazılar seçilemez."""
    g, y = 1182, 1670
    kagit = sayfa.resize((g, y), Image.LANCZOS)
    kose = [(76, 60), (1148, 24), (1090, 1616), (34, 1576)]
    kat = _donusum([(0, 0), (g, 0), (g, y), (0, y)], kose)
    yx, yy = np.mgrid[0:y, 0:g]
    masa = np.stack([100 - 30 * yx / y, 84 - 28 * yx / y, 70 - 24 * yx / y], axis=-1)
    foto = Image.fromarray(masa.astype("uint8"))
    ortu = Image.new("L", (g, y), 255).transform((g, y), Image.PERSPECTIVE, kat, Image.BICUBIC, fillcolor=0)
    foto.paste(kagit.transform((g, y), Image.PERSPECTIVE, kat, Image.BICUBIC), (0, 0), ortu)
    isik = 1.0 - 0.34 * (yy / g) * 0.6 - 0.22 * (yx / y)
    foto = Image.fromarray(np.clip(np.asarray(foto) * isik[..., None], 0, 255).astype("uint8"))
    return foto.filter(ImageFilter.GaussianBlur(6.5)).resize((591, 835), Image.LANCZOS)
