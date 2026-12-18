"""Toplu işlem (taslak 7): EK-3 Excel listesi, imzalanacak EK-1'lerin tek PDF'i, imzalı taramanın
öğrencilere dağıtılması ve staj bürosunun SGK işareti.

Akış:
1. Başkan EK-3 Excel'ini indirir. Dosyadaki "Onaylandı" başvurular "Büroda" olur (18 Aralık kararı).
   Staj bürosu da aynı listeyi indirebilir; onun indirmesi durumu değiştirmez.
2. Başkan imzalanacak EK-1'leri tek PDF olarak indirir. Sıra Excel'deki sırayla aynıdır (öğrenci
   numarasına göre). Her yazdırma işlem kaydına sırayla ve her formun sayfa sayısıyla yazılır.
3. Başkan imzaladığı formları aynı sırayla tek PDF olarak tarar ve yükler. Sistem son yazdırmadaki
   sayfa sayılarına göre böler; toplam sayfa tutmazsa hiçbirini dağıtmaz. Tutarsa önce dağılımı
   gösterir, başkan "Öğrencilere dağıt" deyince her öğrencinin başvurusuna imzalı EK-1 eklenir.
4. Staj bürosu SGK girişini yaptığı başvuruyu işaretler: "Büroda" -> "Stajda".
"""

from __future__ import annotations

import io
from copy import copy
from dataclasses import dataclass
from pathlib import Path

from openpyxl import load_workbook
from PIL import Image
from pypdf import PdfReader, PdfWriter
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import belge_dosyasi, saat
from app.basvuru_islemleri import (
    EK3_ISLETME, EK3_OGRENCI, IsKuraliHatasi, durum_degistir, durum_hesapla, ek3_olustur, gecerli_belgeler, gecerli_onay,
    islem_yaz,
)
from app.ek1_bicim import eh_coz, tarih_bicimi_coz
from app.gecerli import gun_sayisi_coz
from app.modeller import Basvuru, BasvuruDurumu, Belge, IslemKaydi, Kullanici, OkumaDurumu
from app.yapilandirma import yapilandirma

# Hocanın imzaladığı ve öğrenciye dağıtılan EK-1 (belgeler.tur en çok 10 karakter)
IMZALI_EK1 = "EK-1-imza"
LISTEDEKI_DURUMLAR = (BasvuruDurumu.onaylandi.value, BasvuruDurumu.buroda.value)
BURO_DURUMLARI = LISTEDEKI_DURUMLAR + (BasvuruDurumu.stajda.value,)
EK3_ILK_SATIR = 3                   # şablonda 1. satır bölüm başlıkları, 2. satır sütun adları
EXCEL_TURU = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _ogrenci_sirasi(b: Basvuru) -> tuple:
    return (b.ogrenci.ogrenci_no or "", b.ogrenci.ad_soyad or "", b.id)


def liste(db: Session, donem_id: int, durumlar=LISTEDEKI_DURUMLAR) -> list[Basvuru]:
    """Toplu işlemdeki başvurular, öğrenci numarasına göre sıralı (Excel ve PDF aynı sırada)."""
    basvurular = db.scalars(select(Basvuru).where(
        Basvuru.donem_id == donem_id, Basvuru.durum.in_(durumlar),
    )).all()
    return sorted(basvurular, key=_ogrenci_sirasi)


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


# --- 2. yazdırma PDF'i ---------------------------------------------------------------


def _pdf_sayfalari(belge: Belge) -> PdfReader:
    yol = belge_dosyasi.yol(belge.dosya_adi)
    if belge.mime_turu == "application/pdf":
        return PdfReader(yol)
    # Fotoğraf (JPG, PNG): tek sayfalık PDF'e çevrilir
    tampon = io.BytesIO()
    with Image.open(yol) as resim:
        resim.convert("RGB").save(tampon, "PDF", resolution=150)
    tampon.seek(0)
    return PdfReader(tampon)


def imzalanacaklar(db: Session, donem_id: int) -> list[Basvuru]:
    """Listede olup imzalı EK-1'i henüz dağıtılmamış başvurular."""
    return [b for b in liste(db, donem_id) if imzali_ek1(b) is None and "EK-1" in gecerli_belgeler(b)]


def yazdirma_pdf(db: Session, donem_id: int, kullanici: Kullanici) -> tuple[bytes, int]:
    """İmzalanacak EK-1'leri sırayla tek PDF yapar; sırayı ve sayfa sayılarını kaydeder."""
    basvurular = imzalanacaklar(db, donem_id)
    if not basvurular:
        raise IsKuraliHatasi(409, "İmzalanacak EK-1 yok: onaylanan bütün başvuruların imzalı formu dağıtıldı.")
    yazici = PdfWriter()
    sira = []
    for b in basvurular:
        belge = gecerli_belgeler(b)["EK-1"]
        okuyucu = _pdf_sayfalari(belge)
        for s in okuyucu.pages:
            yazici.add_page(s)
        sira.append({"basvuru_id": b.id, "belge_id": belge.id, "sayfa": len(okuyucu.pages)})
        islem_yaz(db, "belge_acildi", kullanici_id=kullanici.id, basvuru_id=b.id, belge_id=belge.id,
                  neden="İmzalamak için toplu yazdırma PDF'ine eklendi.")
    islem_yaz(db, "ek1_yazdirma", kullanici_id=kullanici.id, yeni=str(len(sira)),
              ayrinti={"donem_id": donem_id, "sira": sira})
    cikti = io.BytesIO()
    yazici.write(cikti)
    return cikti.getvalue(), sum(s["sayfa"] for s in sira)


def son_yazdirma(db: Session, donem_id: int) -> IslemKaydi | None:
    kayitlar = db.scalars(select(IslemKaydi).where(IslemKaydi.islem == "ek1_yazdirma")
                          .order_by(IslemKaydi.id.desc())).all()
    return next((k for k in kayitlar if (k.ayrinti or {}).get("donem_id") == donem_id), None)


# --- 3. imzalı taramayı bölme ve dağıtma ------------------------------------------------------


@dataclass
class Dagilim:
    kayit_id: int
    satirlar: list[dict]
    toplam_sayfa: int


def _dagilim_satirlari(db: Session, sira: list[dict]) -> list[dict]:
    satirlar, ilk = [], 1
    for s in sira:
        b = db.get(Basvuru, s["basvuru_id"])
        son = ilk + s["sayfa"] - 1
        satirlar.append({
            "basvuru_id": b.id, "ad_soyad": b.ogrenci.ad_soyad, "ogrenci_no": b.ogrenci.ogrenci_no,
            "ilk_sayfa": ilk, "son_sayfa": son,
        })
        ilk = son + 1
    return satirlar


def tarama_yukle(db: Session, donem_id: int, icerik: bytes, kullanici: Kullanici) -> Dagilim:
    """Taramayı saklar ve son yazdırmaya göre dağılımı hazırlar; henüz dağıtmaz."""
    yazdirma = son_yazdirma(db, donem_id)
    if yazdirma is None:
        raise IsKuraliHatasi(409, "Önce imzalanacak EK-1'leri indir; tarama o dosyadaki sıraya göre bölünür.")
    mime, uzanti = belge_dosyasi.tur_bul(icerik)
    if mime != "application/pdf":
        raise IsKuraliHatasi(415, "İmzalı formları tek bir PDF olarak tarayıp yükle.")
    try:
        sayfa_sayisi = len(PdfReader(io.BytesIO(icerik)).pages)
    except Exception:
        raise IsKuraliHatasi(422, "PDF açılamadı; dosyayı yeniden tarayıp yükle.") from None
    sira = yazdirma.ayrinti["sira"]
    beklenen = sum(s["sayfa"] for s in sira)
    if sayfa_sayisi != beklenen:
        islem_yaz(db, "imzali_tarama_reddedildi", kullanici_id=kullanici.id,
                  neden=f"Sayfa sayısı tutmadı: taramada {sayfa_sayisi}, beklenen {beklenen}.")
        raise IsKuraliHatasi(422, (
            f"Taramada {sayfa_sayisi} sayfa var, yazdırılan dosyada {beklenen} sayfa vardı. Hiçbir form "
            "dağıtılmadı. Bütün sayfaları aynı sırayla tarayıp yeniden yükle."
        ), {"taramadaki": sayfa_sayisi, "beklenen": beklenen})
    dosya_adi = belge_dosyasi.kaydet(icerik, uzanti)
    kayit = IslemKaydi(
        kullanici_id=kullanici.id, islem="imzali_tarama_yuklendi", yeni=str(sayfa_sayisi),
        ayrinti={"donem_id": donem_id, "dosya": dosya_adi, "yazdirma_id": yazdirma.id, "dagitildi": False,
                 "ozet": belge_dosyasi.ozet(icerik)},
        zaman=saat.simdi(),
    )
    db.add(kayit)
    db.flush()
    return Dagilim(kayit.id, _dagilim_satirlari(db, sira), sayfa_sayisi)


def dagit(db: Session, kayit_id: int, kullanici: Kullanici) -> list[Belge]:
    """Yüklenen taramayı böler, her başvuruya imzalı EK-1 olarak ekler."""
    kayit = db.get(IslemKaydi, kayit_id)
    if kayit is None or kayit.islem != "imzali_tarama_yuklendi":
        raise IsKuraliHatasi(404, "Yüklenen tarama bulunamadı.")
    ayrinti = dict(kayit.ayrinti)
    if ayrinti.get("dagitildi"):
        raise IsKuraliHatasi(409, "Bu tarama zaten dağıtıldı.")
    yazdirma = db.get(IslemKaydi, ayrinti["yazdirma_id"])
    if son_yazdirma(db, ayrinti["donem_id"]).id != yazdirma.id:
        raise IsKuraliHatasi(409, "Bu taramadan sonra formlar yeniden yazdırıldı; yeni dosyayı tarayıp yükle.")
    okuyucu = PdfReader(belge_dosyasi.yol(ayrinti["dosya"]))
    belgeler, ilk = [], 0
    for s in yazdirma.ayrinti["sira"]:
        b = db.get(Basvuru, s["basvuru_id"])
        yazici = PdfWriter()
        for sayfa in okuyucu.pages[ilk: ilk + s["sayfa"]]:
            yazici.add_page(sayfa)
        ilk += s["sayfa"]
        tampon = io.BytesIO()
        yazici.write(tampon)
        icerik = tampon.getvalue()
        belge = Belge(
            basvuru_id=b.id, tur=IMZALI_EK1, dosya_adi=belge_dosyasi.kaydet(icerik, ".pdf"),
            ozgun_ad="EK-1 (komisyon imzalı).pdf", ozet=belge_dosyasi.ozet(icerik), mime_turu="application/pdf",
            boyut=len(icerik), yukleyen_id=kullanici.id, yukleme=saat.simdi(), yukleme_gunu=saat.bugun(),
            # Okunmaz: imzalı EK-1 yalnızca öğrenciye verilir; okuma kuyruğuna girmesin diye "okundu"
            okuma_durumu=OkumaDurumu.okundu.value,
        )
        db.add(belge)
        db.flush()
        islem_yaz(db, "imzali_ek1_dagitildi", kullanici_id=kullanici.id, basvuru_id=b.id, belge_id=belge.id,
                  neden=f"Toplu taramanın {ilk - s['sayfa'] + 1}-{ilk}. sayfaları.")
        belgeler.append(belge)
    ayrinti["dagitildi"] = True
    kayit.ayrinti = ayrinti
    db.flush()
    return belgeler


# --- 4. SGK ---------------------------------------------------------------------------


def sgk_isaretle(db: Session, basvuru: Basvuru, kullanici: Kullanici) -> None:
    if basvuru.durum != BasvuruDurumu.buroda.value:
        if basvuru.durum == BasvuruDurumu.onaylandi.value:
            raise IsKuraliHatasi(409, "Bu başvuru henüz büroya iletilmedi; önce komisyon başkanı EK-3 listesini indirmeli.")
        raise IsKuraliHatasi(409, "Yalnızca \"Büroda\" durumundaki başvuruya SGK girişi işaretlenir.")
    durum_degistir(db, basvuru, BasvuruDurumu.stajda, kullanici.id, "SGK girişi yapıldı.")
    islem_yaz(db, "sgk_girisi", kullanici_id=kullanici.id, basvuru_id=basvuru.id, neden="SGK girişi yapıldı.")
