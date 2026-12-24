"""Öğrencinin hesap bilgilerini düzeltmesi: ad soyad ve telefon ("Bilgilerim" sayfası, 25 Aralık 2026 kararı).

Kurallar:
- Ad soyad: yalnızca harf ve boşluk, en az iki sözcük, her sözcük en az iki harf (45. kontrolle aynı kural).
- Telefon: cep telefonu (5 ile başlayan 10 hane; 0 ya da +90 ile yazılabilir).
- Öğrenci, başvurusu komisyona gönderilene kadar düzeltebilir. Komisyona gönderilmiş, sürmekte olan bir başvurusu
  (komisyonda, onaylandı, büroda, stajda, staj sonu) varsa alanlar kilitlidir; düzeltmeyi komisyon başkanı yapar.
  Biten (tamamlandı, reddedildi) ve iptal edilen başvurular kilitlemez.
- Ad soyad formlara hesaptan girer: değişince öğrencideki başvurularda daha önce indirilmiş formlar eskir
  ("bilgiler değişti, formu yeniden indirip imzalatın"), yüklenmiş belge geçersiz olur, EK-3 onayı sıfırlanır.
- Başkan her zaman düzeltebilir (yönetim paneli). Komisyona gönderilmiş başvurular geri gönderilmez; yalnızca
  öğrencideki başvurular yeniden kontrol edilir.
- Her değişiklik işlem kaydına yazılır (kim, eski ve yeni değer).
"""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.basvuru_islemleri import IsKuraliHatasi, islem_yaz, yeniden_kontrol
from app.ek1_bicim import ad_soyad_gecerli, cep_telefonu_mu
from app.formlar.islemler import bilgiler_degisince
from app.modeller import OGRENCIDE_DURUMLAR, Basvuru, BasvuruDurumu, Kullanici

KILITLEYEN_DURUMLAR = {
    BasvuruDurumu.komisyonda, BasvuruDurumu.onaylandi, BasvuruDurumu.buroda, BasvuruDurumu.stajda,
    BasvuruDurumu.belgeler_bekleniyor, BasvuruDurumu.degerlendirmede,
}
KILITLI_MESAJ = "Başvurunuz komisyonda; düzeltme için komisyona yazın."
AD_HATASI = "Ad soyad yalnızca harf ve boşluktan oluşmalı; ad ve soyad en az ikişer harf (ör. Ayşe Yılmaz)."
TELEFON_HATASI = "Cep telefonu numarası yazın: 5 ile başlayan 10 hane (ör. 0555 123 45 67)."


def _basvurular(db: Session, ogrenci: Kullanici) -> list[Basvuru]:
    return list(db.scalars(select(Basvuru).where(Basvuru.ogrenci_id == ogrenci.id).order_by(Basvuru.id)))


def kilitli_mi(db: Session, ogrenci: Kullanici) -> bool:
    return any(BasvuruDurumu(b.durum) in KILITLEYEN_DURUMLAR for b in _basvurular(db, ogrenci))


def bicim_hatalari(ad_soyad: str, telefon: str) -> dict[str, str]:
    hatalar = {}
    if not ad_soyad_gecerli(ad_soyad):
        hatalar["ad_soyad"] = AD_HATASI
    if not cep_telefonu_mu(telefon):
        hatalar["telefon"] = TELEFON_HATASI
    return hatalar


def bilgileri_degistir(db: Session, ogrenci: Kullanici, ad_soyad: str, telefon: str, *, degistiren: Kullanici,
                       baskan: bool = False) -> list[str]:
    """Ad soyadı ve telefonu değiştirir (commit etmez). Döner: yeniden indirilmesi gereken formlar.
    Biçim hatasında 422 (ayrıntıda alan -> mesaj), öğrenci için kilitliyse 409."""
    ad_soyad, telefon = " ".join(ad_soyad.split()), telefon.strip()
    if not baskan and kilitli_mi(db, ogrenci):
        raise IsKuraliHatasi(409, KILITLI_MESAJ)
    hatalar = bicim_hatalari(ad_soyad, telefon)
    if hatalar:
        raise IsKuraliHatasi(422, " ".join(hatalar.values()), {"alanlar": hatalar})

    eski = {"ad_soyad": ogrenci.ad_soyad, "telefon": ogrenci.telefon}
    yeni = {"ad_soyad": ad_soyad, "telefon": telefon}
    degisen = [k for k in yeni if eski[k] != yeni[k]]
    if not degisen:
        return []
    ogrenci.ad_soyad, ogrenci.telefon = ad_soyad, telefon
    islem_yaz(db, "bilgiler_degisti", kullanici_id=degistiren.id,
              eski="; ".join(f"{k}: {eski[k] or ''}" for k in degisen)[:100],
              yeni="; ".join(f"{k}: {yeni[k]}" for k in degisen)[:100],
              neden="Komisyon başkanı düzeltti." if baskan else "Öğrenci Bilgilerim sayfasında düzeltti.",
              ayrinti={"ogrenci_id": ogrenci.id, "alanlar": degisen,
                       "eski": {k: eski[k] for k in degisen}, "yeni": {k: yeni[k] for k in degisen}})
    db.flush()
    eskiyen: list[str] = []
    for basvuru in _basvurular(db, ogrenci):
        if BasvuruDurumu(basvuru.durum) not in OGRENCIDE_DURUMLAR:
            continue
        neden = "Hesap bilgileri (ad soyad ya da telefon) değişti."
        for tur in bilgiler_degisince(db, basvuru, degistiren.id, neden):
            if tur not in eskiyen:
                eskiyen.append(tur)
        yeniden_kontrol(db, basvuru, degistiren.id, neden)
    return eskiyen


def bilgi_durumu(db: Session, ogrenci: Kullanici) -> dict:
    """Bilgilerim sayfasının verisi."""
    kilitli = kilitli_mi(db, ogrenci)
    return {
        "ad_soyad": ogrenci.ad_soyad, "telefon": ogrenci.telefon, "ogrenci_no": ogrenci.ogrenci_no,
        "okul_eposta": ogrenci.eposta, "kisisel_eposta": ogrenci.kisisel_eposta,
        "duzenlenebilir": not kilitli, "kilit_mesaji": KILITLI_MESAJ if kilitli else None,
    }
