"""Chatbot uçları.

- POST /api/sohbet/sor: herkes sorabilir. Girişsiz sorularda IP başına dakikalık sınır var.
- GET /api/sohbet/sorularim: giriş yapan kişi kendi sorularını ve cevaplarını görür.
- GET /api/hoca/sorular: komisyon başkanı, danışman ve staj bürosu soruları görür (salt okunur).
- POST /api/hoca/sorular/{id}/cevap: yalnızca komisyon başkanı cevaplar; "kaynak olsun" derse
  soru ve cevap sonraki sorularda kaynak olur (19 Aralık 2026 kararı).
"""

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import saat
from app.giris import gecerli_kullanici, istege_bagli_kullanici
from app.hoca_api import HOCA, KOMISYON
from app.modeller import IslemKaydi, Kullanici, SohbetSorusu, SoruDurumu
from app.sohbet import cevapla, parcalar, sinir
from app.veritabani import db_oturumu
from app.yapilandirma import yapilandirma

router = APIRouter()

HOCAYA_ILETILDI = "Sorunuz komisyona iletildi."
DURUM_ADLARI = {
    SoruDurumu.cevaplandi.value: "Chatbot cevapladı",
    SoruDurumu.hocada.value: "Hoca bekleniyor",
    SoruDurumu.hoca_cevapladi.value: "Hoca cevapladı",
}


class SoruIstegi(BaseModel):
    soru: str = Field(max_length=2000)    # asıl sınır SOHBET_SORU_EN_UZUN, aşağıda


class CevapIstegi(BaseModel):
    cevap: str = Field(min_length=1, max_length=5000)
    kaynak_olsun: bool = False


def istemci_ip(request: Request) -> str:
    """Vite vekili gerçek adresi X-Forwarded-For'un sonuna ekler; istemcinin yazdığı baştaki
    değerlere güvenilmez."""
    ileten = request.headers.get("x-forwarded-for")
    if ileten:
        return ileten.split(",")[-1].strip()
    return request.client.host if request.client else "bilinmiyor"


def soru_bilgisi(s: SohbetSorusu) -> dict:
    """Soranın gördüğü hali. Hocaya düşen sorunun model cevabı ya da parçaları gösterilmez."""
    cevap, kim, kaynaklar = None, None, []
    if s.durum == SoruDurumu.cevaplandi.value:
        cevap, kim, kaynaklar = s.cevap, "chatbot", s.kaynaklar or []
    elif s.durum == SoruDurumu.hoca_cevapladi.value:
        cevap, kim = s.hoca_cevabi, "komisyon"
    return {
        "id": s.id,
        "soru": s.soru,
        "durum": s.durum,
        "durum_metni": DURUM_ADLARI.get(s.durum, s.durum),
        "cevap": cevap,
        "cevaplayan": kim,
        "kaynaklar": [{"kaynak": k["kaynak"], "kaynak_adi": k["kaynak_adi"], "bolum": k["bolum"]} for k in kaynaklar],
        "olusturma": s.olusturma,
        "cevap_zamani": s.cevap_zamani,
    }


@router.post("/api/sohbet/sor")
def sor(
    istek: SoruIstegi,
    request: Request,
    kullanici: Kullanici | None = Depends(istege_bagli_kullanici),
    db: Session = Depends(db_oturumu),
) -> dict:
    ayar = yapilandirma()
    soru = " ".join(istek.soru.split())
    if not soru:
        raise HTTPException(422, "Sorunuzu yazın.")
    if len(soru) > ayar.sohbet_soru_en_uzun:
        raise HTTPException(422, f"Soru en çok {ayar.sohbet_soru_en_uzun} karakter olabilir.")
    if kullanici is None and not sinir.izin_var(istemci_ip(request), ayar.sohbet_dakikada_soru):
        raise HTTPException(429, "Çok sık soru sordunuz. Bir dakika sonra yeniden deneyin.")
    kayit = cevapla.sor(db, soru, kullanici)
    db.commit()
    db.refresh(kayit)
    bilgi = soru_bilgisi(kayit)
    bilgi["mesaj"] = HOCAYA_ILETILDI if kayit.durum == SoruDurumu.hocada.value else None
    bilgi["girisli"] = kullanici is not None
    return bilgi


@router.get("/api/sohbet/sorularim")
def sorularim(kullanici: Kullanici = Depends(gecerli_kullanici), db: Session = Depends(db_oturumu)) -> list[dict]:
    sorular = db.scalars(select(SohbetSorusu).where(SohbetSorusu.soran_id == kullanici.id)
                         .order_by(SohbetSorusu.id.desc()))
    return [soru_bilgisi(s) for s in sorular]


SEKMELER = {
    "hocada": [SoruDurumu.hocada.value],
    "hoca_cevapladi": [SoruDurumu.hoca_cevapladi.value],
    "cevaplandi": [SoruDurumu.cevaplandi.value],
    "hepsi": [d.value for d in SoruDurumu],
}


def hoca_soru_bilgisi(s: SohbetSorusu) -> dict:
    soran = s.soran
    return {
        **soru_bilgisi(s),
        "soran": (soran.ad_soyad or soran.eposta) if soran else None,
        "neden": s.neden,
        "neden_metni": cevapla.NEDENLER.get(s.neden) if s.neden else None,
        "chatbot_cevabi": s.cevap,
        "bakilan_bolumler": [{"kaynak_adi": k["kaynak_adi"], "bolum": k["bolum"]} for k in (s.kaynaklar or [])],
        "hoca_cevabi": s.hoca_cevabi,
        "kaynak_olsun": s.kaynak_olsun,
        "saglayici": s.saglayici,
    }


@router.get("/api/hoca/sorular")
def hoca_sorulari(durum: str = "hocada", _: Kullanici = Depends(HOCA), db: Session = Depends(db_oturumu)) -> dict:
    if durum not in SEKMELER:
        raise HTTPException(422, "Bilinmeyen sekme.")
    sorular = db.scalars(select(SohbetSorusu).where(SohbetSorusu.durum.in_(SEKMELER[durum]))
                         .order_by(SohbetSorusu.id.desc()))
    bekleyen = db.scalar(select(func.count()).select_from(SohbetSorusu)
                         .where(SohbetSorusu.durum == SoruDurumu.hocada.value))
    return {"sorular": [hoca_soru_bilgisi(s) for s in sorular], "bekleyen": bekleyen}


@router.post("/api/hoca/sorular/{soru_id}/cevap")
def hoca_cevapla(
    soru_id: int,
    istek: CevapIstegi,
    kullanici: Kullanici = Depends(KOMISYON),
    db: Session = Depends(db_oturumu),
) -> dict:
    soru = db.get(SohbetSorusu, soru_id)
    if soru is None:
        raise HTTPException(404, "Soru bulunamadı.")
    metin = istek.cevap.strip()
    if not metin:
        raise HTTPException(422, "Cevabı yazın.")
    eski = soru.durum
    soru.hoca_cevabi = metin
    soru.kaynak_olsun = istek.kaynak_olsun
    soru.cevaplayan_id = kullanici.id
    soru.cevap_zamani = saat.simdi()
    soru.durum = SoruDurumu.hoca_cevapladi.value
    parcalar.hoca_cevabini_guncelle(db, soru)
    db.add(IslemKaydi(kullanici_id=kullanici.id, islem="soru_cevaplandi", eski=eski, yeni=soru.durum,
                      ayrinti={"soru_id": soru.id, "kaynak_olsun": soru.kaynak_olsun}))
    db.commit()
    db.refresh(soru)
    return hoca_soru_bilgisi(soru)

