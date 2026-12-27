"""Toplu işlem uçları (taslak 7) ve staj bürosunun SGK işareti.

Kim ne yapar:
- Komisyon (başkan ve üye): listeyi görür, EK-3 Excel'ini indirir ("Onaylandı" -> "Büroda"),
  öğrencinin ıslak imzalı EK-1'ini teslim aldığını işaretler.
- Staj bürosu: yalnızca onaylanmış başvuruları görür, EK-3 Excel'ini indirir (durum değişmez),
  "SGK girişi yapıldı" işaretler ("Büroda" -> "Stajda"). Belge açamaz, başka karar veremez.
- Danışman ve öğrenci bu uçlara giremez.
"""

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import demo
from app import toplu_islem as ti
from app.basvuru_api import _hata
from app.basvuru_islemleri import DURUM_METINLERI, IsKuraliHatasi, islem_yaz
from app.giris import rol_gerekli
from app.hoca_api import ROL_METINLERI, komisyon_mu
from app.modeller import KOMISYON_ROLLERI, Basvuru, BasvuruDurumu, Donem, IslemKaydi, Kullanici, Rol
from app.tarih import sgk_son_gun
from app.veritabani import db_oturumu

router = APIRouter(prefix="/api/hoca/toplu")

TOPLU = rol_gerekli(*KOMISYON_ROLLERI, Rol.buro)
KOMISYON = rol_gerekli(*KOMISYON_ROLLERI)
BURO = rol_gerekli(Rol.buro)


def _donem(db: Session, donem_id: int | None) -> Donem:
    if donem_id is not None:
        donem = db.get(Donem, donem_id)
    else:
        donem = db.scalars(select(Donem).order_by(Donem.yil.desc(), Donem.id.desc())).first()
    if donem is None:
        raise HTTPException(404, "Dönem bulunamadı.")
    return donem


def _sgk_kaydi(db: Session, basvuru: Basvuru) -> dict | None:
    kayit = db.execute(
        select(IslemKaydi, Kullanici).join(Kullanici, Kullanici.id == IslemKaydi.kullanici_id)
        .where(IslemKaydi.basvuru_id == basvuru.id, IslemKaydi.islem == "sgk_girisi")
        .order_by(IslemKaydi.id.desc())
    ).first()
    if kayit is None:
        return None
    k, u = kayit
    return {"kim": u.ad_soyad or u.eposta, "rol": ROL_METINLERI[u.rol], "zaman": k.zaman}


def _islak_bilgisi(db: Session, basvuru: Basvuru) -> dict | None:
    if basvuru.islak_ek1_teslim is None:
        return None
    k = db.get(Kullanici, basvuru.islak_ek1_alan_id) if basvuru.islak_ek1_alan_id else None
    return {"zaman": basvuru.islak_ek1_teslim, "kim": None if k is None else (k.ad_soyad or k.eposta)}


@router.get("")
def toplu_durum(donem_id: int | None = None, kullanici: Kullanici = Depends(TOPLU),
                db: Session = Depends(db_oturumu)) -> dict:
    donem = _donem(db, donem_id)
    komisyon = komisyon_mu(kullanici)
    satirlar = []
    for b in ti.liste(db, donem.id, ti.BURO_DURUMLARI, kullanici):
        satirlar.append({
            "id": b.id,
            "ogrenci": {"ad_soyad": b.ogrenci.ad_soyad, "ogrenci_no": b.ogrenci.ogrenci_no},
            "durum": b.durum, "durum_metni": DURUM_METINLERI[b.durum],
            "baslangic": b.baslangic, "bitis": b.bitis,
            # Staj bürosunun SGK listesini en geç istediği gün (pazartesi başlangıçta önceki çarşamba)
            "sgk_son_gun": sgk_son_gun(b.baslangic),
            "islak_ek1": _islak_bilgisi(db, b),
            "islak_isaretlenebilir": komisyon,
            "sgk": _sgk_kaydi(db, b),
            "sgk_isaretlenebilir": kullanici.rol == Rol.buro and b.durum == BasvuruDurumu.buroda.value,
        })
    donemler = db.scalars(select(Donem).order_by(Donem.yil.desc(), Donem.staj_turu)).all()
    return {
        "donem": {"id": donem.id, "yil": donem.yil, "staj_turu": donem.staj_turu.value,
                  "kapanis": donem.kapanis},
        "donemler": [{"id": d.id, "yil": d.yil, "staj_turu": d.staj_turu.value} for d in donemler],
        "rol": kullanici.rol.value,
        "basvurular": satirlar,
        "excel_sayisi": len(ti.liste(db, donem.id, isteyen=kullanici)),
    }


@router.get("/ek3.xlsx")
def ek3_indir(donem_id: int | None = None, kullanici: Kullanici = Depends(TOPLU),
              db: Session = Depends(db_oturumu)) -> Response:
    donem = _donem(db, donem_id)
    basvurular = ti.liste(db, donem.id, isteyen=kullanici)
    if not basvurular:
        raise HTTPException(409, "Listede onaylanmış başvuru yok.")
    try:
        icerik = ti.ek3_excel(db, basvurular)
    except IsKuraliHatasi as e:
        raise _hata(e)
    if komisyon_mu(kullanici):
        ti.ek3_indirildi(db, basvurular, kullanici)
    else:
        islem_yaz(db, "ek3_excel_indirildi", kullanici_id=kullanici.id, yeni=str(len(basvurular)),
                     ayrinti={"basvurular": [b.id for b in basvurular]})
    db.commit()
    ad = f"EK-3_{donem.yil}_{donem.staj_turu.value}.xlsx"
    return Response(icerik, media_type=ti.EXCEL_TURU, headers={"Content-Disposition": f'attachment; filename="{ad}"'})


class IslakIstegi(BaseModel):
    teslim: bool = True


@router.post("/basvurular/{basvuru_id}/islak-ek1")
def islak_ek1(basvuru_id: int, istek: IslakIstegi, kullanici: Kullanici = Depends(KOMISYON),
              db: Session = Depends(db_oturumu)) -> dict:
    """Komisyon, öğrencinin ıslak imzalı EK-1'ini teslim aldığını işaretler (teslim: false kaldırır)."""
    basvuru = db.get(Basvuru, basvuru_id)
    if basvuru is None or not demo.ayni_dunya(kullanici, basvuru.ogrenci):
        raise HTTPException(404, "Başvuru bulunamadı.")
    try:
        ti.islak_ek1_isaretle(db, basvuru, kullanici, istek.teslim)
    except IsKuraliHatasi as e:
        raise _hata(e)
    db.commit()
    return {"islak_ek1": _islak_bilgisi(db, basvuru)}


@router.post("/basvurular/{basvuru_id}/sgk")
def sgk_isaretle(basvuru_id: int, kullanici: Kullanici = Depends(BURO), db: Session = Depends(db_oturumu)) -> dict:
    basvuru = db.get(Basvuru, basvuru_id)
    if basvuru is None or not demo.ayni_dunya(kullanici, basvuru.ogrenci):
        raise HTTPException(404, "Başvuru bulunamadı.")
    try:
        ti.sgk_isaretle(db, basvuru, kullanici)
    except IsKuraliHatasi as e:
        raise _hata(e)
    db.commit()
    return {"durum": basvuru.durum, "durum_metni": DURUM_METINLERI[basvuru.durum], "sgk": _sgk_kaydi(db, basvuru)}
