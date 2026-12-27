"""Uygulamanın giriş noktası. Uç noktalar /api altında; belgesi /docs adresinde."""

import logging
from contextlib import asynccontextmanager
from datetime import date

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import demo, okuma_isi, saat
from app.bildirim import push, telegram_bagla, telegram_yoklama, zamanlayici as bildirim_zamanlayici
from app.bildirim.saglayici import sahte, telegram_gercek_mi, telegram_gondericisi, telegram_hazir, telegram_sahte
from app.basvuru_api import router as basvuru_router
from app.giris import gecerli_kullanici, rol_gerekli, router as giris_router
from app.hoca_api import ROL_METINLERI, router as hoca_router
from app.toplu_api import router as toplu_router
from app.panel_api import router as panel_router
from app.portal_api import router as portal_router
from app.sohbet_api import router as sohbet_router
from app.sunucusuz_api import router as sunucusuz_router
from app.modeller import KOMISYON_ROLLERI, Donem, Kullanici, Rol
from app import ogrenci_bilgileri
from app.basvuru_api import _hata as kural_hatasi
from app.basvuru_islemleri import IsKuraliHatasi
from app.veritabani import db_oturumu
from app.yapilandirma import yapilandirma



@asynccontextmanager
async def omur(_: FastAPI):
    # Arka plan okuma: yarım kalan işleri kurtarır, kuyruğa düzenli bakar (testlerde kapalı).
    okuma_isi.zamanlayiciyi_baslat()
    # Bildirimler: eksik mesajları, hatırlatmalar, gönderim (testlerde kapalı)
    bildirim_zamanlayici.baslat()
    # Telegram bağlama mesajları (yalnızca BILDIRIM_TELEGRAM=telegram iken)
    telegram_yoklama.baslat()
    yield
    telegram_yoklama.durdur()
    bildirim_zamanlayici.durdur()
    okuma_isi.zamanlayiciyi_durdur()


app = FastAPI(title="Staj otomasyonu", lifespan=omur)

log = logging.getLogger("uvicorn.error")
# Üretimde API belgesi (/docs) kapalıdır; geliştirmede http://localhost:8000/docs
BELGE_ADRESLERI = {"/docs", "/docs/oauth2-redirect", "/redoc", "/openapi.json"}
GENEL_HATA = "Beklenmeyen bir hata oluştu. Lütfen biraz sonra yeniden deneyin."


@app.middleware("http")
async def uretimde_belge_kapali(request: Request, call_next):
    if request.url.path in BELGE_ADRESLERI and not yapilandirma().gelistirme:
        return JSONResponse({"detail": "Not Found"}, status_code=404)
    return await call_next(request)


@app.exception_handler(Exception)
async def beklenmeyen_hata(request: Request, hata: Exception) -> JSONResponse:
    """Hatanın ayrıntısı (iz, sınıf, mesaj) yalnızca sunucu günlüğüne yazılır; kullanıcı genel mesajı görür."""
    log.error("Beklenmeyen hata: %s %s", request.method, request.url.path, exc_info=hata)
    return JSONResponse({"detail": GENEL_HATA}, status_code=500)

app.include_router(giris_router)
app.include_router(basvuru_router)
app.include_router(hoca_router)
app.include_router(toplu_router)
app.include_router(panel_router)
app.include_router(portal_router)
app.include_router(sohbet_router)
app.include_router(sunucusuz_router)


@app.get("/api/saglik")
def saglik() -> dict:
    return {"durum": "çalışıyor", "ortam": yapilandirma().ortam, "bugun": saat.bugun().isoformat()}


# Telegram'ı bağlayabilenler: öğrenci ve komisyon (hoca_kararlari 9. bölüm). Danışman ve büro e-posta alır.
TELEGRAM_ROLLERI = (Rol.ogrenci, *KOMISYON_ROLLERI)


def _demo_hesabi(k: Kullanici) -> bool:
    return yapilandirma().demo_modu and demo.demo_mu(k)


def _kullanici_bilgisi(k: Kullanici) -> dict:
    return {
        "eposta": k.eposta,
        "ad_soyad": k.ad_soyad,
        "ogrenci_no": k.ogrenci_no,
        "telefon": k.telefon,
        "telegram": {"bagli": k.telegram_chat_id is not None, "koptu": k.telegram_koptu,
                     "kullanilabilir": k.rol in TELEGRAM_ROLLERI and telegram_hazir()},
        "rol": k.rol.value,
        "rol_metni": ROL_METINLERI[k.rol],
        "profil_eksik": k.profil_eksik,
        "demo": _demo_hesabi(k),       # "Deneme sürümü — örnek hesap" şeridi
    }


@app.get("/api/ben")
def ben(kullanici: Kullanici = Depends(gecerli_kullanici)) -> dict:
    return _kullanici_bilgisi(kullanici)


class ProfilIstegi(BaseModel):
    ad_soyad: str = Field(min_length=1, max_length=200)
    ogrenci_no: str = Field(min_length=1, max_length=20)
    telefon: str = Field(min_length=1, max_length=20)


@app.put("/api/ben/profil")
def profil_doldur(
    istek: ProfilIstegi,
    kullanici: Kullanici = Depends(rol_gerekli(Rol.ogrenci)),
    db: Session = Depends(db_oturumu),
) -> dict:
    """İlk girişte öğrenciye ad soyad, öğrenci no ve telefon sorulur.

    Öğrenci no ilk girişten sonra değişmez. Ad soyad ve telefon "Bilgilerim" sayfasında (/api/ben/bilgiler),
    başvuru komisyona gönderilene kadar düzeltilir; sonra düzeltmeyi komisyon başkanı yapar.
    """
    if not kullanici.profil_eksik:
        raise HTTPException(
            409,
            "Ad soyad ve öğrenci numarası kilitli; düzeltme için komisyon başkanına başvurun. "
            "Telefonunuzu değiştirebilirsiniz.",
        )
    degerler = {k: v.strip() for k, v in istek.model_dump().items()}
    if not all(degerler.values()):
        raise HTTPException(422, "Bütün alanları doldurun.")
    degerler["ad_soyad"] = " ".join(degerler["ad_soyad"].split())
    hatalar = ogrenci_bilgileri.bicim_hatalari(degerler["ad_soyad"], degerler["telefon"])
    if hatalar:
        raise HTTPException(422, " ".join(hatalar.values()))
    kullanici = db.merge(kullanici)
    # Numarayla açılan hesapta numara girişte yazıldı; başka numara yazılamaz
    if kullanici.ogrenci_no and degerler["ogrenci_no"] != kullanici.ogrenci_no:
        raise HTTPException(422, "Öğrenci numaranız giriş yaptığınız numarayla aynı olmalı.")
    kullanici.ad_soyad = degerler["ad_soyad"]
    kullanici.ogrenci_no = degerler["ogrenci_no"]
    kullanici.telefon = degerler["telefon"]
    db.commit()
    return _kullanici_bilgisi(kullanici)


@app.post("/api/ben/telegram/kod")
def telegram_kodu(
    kullanici: Kullanici = Depends(rol_gerekli(*TELEGRAM_ROLLERI)),
    db: Session = Depends(db_oturumu),
) -> dict:
    """Telegram'ı bağlamak için tek kullanımlık, süreli bağlantı üretir. Yeni bağlantı eskisini geçersiz kılar."""
    if not telegram_hazir():
        raise HTTPException(409, "Telegram şu an kullanılamıyor. Bildirimleriniz e-posta adresinize gelir.")
    try:
        baglanti, son = telegram_bagla.kod_uret(db, kullanici)
    except telegram_bagla.ZatenBagli:
        raise HTTPException(409, "Telegram hesabınız zaten bağlı.") from None
    db.commit()
    return {"baglanti": baglanti, "son_gecerlilik": son, "gecerlilik_dk": yapilandirma().telegram_kod_dk}


@app.delete("/api/ben/telegram")
def telegram_kaldir(
    kullanici: Kullanici = Depends(rol_gerekli(*TELEGRAM_ROLLERI)),
    db: Session = Depends(db_oturumu),
) -> dict:
    """Telegram bağlantısını kaldırır; bildirimler e-postayla gider."""
    telegram_bagla.kaldir(db, kullanici)
    db.commit()
    return _kullanici_bilgisi(kullanici)


# --- bu cihazda bildirim (web push) -----------------------------------------------------------


class PushAboneligiIstegi(BaseModel):
    endpoint: str = Field(min_length=1, max_length=1000)
    p256dh: str = Field(min_length=1, max_length=200)
    auth: str = Field(min_length=1, max_length=100)


class PushKaldirIstegi(BaseModel):
    endpoint: str = Field(min_length=1, max_length=1000)


def _push_durumu(db: Session, kullanici: Kullanici) -> dict:
    anahtar = push.genel_anahtar()
    return {"acik": anahtar is not None, "genel_anahtar": anahtar, "abonelik": push.abonelik_sayisi(db, kullanici)}


@app.get("/api/ben/push")
def push_durumu(kullanici: Kullanici = Depends(gecerli_kullanici), db: Session = Depends(db_oturumu)) -> dict:
    """Bu cihazda bildirim açık mı (sunucuda VAPID anahtarı var mı) ve kaç cihaz abone."""
    return _push_durumu(db, kullanici)


@app.post("/api/ben/push")
def push_abone_ol(istek: PushAboneligiIstegi, kullanici: Kullanici = Depends(gecerli_kullanici),
                  db: Session = Depends(db_oturumu)) -> dict:
    if push.genel_anahtar() is None:
        raise HTTPException(409, "Bu cihazda bildirim sunucuda açılmamış.")
    try:
        push.abone_ol(db, kullanici, istek.endpoint, istek.p256dh, istek.auth)
    except ValueError as e:
        raise HTTPException(422, str(e)) from None
    db.commit()
    return _push_durumu(db, kullanici)


@app.post("/api/ben/push/kaldir")
def push_kaldir(istek: PushKaldirIstegi, kullanici: Kullanici = Depends(gecerli_kullanici),
                db: Session = Depends(db_oturumu)) -> dict:
    push.abonelik_kaldir(db, kullanici, istek.endpoint)
    db.commit()
    return _push_durumu(db, kullanici)


@app.post("/api/ben/push/dene")
def push_dene(kullanici: Kullanici = Depends(gecerli_kullanici), db: Session = Depends(db_oturumu)) -> dict:
    """Kullanıcının bütün cihazlarına bir deneme bildirimi gönderir."""
    sayi = push.gonder(db, kullanici, push.PushMesaji("Deneme bildirimi", "/bildirimler",
                                                      "Bu cihazda bildirimler açık."))
    db.commit()
    return {"gonderilen": sayi}


class TelefonIstegi(BaseModel):
    telefon: str = Field(min_length=1, max_length=20)


@app.put("/api/ben/telefon")
def telefon_degistir(
    istek: TelefonIstegi,
    kullanici: Kullanici = Depends(rol_gerekli(Rol.ogrenci)),
    db: Session = Depends(db_oturumu),
) -> dict:
    """Yalnızca telefonu değiştirir; kurallar Bilgilerim sayfasıyla aynı (app.ogrenci_bilgileri)."""
    try:
        ogrenci_bilgileri.bilgileri_degistir(db, kullanici, kullanici.ad_soyad or "", istek.telefon,
                                             degistiren=kullanici)
    except IsKuraliHatasi as e:
        db.rollback()
        raise kural_hatasi(e)
    db.commit()
    return _kullanici_bilgisi(kullanici)


class BilgilerIstegi(BaseModel):
    ad_soyad: str = Field(max_length=200)
    telefon: str = Field(max_length=20)


@app.get("/api/ben/bilgiler")
def bilgilerim(kullanici: Kullanici = Depends(rol_gerekli(Rol.ogrenci)), db: Session = Depends(db_oturumu)) -> dict:
    """Bilgilerim sayfası: ad soyad ve telefon (düzenlenebilir mi), numara ve e-postalar (salt okunur)."""
    return ogrenci_bilgileri.bilgi_durumu(db, kullanici)


@app.put("/api/ben/bilgiler")
def bilgilerimi_degistir(
    istek: BilgilerIstegi,
    kullanici: Kullanici = Depends(rol_gerekli(Rol.ogrenci)),
    db: Session = Depends(db_oturumu),
) -> dict:
    """Ad soyad ve telefonu düzeltir (başvuru komisyona gönderilene kadar). Formlar daha önce indirildiyse
    eskiyen formlar döner; öğrenci formu yeniden indirip imzalatır."""
    try:
        eskiyen = ogrenci_bilgileri.bilgileri_degistir(db, kullanici, istek.ad_soyad, istek.telefon,
                                                       degistiren=kullanici)
    except IsKuraliHatasi as e:
        db.rollback()
        raise kural_hatasi(e)
    db.commit()
    return {**ogrenci_bilgileri.bilgi_durumu(db, kullanici), "eskiyen_formlar": eskiyen,
            "kullanici": _kullanici_bilgisi(kullanici)}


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


class SahteTelegramIstegi(BaseModel):
    chat_id: int
    metin: str = ""
    engelle: bool = False


def _sahte_telegram_gerekli() -> None:
    if not yapilandirma().gelistirme or telegram_gercek_mi():
        raise HTTPException(404)


@app.post("/api/gelistirme/telegram")
def sahte_telegram(istek: SahteTelegramIstegi) -> dict:
    """Sahte Telegram'da öğrencinin bota yazmasını ya da botu engellemesini taklit eder (uçtan uca testler için)."""
    _sahte_telegram_gerekli()
    olay = (telegram_sahte.engel_guncellemesi(istek.chat_id) if istek.engelle
            else telegram_sahte.mesaj_guncellemesi(istek.chat_id, istek.metin))
    telegram_yoklama.isle(telegram_gondericisi(), olay)
    return sahte_telegram_mesajlari(istek.chat_id)


@app.get("/api/gelistirme/telegram/{chat_id}")
def sahte_telegram_mesajlari(chat_id: int) -> dict:
    """Sahte Telegram'da bu sohbete giden mesajlar."""
    _sahte_telegram_gerekli()
    return {"mesajlar": [m.metin for m in sahte.GIDENLER["telegram"] if m.alici == str(chat_id)]}
