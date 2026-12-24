"""Geçmiş yılların soru-cevaplarının CSV ya da Excel'den içe aktarılması (hoca_kararlari 10. bölüm).

Dosyanın ilk satırı başlıktır; "Soru" ve "Cevap" sütunları aranır (büyük-küçük harf önemsiz). Başlık
bulunamazsa ilk iki sütun soru ve cevap sayılır. CSV'de ayraç virgül ya da noktalı virgül olabilir
(Excel'in Türkçe sürümü noktalı virgülle kaydeder). Boş satırlar, cevabı ya da sorusu boş satırlar ve
aynı sorusu zaten onaylı listede olan satırlar atlanır. İçe aktarılanlar onaylı cevap olur:
herkese açık listede görünür, benzer soru aramasında ve kaynakta kullanılır.
"""

import csv
import io
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import saat
from app.modeller import Kullanici, SohbetSorusu, SoruDurumu
from app.sohbet import parcalar
from app.sohbet.metin import kucuk_harf

EN_COK_SATIR = 2000
SORU_EN_UZUN = 2000
CEVAP_EN_UZUN = 5000
SABLON_SATIRLARI = [
    ("Soru", "Cevap"),
    ("Cumartesi günleri stajdan sayılır mı?",
     "İşyeri cumartesi çalışıyorsa sayılır. Bunu EK-1 formunda belirtmeniz gerekir."),
    ("Ücret alıyorsam hangi formu yüklemeliyim?", "EK-1 ile birlikte EK-2 ücret formunu da yüklemelisiniz."),
]


class IceAktarmaHatasi(Exception):
    """Dosya okunamadı. Mesaj kullanıcıya gösterilir."""


@dataclass
class Sonuc:
    eklenen: int = 0
    atlanan: int = 0
    notlar: list[str] = field(default_factory=list)


def sablon_csv() -> bytes:
    cikti = io.StringIO()
    yazici = csv.writer(cikti, delimiter=";")
    yazici.writerows(SABLON_SATIRLARI)
    return cikti.getvalue().encode("utf-8-sig")       # Excel Türkçe karakterleri doğru açsın


def _csv_satirlari(icerik: bytes) -> list[list[str]]:
    for kodlama in ("utf-8-sig", "cp1254"):
        try:
            metin = icerik.decode(kodlama)
            break
        except UnicodeDecodeError:
            continue
    else:
        raise IceAktarmaHatasi("Dosya okunamadı; UTF-8 olarak kaydedin.")
    ilk = metin.split("\n", 1)[0]
    ayrac = ";" if ilk.count(";") >= ilk.count(",") else ","
    return [list(r) for r in csv.reader(io.StringIO(metin), delimiter=ayrac)]


def _excel_satirlari(icerik: bytes) -> list[list[str]]:
    from openpyxl import load_workbook

    try:
        kitap = load_workbook(io.BytesIO(icerik), read_only=True, data_only=True)
    except Exception:
        raise IceAktarmaHatasi("Excel dosyası açılamadı.") from None
    sayfa = kitap.worksheets[0]
    return [["" if h is None else str(h) for h in satir] for satir in sayfa.iter_rows(values_only=True)]


def satirlari_oku(dosya_adi: str, icerik: bytes) -> list[tuple[str, str]]:
    ad = dosya_adi.lower()
    if ad.endswith(".xlsx"):
        satirlar = _excel_satirlari(icerik)
    elif ad.endswith(".csv") or ad.endswith(".txt"):
        satirlar = _csv_satirlari(icerik)
    else:
        raise IceAktarmaHatasi("Yalnızca .csv ya da .xlsx dosyası yüklenebilir.")
    satirlar = [r for r in satirlar if any((h or "").strip() for h in r)]
    if not satirlar:
        raise IceAktarmaHatasi("Dosyada satır yok.")
    baslik = [kucuk_harf((h or "").strip()) for h in satirlar[0]]
    if "soru" in baslik and "cevap" in baslik:
        si, ci = baslik.index("soru"), baslik.index("cevap")
        satirlar = satirlar[1:]
    else:
        si, ci = 0, 1
    if len(satirlar) > EN_COK_SATIR:
        raise IceAktarmaHatasi(f"Bir dosyada en çok {EN_COK_SATIR} satır olabilir.")
    return [((r[si] if si < len(r) else "") or "", (r[ci] if ci < len(r) else "") or "") for r in satirlar]


def _anahtar(soru: str) -> str:
    return " ".join(kucuk_harf(soru).split())


def ice_aktar(db: Session, dosya_adi: str, icerik: bytes, kullanici: Kullanici) -> Sonuc:
    sonuc = Sonuc()
    var_olanlar = {_anahtar(s) for s in db.scalars(select(SohbetSorusu.soru).where(
        SohbetSorusu.durum == SoruDurumu.komisyon_cevapladi.value))}
    for sira, (soru, cevap) in enumerate(satirlari_oku(dosya_adi, icerik), start=2):
        soru, cevap = " ".join(soru.split()), cevap.strip()
        if not soru or not cevap:
            sonuc.atlanan += 1
            sonuc.notlar.append(f"{sira}. satır: soru ya da cevap boş.")
            continue
        if len(soru) > SORU_EN_UZUN or len(cevap) > CEVAP_EN_UZUN:
            sonuc.atlanan += 1
            sonuc.notlar.append(f"{sira}. satır: soru ya da cevap çok uzun.")
            continue
        if _anahtar(soru) in var_olanlar:
            sonuc.atlanan += 1
            sonuc.notlar.append(f"{sira}. satır: bu soru listede zaten var.")
            continue
        kayit = SohbetSorusu(soru=soru, durum=SoruDurumu.komisyon_cevapladi.value, kaynaklar=[], hoca_cevabi=cevap,
                             cevaplayan_id=kullanici.id, cevap_zamani=saat.simdi(), kaynak_olsun=True,
                             ice_aktarildi=True)
        db.add(kayit)
        db.flush()
        parcalar.hoca_cevabini_guncelle(db, kayit)
        var_olanlar.add(_anahtar(soru))
        sonuc.eklenen += 1
    return sonuc
