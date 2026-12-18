"""Uygulamanın giriş noktası. Uç noktalar /api altında; belgesi /docs adresinde."""

from contextlib import asynccontextmanager
from datetime import date

from fastapi import Depends, FastAPI, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import okuma_isi, saat
from app.bildirim import zamanlayici as bildirim_zamanlayici
from app.basvuru_api import router as basvuru_router
from app.giris import gecerli_kullanici, rol_gerekli, router as giris_router
from app.hoca_api import ROL_METINLERI, router as hoca_router
from app.toplu_api import router as toplu_router
from app.panel_api import router as panel_router
from app.portal_api import router as portal_router
from app.sohbet_api import router as sohbet_router
from app.modeller import Donem, Kullanici, Rol
from app.veritabani import db_oturumu
from app.yapilandirma import yapilandirma



@asynccontextmanager
async def omur(_: FastAPI):
    # Arka plan okuma: yarım kalan işleri kurtarır, kuyruğa düzenli bakar (testlerde kapalı).
    okuma_isi.zamanlayiciyi_baslat()
    # Bildirimler: eksik mesajları, hatırlatmalar, gönderim (testlerde kapalı)
    bildirim_zamanlayici.baslat()
    yield
    bildirim_zamanlayici.durdur()
    okuma_isi.zamanlayiciyi_durdur()


app = FastAPI(title="Staj otomasyonu", lifespan=omur)
app.include_router(giris_router)
app.include_router(basvuru_router)
app.include_router(hoca_router)
app.include_router(toplu_router)
app.include_router(panel_router)
app.include_router(portal_router)
app.include_router(sohbet_router)


@app.get("/api/saglik")
def saglik() -> dict:
    return {"durum": "çalışıyor", "ortam": yapilandirma().ortam, "bugun": saat.bugun().isoformat()}


def _kullanici_bilgisi(k: Kullanici) -> dict:
    return {
        "eposta": k.eposta,
        "ad_soyad": k.ad_soyad,
        "ogrenci_no": k.ogrenci_no,
        "telefon": k.telefon,
        "whatsapp_izni": k.whatsapp_izni,
        "rol": k.rol.value,
        "rol_metni": ROL_METINLERI[k.rol],
        "profil_eksik": k.profil_eksik,
    }


@app.get("/api/ben")
def ben(kullanici: Kullanici = Depends(gecerli_kullanici)) -> dict:
    return _kullanici_bilgisi(kullanici)


class ProfilIstegi(BaseModel):
    ad_soyad: str = Field(min_length=1, max_length=200)
    ogrenci_no: str = Field(min_length=1, max_length=20)
    telefon: str = Field(min_length=1, max_length=20)
    whatsapp_izni: bool = False


@app.put("/api/ben/profil")
def profil_doldur(
    istek: ProfilIstegi,
    kullanici: Kullanici = Depends(rol_gerekli(Rol.ogrenci)),
    db: Session = Depends(db_oturumu),
) -> dict:
    """İlk girişte öğrenciye ad soyad, öğrenci no ve telefon sorulur.

    Ad soyad ve öğrenci no ilk girişten sonra kilitlenir; düzeltmeyi komisyon başkanı yapar.
    Telefon /api/ben/telefon ile her zaman değişir.
    """
    if not kullanici.profil_eksik:
        raise HTTPException(
            409,
            "Ad soyad ve öğrenci numarası kilitli; düzeltme için komisyon başkanına başvurun. "
            "Telefonunuzu değiştirebilirsiniz.",
        )
    degerler = {k: v.strip() for k, v in istek.model_dump(exclude={"whatsapp_izni"}).items()}
    if not all(degerler.values()):
        raise HTTPException(422, "Bütün alanları doldurun.")
    kullanici = db.merge(kullanici)
    kullanici.ad_soyad = degerler["ad_soyad"]
    kullanici.ogrenci_no = degerler["ogrenci_no"]
    kullanici.telefon = degerler["telefon"]
    kullanici.whatsapp_izni = istek.whatsapp_izni
    db.commit()
    return _kullanici_bilgisi(kullanici)


class WhatsappIstegi(BaseModel):
    izin: bool


@app.put("/api/ben/whatsapp")
def whatsapp_izni(
    istek: WhatsappIstegi,
    kullanici: Kullanici = Depends(rol_gerekli(Rol.ogrenci)),
    db: Session = Depends(db_oturumu),
) -> dict:
    """Öğrenci WhatsApp iznini verir ya da geri alır. İzin yoksa bildirimler e-postayla gider."""
    kullanici.whatsapp_izni = istek.izin
    db.commit()
    return _kullanici_bilgisi(kullanici)


class TelefonIstegi(BaseModel):
    telefon: str = Field(min_length=1, max_length=20)


@app.put("/api/ben/telefon")
def telefon_degistir(
    istek: TelefonIstegi,
    kullanici: Kullanici = Depends(rol_gerekli(Rol.ogrenci)),
    db: Session = Depends(db_oturumu),
) -> dict:
    """Öğrenci telefonunu her zaman değiştirebilir."""
    telefon = istek.telefon.strip()
    if not telefon:
        raise HTTPException(422, "Telefon numarasını yazın.")
    kullanici.telefon = telefon
    db.commit()
    return _kullanici_bilgisi(kullanici)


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


@app.post("/api/gelistirme/bildirim-turu")
def bildirim_turu() -> dict:
    """Zamanlayıcıyı beklemeden bir bildirim turu çalıştırır (sunum ve uçtan uca testler için)."""
    if not yapilandirma().gelistirme:
        raise HTTPException(404)
    return bildirim_zamanlayici.bir_tur()
