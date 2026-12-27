"""Sunucusuz yayının (Vercel; docs/vercel.md) uçları. Docker kurulumunda da yüklüdür ama kullanılmaz:

- /api/yukleme/*: tarayıcıdan Vercel Blob'a doğrudan yükleme (app.yukleme_izni). Yalnızca DEPOLAMA=blob.
  hazirla (fiş) → jeton (@vercel/blob/client'ın istediği yükleme jetonu) → tarayıcı Blob'a yükler → tamamla.
- /api/zamanlanmis/gunluk: Vercel Cron'un günde bir çağırdığı iş (hatırlatmalar, bekleyen mesajlar,
  bekleyen okumalar, yarım kalan yüklemelerin temizliği). Authorization: Bearer CRON_SECRET ister.
- /api/telegram/webhook: Telegram'ın bota gelen mesajları gönderdiği adres (TELEGRAM_YONTEMI=webhook).
  X-Telegram-Bot-Api-Secret-Token başlığı TELEGRAM_WEBHOOK_GIZLI ile aynı olmalı.
"""

from __future__ import annotations

import hmac
import logging
from datetime import timedelta

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app import basvuru_api, demo, depolama, hoca_api, okuma_isi, saat, yukleme_izni
from app.bildirim import zamanlayici as bildirim_zamanlayici
from app.giris import gecerli_kullanici
from app.modeller import KOMISYON_ROLLERI, Kullanici, Rol
from app.basvuru_islemleri import IsKuraliHatasi
from app.belge_dosyasi import DosyaHatasi
from app.veritabani import db_oturumu
from app.yapilandirma import yapilandirma

log = logging.getLogger("uvicorn.error")
router = APIRouter(prefix="/api")

HEDEFLER = ("belge", "sicil", "kaynak")
# Günlük işte okumaya ayrılan süre; fonksiyonun 300 sn sınırına pay bırakılır
GUNLUK_OKUMA_SN = 200


# --- tarayıcıdan Blob'a yükleme ----------------------------------------------------------------


@router.get("/yukleme/yontem")
def yukleme_yontemi() -> dict:
    """Ön yüz dosyayı forma mı koyar (form), Blob'a mı yükler (blob)?"""
    return {"yontem": "blob" if yapilandirma().blob else "form"}


class HazirlaIstegi(BaseModel):
    hedef: str
    basvuru_id: int | None = None
    tur: str | None = Field(default=None, max_length=30)


def _blob_acik() -> None:
    if not yapilandirma().blob:
        raise HTTPException(409, "Bu sunucuda dosyalar doğrudan yüklenir (DEPOLAMA=yerel).")


def _komisyon(kullanici: Kullanici) -> None:
    if kullanici.rol not in KOMISYON_ROLLERI:
        raise HTTPException(403, "Bu işlem için yetkiniz yok.")


def _hedef_denetle(db: Session, kullanici: Kullanici, hedef: str, basvuru_id: int | None,
                   tur: str | None) -> int:
    """Bu kullanıcı bu hedefe şimdi yükleyebilir mi; en çok kaç bayt. Değilse HTTPException."""
    from app import ayarlar, staj_sonu
    from app.sohbet import kaynak_belge

    if hedef == "belge":
        if kullanici.rol != Rol.ogrenci:
            raise HTTPException(403, "Bu işlem için yetkiniz yok.")
        if basvuru_id is None or not tur:
            raise HTTPException(422, "Başvuru ve belge türü gerekli.")
        basvuru = basvuru_api._kendi_basvurusu(db, basvuru_id, kullanici)
        try:
            basvuru_api.belge_on_denetim(db, basvuru, tur.upper())
        except IsKuraliHatasi as e:
            raise basvuru_api._hata(e)
        return int(basvuru_api.en_cok_mb(db, basvuru, tur.upper()) * 1024 * 1024)
    if hedef == "sicil":
        _komisyon(kullanici)
        if basvuru_id is None:
            raise HTTPException(422, "Başvuru gerekli.")
        basvuru = hoca_api._hoca_basvurusu(db, basvuru_id, kullanici)
        try:
            staj_sonu.sicil_yuklenebilir_mi(db, basvuru)
        except IsKuraliHatasi as e:
            raise HTTPException(e.durum_kodu, str(e))
        return int(ayarlar.deger(db, basvuru.donem_id, "en_buyuk_dosya_mb") * 1024 * 1024)
    if hedef == "kaynak":
        _komisyon(kullanici)
        demo.yalniz_gercek(kullanici)
        return kaynak_belge.EN_BUYUK_BAYT
    raise HTTPException(422, "Bilinmeyen yükleme hedefi.")


@router.post("/yukleme/hazirla")
def yukleme_hazirla(istek: HazirlaIstegi, kullanici: Kullanici = Depends(gecerli_kullanici),
                    db: Session = Depends(db_oturumu)) -> dict:
    _blob_acik()
    en_cok = _hedef_denetle(db, kullanici, istek.hedef, istek.basvuru_id, istek.tur)
    fis, metin = yukleme_izni.olustur(kullanici.id, istek.hedef, istek.basvuru_id,
                                      istek.tur.upper() if istek.tur else None, en_cok)
    return {"yol": fis.yol, "fis": metin, "en_cok_bayt": en_cok}


class JetonYuku(BaseModel):
    pathname: str = Field(max_length=200)
    clientPayload: str | None = Field(default=None, max_length=2000)
    multipart: bool = False


class JetonIstegi(BaseModel):
    """@vercel/blob/client upload() fonksiyonunun handleUploadUrl'e gönderdiği gövde."""
    type: str
    payload: JetonYuku


@router.post("/yukleme/jeton")
def yukleme_jetonu(istek: JetonIstegi, kullanici: Kullanici = Depends(gecerli_kullanici)) -> dict:
    """Tarayıcının dosyayı Blob'a yazabilmesi için kısa ömürlü jeton. Yalnızca oturumdaki kullanıcının
    geçerli fişi için, fişteki adla ve sınırla verilir."""
    _blob_acik()
    if istek.type != "blob.generate-client-token":
        raise HTTPException(400, {"mesaj": "Bilinmeyen istek."})
    try:
        fis = yukleme_izni.coz(istek.payload.clientPayload or "", kullanici.id, pay_sn=0)
    except yukleme_izni.FisHatasi as e:
        raise HTTPException(403, {"mesaj": str(e)})
    if istek.payload.pathname != fis.yol:
        raise HTTPException(403, {"mesaj": "Yükleme izni bu dosya adına değil."})
    try:
        jeton = yukleme_izni.fis_icin_jeton(fis, yapilandirma().blob_read_write_token.get_secret_value())
    except yukleme_izni.JetonHatasi:
        log.error("Blob yükleme jetonu üretilemedi: BLOB_READ_WRITE_TOKEN yok ya da tanınmadı")
        raise HTTPException(503, {"mesaj": "Dosya deposu ayarlı değil."})
    return {"type": istek.type, "clientToken": jeton}


class TamamlaIstegi(BaseModel):
    fis: str = Field(max_length=2000)
    ozgun_ad: str | None = Field(default=None, max_length=300)
    ad: str = Field(default="", max_length=300)        # kaynak belgenin adı


@router.post("/yukleme/tamamla", status_code=202)
async def yukleme_tamamla(istek: TamamlaIstegi, kullanici: Kullanici = Depends(gecerli_kullanici),
                          db: Session = Depends(db_oturumu)) -> dict:
    """Blob'a yüklenen dosyayı alır, bugünkü yükleme yolundan geçirir, geçici dosyayı siler."""
    _blob_acik()
    try:
        fis = yukleme_izni.coz(istek.fis, kullanici.id)
    except yukleme_izni.FisHatasi as e:
        raise HTTPException(403, {"mesaj": str(e)})
    # Kurallar yükleme sürerken değişmiş olabilir (ör. başvuru gönderildi): yeniden denetlenir
    _hedef_denetle(db, kullanici, fis.hedef, fis.basvuru_id, fis.tur)
    depo = depolama.depo()
    try:
        try:
            icerik = await run_in_threadpool(depo.oku, fis.yol)
        except depolama.DosyaYok:
            raise HTTPException(404, {"mesaj": "Yüklenen dosya bulunamadı; yeniden yükleyin."})
        if len(icerik) > fis.en_cok_bayt:
            raise HTTPException(413, {"mesaj": f"Dosya en çok {fis.en_cok_bayt / 1024 / 1024:g} MB olabilir."})
        if fis.hedef == "belge":
            basvuru = basvuru_api._kendi_basvurusu(db, fis.basvuru_id, kullanici)
            belge = basvuru_api.belge_isle(db, basvuru, kullanici, fis.tur, icerik, istek.ozgun_ad)
            return await basvuru_api._okut_ve_don(db, basvuru, belge)
        if fis.hedef == "sicil":
            basvuru = hoca_api._hoca_basvurusu(db, fis.basvuru_id, kullanici)
            belge = hoca_api.sicil_isle(db, basvuru, kullanici, icerik, istek.ozgun_ad)
            await run_in_threadpool(okuma_isi.hemen_calistir, belge.id)
            return hoca_api.basvuru_incele(fis.basvuru_id, kullanici, db)
        from app.sohbet_api import kaynak_isle

        return kaynak_isle(db, kullanici, icerik, istek.ozgun_ad, istek.ad)
    except DosyaHatasi as e:
        raise HTTPException(e.durum_kodu, {"mesaj": str(e)})
    finally:
        try:
            await run_in_threadpool(depo.sil, fis.yol)
        except Exception:                 # geçici dosya günlük işte yine silinir
            log.warning("Geçici yükleme silinemedi")


# --- günlük iş (Vercel Cron) ---------------------------------------------------------------------


def _cron_yetkisi(authorization: str | None) -> None:
    gizli = yapilandirma().cron_secret.get_secret_value()
    if not gizli:
        raise HTTPException(404, "Not Found")
    if not authorization or not hmac.compare_digest(authorization.encode(), f"Bearer {gizli}".encode()):
        raise HTTPException(401, "Yetkisiz.")


def gunluk_is(okuma_sn: int = GUNLUK_OKUMA_SN) -> dict:
    """Günde bir: bildirim kuralları ve gönderim, kesilen/bekleyen okumalar, eski geçici yüklemeler.
    İki kez tetiklense de zararı yok: kurallar aynı mesajı ikinci kez yazmaz, okuma kuyruğu kilitlidir."""
    sonuc: dict = {}
    try:
        sonuc["bildirim"] = bildirim_zamanlayici.bir_tur()
    except Exception:
        log.exception("Günlük işte bildirim turu yapılamadı")
        sonuc["bildirim"] = "hata"
    try:
        sonuc["kesilen_okuma"] = okuma_isi.kesilenleri_kurtar()
        sonuc["okunan"] = okuma_isi.bekleyenleri_isle(son_an=saat.simdi() + timedelta(seconds=okuma_sn))
    except Exception:
        log.exception("Günlük işte okuma yapılamadı")
        sonuc["okunan"] = "hata"
    if yapilandirma().blob:
        try:
            sonuc["silinen_gecici"] = gecici_yuklemeleri_sil()
        except Exception:
            log.exception("Günlük işte geçici yüklemeler silinemedi")
    return sonuc


def gecici_yuklemeleri_sil(saat_once: int = 24) -> int:
    """Yüklenip 'tamamla'sı hiç gelmemiş geçici dosyalar (gelen/) bir gün sonra silinir."""
    depo = depolama.depo()
    if not hasattr(depo, "eskileri_sil"):
        return 0
    return depo.eskileri_sil(yukleme_izni.GELEN_KLASORU + "/", saat.simdi() - timedelta(hours=saat_once))


@router.get("/zamanlanmis/gunluk")
def zamanlanmis_gunluk(authorization: str | None = Header(default=None)) -> dict:
    _cron_yetkisi(authorization)
    return gunluk_is()


# --- Telegram webhook ----------------------------------------------------------------------------


@router.post("/telegram/webhook")
async def telegram_webhook(request: Request,
                           x_telegram_bot_api_secret_token: str | None = Header(default=None)) -> dict:
    ayar = yapilandirma()
    gizli = ayar.telegram_webhook_gizli.get_secret_value()
    if ayar.telegram_yontemi != "webhook" or not gizli:
        raise HTTPException(404, "Not Found")
    if not x_telegram_bot_api_secret_token or not hmac.compare_digest(
            x_telegram_bot_api_secret_token.encode(), gizli.encode()):
        raise HTTPException(401, "Yetkisiz.")
    try:
        guncelleme = await request.json()
    except ValueError:
        return {"ok": True}
    from app.bildirim import telegram_yoklama
    from app.bildirim.saglayici import telegram_gondericisi

    try:
        await run_in_threadpool(telegram_yoklama.isle, telegram_gondericisi(), guncelleme)
    except Exception as e:                # Telegram aynı olayı tekrar tekrar göndermesin: yine 200
        log.error("Telegram olayı işlenemedi: %s", type(e).__name__)
    return {"ok": True}
