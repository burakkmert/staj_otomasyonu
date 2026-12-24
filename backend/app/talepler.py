"""İptal ve tarih değişikliği talepleri (23 Aralık 2026, güncel_ayarlar 6. bölüm).

Onaylanıp büroya gitmiş başvuruda (Onaylandı, Büroda, Stajda) öğrenci sebep yazarak iptal ya da
tarih değişikliği ister; kararı komisyon (başkan ya da üye) verir. Bir başvuruda aynı anda tek
bekleyen talep olur. Her talep ve karar işlem kaydına yazılır.

- Tarih değişikliği kabul edilince yeni günler kurallara göre yeniden hesaplanır, başvuru "Onaylandı"ya
  döner (büro SGK girişini yeni tarihlerle yapar).
- İptal kabul edilince başvuru "İptal" olur.
"""

from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import saat
from app.basvuru_islemleri import (
    DURUM_METINLERI, IsKuraliHatasi, durum_degistir, gunleri_hesapla, islem_yaz, yaz_donemi,
)
from app.modeller import Basvuru, BasvuruDurumu, Kullanici, Talep

TALEP_DURUMLARI = {BasvuruDurumu.onaylandi, BasvuruDurumu.buroda, BasvuruDurumu.stajda}
TURLER = {"iptal": "İptal", "tarih": "Tarih değişikliği"}
DURUMLAR = {"bekliyor": "Komisyonun kararı bekleniyor", "kabul": "Kabul edildi", "ret": "Reddedildi"}


def talep_edilebilir_mi(basvuru: Basvuru) -> bool:
    return BasvuruDurumu(basvuru.durum) in TALEP_DURUMLARI


def bekleyen(db: Session, basvuru: Basvuru) -> Talep | None:
    return db.scalar(select(Talep).where(Talep.basvuru_id == basvuru.id, Talep.durum == "bekliyor"))


def liste(db: Session, basvuru: Basvuru) -> list[Talep]:
    return list(db.scalars(select(Talep).where(Talep.basvuru_id == basvuru.id).order_by(Talep.id)))


def bilgi(db: Session, talep: Talep) -> dict:
    veren = db.get(Kullanici, talep.karar_veren_id) if talep.karar_veren_id else None
    return {
        "id": talep.id, "tur": talep.tur, "tur_metni": TURLER[talep.tur], "sebep": talep.sebep,
        "yeni_baslangic": talep.yeni_baslangic, "yeni_cumartesi": talep.yeni_cumartesi,
        "durum": talep.durum, "durum_metni": DURUMLAR[talep.durum], "olusturma": talep.olusturma,
        "karar_zamani": talep.karar_zamani, "karar_notu": talep.karar_notu,
        "karar_veren": None if veren is None else (veren.ad_soyad or veren.eposta),
    }


def olustur(db: Session, basvuru: Basvuru, ogrenci: Kullanici, tur: str, sebep: str,
            yeni_baslangic: date | None = None, yeni_cumartesi: bool | None = None) -> Talep:
    if tur not in TURLER:
        raise IsKuraliHatasi(422, "Talep türü iptal ya da tarih olmalı.")
    if not talep_edilebilir_mi(basvuru):
        raise IsKuraliHatasi(409, f"Başvurun \"{DURUM_METINLERI[basvuru.durum]}\" durumunda; iptal ve tarih "
                                  "değişikliği yalnızca onaylanmış başvuruda istenir.")
    sebep = (sebep or "").strip()
    if not sebep:
        raise IsKuraliHatasi(422, "Sebebini yazman gerekiyor; kararı komisyon verir.")
    if bekleyen(db, basvuru) is not None:
        raise IsKuraliHatasi(409, "Bekleyen bir talebiniz var; komisyon karar verince yenisini açabilirsiniz.")
    if tur == "tarih":
        if yeni_baslangic is None:
            raise IsKuraliHatasi(422, "Yeni başlangıç gününü seçin.")
        cumartesi = basvuru.cumartesi if yeni_cumartesi is None else yeni_cumartesi
        # Yeni gün kurallara uymalı (hafta sonu, tatil, bütünleme); bitişi kod hesaplar
        gunleri_hesapla(db, yaz_donemi(db, yeni_baslangic.year), yeni_baslangic, cumartesi)
        yeni_cumartesi = cumartesi
    else:
        yeni_baslangic, yeni_cumartesi = None, None
    talep = Talep(basvuru_id=basvuru.id, ogrenci_id=ogrenci.id, tur=tur, sebep=sebep[:1000],
                  yeni_baslangic=yeni_baslangic, yeni_cumartesi=yeni_cumartesi, durum="bekliyor")
    db.add(talep)
    db.flush()
    islem_yaz(db, "talep", kullanici_id=ogrenci.id, basvuru_id=basvuru.id, yeni=tur,
              neden=f"{TURLER[tur]} talebi: {sebep}",
              ayrinti={"talep_id": talep.id, "yeni_baslangic": yeni_baslangic and yeni_baslangic.isoformat()})
    return talep


def karar_ver(db: Session, talep: Talep, kullanici: Kullanici, kabul: bool, notu: str | None) -> Talep:
    if talep.durum != "bekliyor":
        raise IsKuraliHatasi(409, "Bu talebe zaten karar verildi.")
    basvuru = db.get(Basvuru, talep.basvuru_id)
    notu = (notu or "").strip() or None
    if not kabul and not notu:
        raise IsKuraliHatasi(422, "Reddederken gerekçe yazmalısınız; öğrenci bunu görecek.")
    if kabul and not talep_edilebilir_mi(basvuru):
        raise IsKuraliHatasi(409, f"Başvuru \"{DURUM_METINLERI[basvuru.durum]}\" durumunda; talep uygulanamaz.")
    talep.durum = "kabul" if kabul else "ret"
    talep.karar_veren_id, talep.karar_zamani, talep.karar_notu = kullanici.id, saat.simdi(), notu
    neden = f"{TURLER[talep.tur]} talebi {'kabul edildi' if kabul else 'reddedildi'}." + (f" Not: {notu}" if notu else "")
    islem_yaz(db, "talep_karari", kullanici_id=kullanici.id, basvuru_id=basvuru.id, eski="bekliyor",
              yeni=talep.durum, neden=neden, ayrinti={"talep_id": talep.id, "tur": talep.tur})
    if kabul and talep.tur == "iptal":
        durum_degistir(db, basvuru, BasvuruDurumu.iptal, kullanici.id, neden)
    elif kabul:
        donem = yaz_donemi(db, talep.yeni_baslangic.year)
        bitis, _ = gunleri_hesapla(db, donem, talep.yeni_baslangic, bool(talep.yeni_cumartesi))
        eski = f"{basvuru.baslangic.isoformat()} {basvuru.bitis.isoformat()} cmt:{basvuru.cumartesi}"
        basvuru.donem_id = donem.id
        basvuru.baslangic, basvuru.bitis = talep.yeni_baslangic, bitis
        basvuru.cumartesi = bool(talep.yeni_cumartesi)
        islem_yaz(db, "gunler_degisti", kullanici_id=kullanici.id, basvuru_id=basvuru.id, eski=eski,
                  yeni=f"{basvuru.baslangic.isoformat()} {bitis.isoformat()} cmt:{basvuru.cumartesi}", neden=neden)
        durum_degistir(db, basvuru, BasvuruDurumu.onaylandi, kullanici.id, neden)
    db.flush()
    return talep
