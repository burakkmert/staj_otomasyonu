"""Mesajın kaydı ve gönderimi.

1. kuyruga_ekle: mesaj bildirimler tablosuna "bekliyor" diye yazılır. Anahtar tekildir; aynı anahtarla
   ikinci mesaj yazılamaz. Böylece bir hatırlatma iş kaç kez çalışırsa çalışsın bir kez gider.
2. bekleyenleri_gonder: bekleyen mesajlar gönderilir. Kanal Telegram ise ve gönderilemezse e-postayla
   (yedek kanal) denenir; bot engellenmişse Telegram bağlantısı da kalkar. İkisi de olmazsa mesaj "hata" olur, sonraki turda yeniden denenir.

Giriş kodu ayrıdır: kodun kendisi veritabanına yazılmaz, mesaj hemen gönderilir, kayda yalnızca
"giriş kodu gönderildi" yazılır.
"""

import logging

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import ayarlar, saat
from app.bildirim import metinler
from app.bildirim.saglayici import (
    AliciUlasilamaz, GonderimHatasi, Mesaj, eposta_gondericisi, telegram_gondericisi, whatsapp_gondericisi,
)
from app.bildirim.telegram_bagla import baglantiyi_kopar
from app.modeller import Basvuru, Bildirim, Kullanici
from app.yapilandirma import yapilandirma

log = logging.getLogger("uvicorn.error")

# WhatsApp yeni mesajlarda seçilmez; eski kayıtların adı ve sahte sağlayıcısı için durur.
EPOSTA, TELEGRAM, WHATSAPP = "eposta", "telegram", "whatsapp"
BEKLIYOR, GONDERILDI, HATA = "bekliyor", "gonderildi", "hata"
KANAL_ADLARI = {EPOSTA: "E-posta", TELEGRAM: "Telegram", WHATSAPP: "WhatsApp"}


def ayar(db: Session, donem_id: int, ad: str, varsayilan):
    """Dönemde ayar yoksa (eski dönem) varsayılan kullanılır."""
    try:
        return ayarlar.deger(db, donem_id, ad)
    except ayarlar.AyarBulunamadi:
        return varsayilan


def acik_mi(db: Session, donem_id: int, ad: str, varsayilan: bool = True) -> bool:
    try:
        return ayarlar.acik_mi(db, donem_id, ad)
    except ayarlar.AyarBulunamadi:
        return varsayilan


def kanal_sec(db: Session, kullanici: Kullanici, basvuru: Basvuru | None) -> str:
    """Telegram yalnızca öğrenci hesabını bağladıysa ve panelde açıksa; yoksa e-posta."""
    if basvuru is None or kullanici.telegram_chat_id is None:
        return EPOSTA
    return TELEGRAM if acik_mi(db, basvuru.donem_id, "telegram_bildirimi") else EPOSTA


def kuyruga_ekle(db: Session, *, kullanici: Kullanici, tur: str, anahtar: str, konu: str, metin: str,
                 basvuru: Basvuru | None = None, ayrinti: dict | None = None) -> Bildirim | None:
    """Mesajı kaydeder. Aynı anahtarla mesaj varsa hiçbir şey yapmaz, None döner."""
    if db.scalar(select(Bildirim.id).where(Bildirim.anahtar == anahtar)) is not None:
        return None
    bildirim = Bildirim(
        kullanici_id=kullanici.id, basvuru_id=basvuru.id if basvuru else None, tur=tur, anahtar=anahtar,
        kanal=kanal_sec(db, kullanici, basvuru), konu=konu, metin=metin, durum=BEKLIYOR, gun=saat.bugun(),
        ayrinti=ayrinti,
    )
    try:
        with db.begin_nested():
            db.add(bildirim)
            db.flush()
    except IntegrityError:        # aynı anda başka bir tur yazdı
        return None
    return bildirim


def _alici(kanal: str, kullanici: Kullanici) -> str | None:
    if kanal == TELEGRAM:
        return str(kullanici.telegram_chat_id) if kullanici.telegram_chat_id is not None else None
    return kullanici.telefon if kanal == WHATSAPP else kullanici.eposta


def _gondericiler() -> dict:
    return {EPOSTA: eposta_gondericisi(), TELEGRAM: telegram_gondericisi(), WHATSAPP: whatsapp_gondericisi()}


def gonder(db: Session, bildirim: Bildirim, gondericiler: dict | None = None) -> bool:
    """Bir mesajı gönderir; sonucu kayda yazar (commit etmez)."""
    gondericiler = gondericiler or _gondericiler()
    kullanici = db.get(Kullanici, bildirim.kullanici_id)
    bildirim.deneme += 1
    if bildirim.kanal == TELEGRAM:       # mesaj yazıldıktan sonra bağlantı kalkmış ya da panelde kapanmış olabilir
        basvuru = db.get(Basvuru, bildirim.basvuru_id) if bildirim.basvuru_id else None
        bildirim.kanal = kanal_sec(db, kullanici, basvuru)
    kanallar = [bildirim.kanal] + ([EPOSTA] if bildirim.kanal != EPOSTA else [])
    hatalar = []
    for kanal in kanallar:
        alici = _alici(kanal, kullanici)
        if not alici:
            hatalar.append(f"{KANAL_ADLARI[kanal]}: adres yok")
            continue
        try:
            gondericiler[kanal].gonder(Mesaj(alici, bildirim.konu, bildirim.metin))
        except GonderimHatasi as e:
            hatalar.append(f"{KANAL_ADLARI[kanal]}: {e}")
            if kanal == TELEGRAM and isinstance(e, AliciUlasilamaz):
                baglantiyi_kopar(db, int(alici))
            continue
        if kanal != bildirim.kanal:
            bildirim.ayrinti = {
                **(bildirim.ayrinti or {}),
                "yedek_kanal": f"{KANAL_ADLARI[bildirim.kanal]} gönderilemedi, e-posta gitti",
            }
            bildirim.kanal = kanal
        bildirim.durum, bildirim.gonderim, bildirim.hata = GONDERILDI, saat.simdi(), None
        return True
    bildirim.durum, bildirim.hata = HATA, "; ".join(hatalar)[:300]
    log.warning("Bildirim %s gönderilemedi (%s. deneme).", bildirim.id, bildirim.deneme)
    return False


def bekleyenleri_gonder(db: Session) -> int:
    """Bekleyen ve hata almış (deneme hakkı kalan) mesajları gönderir. Gönderilen sayısını döndürür."""
    en_cok = yapilandirma().bildirim_en_cok_deneme
    bekleyenler = db.scalars(select(Bildirim).where(
        Bildirim.durum.in_((BEKLIYOR, HATA)), Bildirim.deneme < en_cok,
        Bildirim.tur != "giris_kodu",      # kodu kaydetmediğimiz için yeniden gönderilemez
    ).order_by(Bildirim.id)).all()
    gondericiler = _gondericiler()
    sayi = 0
    for b in bekleyenler:
        sayi += gonder(db, b, gondericiler)
        db.commit()
    return sayi


def giris_kodu_gonder(db: Session, eposta: str, kod: str, kod_id: int, kullanici: Kullanici | None,
                      gecerlilik) -> bool:
    """Giriş kodunu hemen e-postayla gönderir. Kodun kendisi kaydedilmez."""
    konu, metin = metinler.giris_kodu(kod, gecerlilik)
    kayit = Bildirim(
        kullanici_id=kullanici.id if kullanici else None, tur="giris_kodu", anahtar=f"giris_kodu:{kod_id}",
        kanal=EPOSTA, konu=konu, metin="(Giriş kodu mesajı; kod kaydedilmez.)", durum=BEKLIYOR,
        gun=saat.bugun(), deneme=1,
    )
    try:
        eposta_gondericisi().gonder(Mesaj(eposta, konu, metin))
        kayit.durum, kayit.gonderim = GONDERILDI, saat.simdi()
    except GonderimHatasi as e:
        kayit.durum, kayit.hata = HATA, str(e)[:300]
        log.warning("Giriş kodu e-postası gönderilemedi: %s", e)
    db.add(kayit)
    db.commit()
    return kayit.durum == GONDERILDI
