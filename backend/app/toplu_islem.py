"""Toplu işlem (taslak 7): EK-3 Excel listesi, ıslak imzalı EK-1 teslim işareti ve staj bürosunun
SGK işareti.

Akış:
1. Komisyon (başkan ya da üye) EK-3 Excel'ini indirir (bölümün güncel EK-3 şablonu). Dosyadaki
   "Onaylandı" başvurular "Büroda" olur. Staj bürosu da aynı listeyi indirebilir; onun indirmesi
   durumu değiştirmez.
2. Komisyon, öğrencinin getirdiği ıslak imzalı EK-1'i teslim alınca işaretler. EK-1'leri toplu
   imzalayıp tarayıp dağıtma akışı 23 Aralık 2026'da kalktı; eski kayıtlardaki imzalı EK-1'ler
   (IMZALI_EK1) öğrenciye görünmeye devam eder.
3. Staj bürosu SGK girişini yaptığı başvuruyu işaretler: "Büroda" -> "Stajda".
"""

from __future__ import annotations

import io
from copy import copy
from pathlib import Path

from openpyxl import load_workbook
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import demo, saat
from app.basvuru_islemleri import (
    EK3_ISLETME, EK3_OGRENCI, IsKuraliHatasi, durum_degistir, durum_hesapla, ek3_olustur, gecerli_belgeler, gecerli_onay,
    islem_yaz,
)
from app.ek1_bicim import eh_coz, tarih_bicimi_coz
from app.gecerli import gun_sayisi_coz
from app.modeller import Basvuru, BasvuruDurumu, Belge, Kullanici
from app.yapilandirma import yapilandirma

# Hocanın imzaladığı ve öğrenciye dağıtılan EK-1 (belgeler.tur en çok 10 karakter)
IMZALI_EK1 = "EK-1-imza"
LISTEDEKI_DURUMLAR = (BasvuruDurumu.onaylandi.value, BasvuruDurumu.buroda.value)
BURO_DURUMLARI = LISTEDEKI_DURUMLAR + (BasvuruDurumu.stajda.value,)
EK3_ILK_SATIR = 3                   # şablonda 1. satır bölüm başlıkları, 2. satır sütun adları
EXCEL_TURU = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _ogrenci_sirasi(b: Basvuru) -> tuple:
    return (b.ogrenci.ogrenci_no or "", b.ogrenci.ad_soyad or "", b.id)


def liste(db: Session, donem_id: int, durumlar=LISTEDEKI_DURUMLAR,
          isteyen: Kullanici | None = None) -> list[Basvuru]:
    """Toplu işlemdeki başvurular, öğrenci numarasına göre sıralı (Excel ve PDF aynı sırada)."""
    basvurular = db.scalars(select(Basvuru).where(
        Basvuru.donem_id == donem_id, Basvuru.durum.in_(durumlar),
    )).all()
    # Demo kayıtları yalnız demo hesabının listesinde; gerçek listeye karışmaz
    return sorted((b for b in basvurular if demo.ayni_dunya(isteyen, b.ogrenci)), key=_ogrenci_sirasi)


def imzali_ek1(basvuru: Basvuru) -> Belge | None:
    return gecerli_belgeler(basvuru).get(IMZALI_EK1)


# --- 1. EK-3 Excel ------------------------------------------------------------------


def _tarih(deger: str | None) -> str | None:
    gun = tarih_bicimi_coz(deger)
    return gun.strftime("%d.%m.%Y") if gun else deger


def _hucre_degeri(alan: str, deger: str | None):
    if deger is None:
        return None
    if alan in ("staj_baslama", "staj_bitis", "dogum_tarihi"):
        return _tarih(deger)
    if alan == "cumartesi":
        eh = eh_coz(deger)
        return {True: "Dahil", False: "Değil"}.get(eh, deger)
    if alan == "gun_sayisi":
        return gun_sayisi_coz(deger) or deger
    return deger


ALAN_ADLARI = {s[0]: s[3] for s in EK3_OGRENCI + EK3_ISLETME}


def _ek3_degerleri(db: Session, basvuru: Basvuru) -> list[list]:
    """Öğrencinin onayladığı EK-3; onay yoksa (eski kayıt) belgelerden hesaplanır."""
    onay = gecerli_onay(db, basvuru)
    if onay is not None:
        return onay.bilgiler
    ek3 = ek3_olustur(durum_hesapla(db, basvuru))
    return [[h["sutun"], h["deger"]] for h in ek3["ogrenci_bilgileri"] + ek3["isletme_bilgileri"]]


def ek3_excel(db: Session, basvurular: list[Basvuru]) -> bytes:
    """Fakültenin EK-3 şablonunu (bos_formlar/EK-3.xlsx) doldurur. TC ve IBAN tam yazılır:
    dosya staj bürosuna SGK girişi için gider."""
    sablon = Path(yapilandirma().bos_formlar_klasoru) / "EK-3.xlsx"
    if not sablon.is_file():
        raise IsKuraliHatasi(500, "EK-3 şablonu (bos_formlar/EK-3.xlsx) bulunamadı.")
    kitap = load_workbook(sablon)
    sayfa = kitap.worksheets[0]
    bicimler = {h.column_letter: (copy(h._style), h.number_format) for h in sayfa[EK3_ILK_SATIR]}
    for sira, basvuru in enumerate(basvurular, start=1):
        satir = EK3_ILK_SATIR + sira - 1
        degerler = {"A": sira}
        for sutun, deger in _ek3_degerleri(db, basvuru):
            degerler[sutun] = _hucre_degeri(ALAN_ADLARI.get(sutun, ""), deger)
        for sutun, (stil, bicim) in bicimler.items():
            hucre = sayfa[f"{sutun}{satir}"]
            hucre._style = copy(stil)
            hucre.number_format = bicim
            hucre.value = degerler.get(sutun)
    cikti = io.BytesIO()
    kitap.save(cikti)
    return cikti.getvalue()


def ek3_indirildi(db: Session, basvurular: list[Basvuru], kullanici: Kullanici) -> int:
    """Başkan indirince "Onaylandı" olanlar "Büroda" olur. Kaç başvurunun değiştiğini döndürür."""
    degisen = 0
    for b in basvurular:
        if b.durum == BasvuruDurumu.onaylandi.value:
            durum_degistir(db, b, BasvuruDurumu.buroda, kullanici.id,
                           "EK-3 Excel listesi indirildi; staj bürosuna iletildi.")
            degisen += 1
    islem_yaz(db, "ek3_excel_indirildi", kullanici_id=kullanici.id, yeni=str(len(basvurular)),
              ayrinti={"basvurular": [b.id for b in basvurular]})
    return degisen


# --- 2. ıslak imzalı EK-1 (23 Aralık 2026) ---------------------------------------------------------


def islak_ek1_isaretle(db: Session, basvuru: Basvuru, kullanici: Kullanici, teslim: bool) -> None:
    """Komisyon, öğrencinin ıslak imzalı EK-1'ini teslim aldığını işaretler (ya da işareti kaldırır).
    EK-1'leri toplu imzalayıp tarayıp dağıtma akışının yerine geçer."""
    if basvuru.durum not in BURO_DURUMLARI:
        raise IsKuraliHatasi(409, "Islak imzalı EK-1 yalnızca onaylanmış başvuruda işaretlenir.")
    if teslim == (basvuru.islak_ek1_teslim is not None):
        raise IsKuraliHatasi(409, "Islak imzalı EK-1 zaten teslim alındı." if teslim
                             else "Islak imzalı EK-1 işareti zaten yok.")
    basvuru.islak_ek1_teslim = saat.simdi() if teslim else None
    basvuru.islak_ek1_alan_id = kullanici.id if teslim else None
    islem_yaz(db, "islak_ek1", kullanici_id=kullanici.id, basvuru_id=basvuru.id,
              yeni="teslim" if teslim else "kaldirildi",
              neden="Islak imzalı EK-1 teslim alındı." if teslim else "Islak imzalı EK-1 işareti kaldırıldı.")


# --- 3. SGK ---------------------------------------------------------------------------


def sgk_isaretle(db: Session, basvuru: Basvuru, kullanici: Kullanici) -> None:
    if basvuru.durum != BasvuruDurumu.buroda.value:
        if basvuru.durum == BasvuruDurumu.onaylandi.value:
            raise IsKuraliHatasi(409, "Bu başvuru henüz büroya iletilmedi; önce komisyon başkanı EK-3 listesini indirmeli.")
        raise IsKuraliHatasi(409, "Yalnızca \"Büroda\" durumundaki başvuruya SGK girişi işaretlenir.")
    durum_degistir(db, basvuru, BasvuruDurumu.stajda, kullanici.id, "SGK girişi yapıldı.")
    islem_yaz(db, "sgk_girisi", kullanici_id=kullanici.id, basvuru_id=basvuru.id, neden="SGK girişi yapıldı.")
