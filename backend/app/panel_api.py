"""Yönetim paneli uçları (taslak 8). Yalnızca komisyon başkanı girer; diğer herkes 403 alır."""

from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import panel
from app.basvuru_api import _hata
from app.basvuru_islemleri import IsKuraliHatasi
from app.bildirim.gonderim import deneme_epostasi_gonder
from app.bildirim.saglayici import eposta_yontemi
from app.bildirim.zamanlayici import hemen_gonder
from app.giris import rol_gerekli
from app.modeller import Donem, Kullanici, PanelGecmisi, Rol
from app.okuma.baglanti import baglantiyi_dene, saglayici_bilgisi
from app.veritabani import db_oturumu

router = APIRouter(prefix="/api/yonetim")
BASKAN = rol_gerekli(Rol.baskan)


class Degisiklik(BaseModel):
    donem_id: int
    tur: str = Field(max_length=20)
    anahtar: str = Field(max_length=100)
    deger: Any = None


class YeniMadde(BaseModel):
    donem_id: int
    belge: str = Field(max_length=50)
    aciklama: str = Field(max_length=300)


def _donem(db: Session, donem_id: int | None) -> Donem:
    donem = db.get(Donem, donem_id) if donem_id is not None else \
        db.scalars(select(Donem).order_by(Donem.yil.desc(), Donem.id.desc())).first()
    if donem is None:
        raise HTTPException(404, "Dönem bulunamadı.")
    return donem


@router.get("/panel")
def panel_getir(donem_id: int | None = None, _: Kullanici = Depends(BASKAN),
                db: Session = Depends(db_oturumu)) -> dict:
    donem = _donem(db, donem_id)
    donemler = db.scalars(select(Donem).order_by(Donem.yil.desc(), Donem.staj_turu)).all()
    return {**panel.panel_verisi(db, donem),
            "donemler": [{"id": d.id, "yil": d.yil, "staj_turu": d.staj_turu.value} for d in donemler]}


@router.post("/onizle")
def onizle(istek: Degisiklik, _: Kullanici = Depends(BASKAN), db: Session = Depends(db_oturumu)) -> dict:
    """Kaydetmeden önce: kaç başvuru etkilenir? Hiçbir şey kaydedilmez."""
    try:
        return panel.onizle(db, _donem(db, istek.donem_id), istek.tur, istek.anahtar, istek.deger)
    except IsKuraliHatasi as e:
        db.rollback()
        raise _hata(e)


@router.post("/kaydet")
def kaydet(istek: Degisiklik, kullanici: Kullanici = Depends(BASKAN), db: Session = Depends(db_oturumu)) -> dict:
    try:
        kayit = panel.kaydet(db, _donem(db, istek.donem_id), istek.tur, istek.anahtar, istek.deger, kullanici)
    except IsKuraliHatasi as e:
        db.rollback()
        raise _hata(e)
    db.commit()
    hemen_gonder()      # "Eksik var"a dönenlerin mesajı
    return {"gecmis_id": kayit.id, "etkilenen": kayit.etkilenen}


@router.post("/maddeler")
def madde_ekle(istek: YeniMadde, kullanici: Kullanici = Depends(BASKAN), db: Session = Depends(db_oturumu)) -> dict:
    try:
        kayit = panel.madde_ekle(db, _donem(db, istek.donem_id), istek.belge, istek.aciklama, kullanici)
    except IsKuraliHatasi as e:
        db.rollback()
        raise _hata(e)
    db.commit()
    hemen_gonder()      # "Eksik var"a dönenlerin mesajı
    return {"gecmis_id": kayit.id, "no": int(kayit.anahtar)}


def _gecmis_kaydi(db: Session, gecmis_id: int) -> PanelGecmisi:
    kayit = db.get(PanelGecmisi, gecmis_id)
    if kayit is None:
        raise HTTPException(404, "Değişiklik bulunamadı.")
    return kayit


@router.post("/gecmis/{gecmis_id}/geri-al/onizle")
def geri_al_onizle(gecmis_id: int, _: Kullanici = Depends(BASKAN), db: Session = Depends(db_oturumu)) -> dict:
    kayit = _gecmis_kaydi(db, gecmis_id)
    try:
        return panel.onizle(db, db.get(Donem, kayit.donem_id), kayit.tur, kayit.anahtar, panel.geri_alma_degeri(kayit))
    except IsKuraliHatasi as e:
        db.rollback()
        raise _hata(e)


@router.post("/gecmis/{gecmis_id}/geri-al")
def geri_al(gecmis_id: int, kullanici: Kullanici = Depends(BASKAN), db: Session = Depends(db_oturumu)) -> dict:
    """Eski değere döner; geri alma da yeni bir değişiklik olarak geçmişe yazılır."""
    kayit = _gecmis_kaydi(db, gecmis_id)
    try:
        yeni = panel.kaydet(db, db.get(Donem, kayit.donem_id), kayit.tur, kayit.anahtar,
                            panel.geri_alma_degeri(kayit), kullanici, geri_alinan=kayit)
    except IsKuraliHatasi as e:
        db.rollback()
        raise _hata(e)
    db.commit()
    hemen_gonder()      # "Eksik var"a dönenlerin mesajı
    return {"gecmis_id": yeni.id, "etkilenen": yeni.etkilenen}


@router.post("/test-eposta")
def test_epostasi(kullanici: Kullanici = Depends(BASKAN), db: Session = Depends(db_oturumu)) -> dict:
    """E-posta ayarlarını dener: başkanın kendi adresine hemen bir deneme e-postası gönderir."""
    gonderildi, mesaj = deneme_epostasi_gonder(db, kullanici)
    return {"gonderildi": gonderildi, "alici": kullanici.eposta, "yontem": eposta_yontemi(), "mesaj": mesaj}


@router.get("/yapay-zeka")
def yapay_zeka_bilgisi(_: Kullanici = Depends(BASKAN)) -> dict:
    """Kullanılan sağlayıcı ve model (salt okunur; .env'den değişir). Dışarıya istek gitmez."""
    return saglayici_bilgisi()


@router.post("/yapay-zeka/dene")
def yapay_zeka_dene(_: Kullanici = Depends(BASKAN)) -> dict:
    """Seçili sağlayıcıya küçük bir deneme isteği atar; belge ya da kişi bilgisi gitmez."""
    return baglantiyi_dene()
