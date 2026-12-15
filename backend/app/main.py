"""Uygulamanın giriş noktası. Uç noktalar /api altında; belgesi /docs adresinde."""

from datetime import date

from fastapi import Depends, FastAPI, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import saat
from app.giris import gecerli_kullanici, rol_gerekli, router as giris_router
from app.modeller import Donem, Kullanici, Rol
from app.veritabani import db_oturumu
from app.yapilandirma import yapilandirma

app = FastAPI(title="Staj otomasyonu")
app.include_router(giris_router)


@app.get("/api/saglik")
def saglik() -> dict:
    return {"durum": "çalışıyor", "ortam": yapilandirma().ortam, "bugun": saat.bugun().isoformat()}


@app.get("/api/ben")
def ben(kullanici: Kullanici = Depends(gecerli_kullanici)) -> dict:
    return {"eposta": kullanici.eposta, "ad_soyad": kullanici.ad_soyad, "rol": kullanici.rol.value}


@app.get("/api/yonetim/donemler")
def donemler(
    _: Kullanici = Depends(rol_gerekli(Rol.baskan)),
    db: Session = Depends(db_oturumu),
) -> list[dict]:
    """Yönetim paneli 4. aşamada gelecek; şimdilik yalnızca başkanın girebildiğini gösterir."""
    return [
        {"yil": d.yil, "staj_turu": d.staj_turu.value, "acilis": d.acilis, "kapanis": d.kapanis}
        for d in db.scalars(select(Donem).order_by(Donem.yil))
    ]


# --- Yalnızca geliştirme: sistemin "bugün"ünü ayarlama ----------------------


class BugunIstegi(BaseModel):
    bugun: date | None


@app.put("/api/gelistirme/bugun")
def bugunu_ayarla(istek: BugunIstegi) -> dict:
    if not yapilandirma().gelistirme:
        raise HTTPException(404)
    saat.bugunu_ayarla(istek.bugun)
    return {"bugun": saat.bugun().isoformat()}
