"""Mesajın kaydı ve gönderimi.

1. kuyruga_ekle: mesaj bildirimler tablosuna "bekliyor" diye yazılır. Anahtar tekildir; aynı anahtarla
   ikinci mesaj yazılamaz. Böylece bir hatırlatma iş kaç kez çalışırsa çalışsın bir kez gider.
2. bekleyenleri_gonder: bekleyen mesajlar gönderilir. Kanal Telegram ise ve gönderilemezse e-postayla
   (yedek kanal) denenir; bot engellenmişse Telegram bağlantısı da kalkar. İkisi de olmazsa mesaj "hata" olur, sonraki turda yeniden denenir.
3. Mesaj gidince kullanıcının bildirim açık cihazlarına (web push) yalnızca konu ve sayfa adresi gider.

Kanallar (hoca_kararlari 9. bölüm): e-posta herkese; Telegram bağlamış öğrenciye (panelde açıksa) ve
komisyon üyesine; bu cihazda bildirim herkese. WhatsApp ve Teams'e gönderim yoktur.

Giriş kodu ayrıdır: kodun kendisi veritabanına yazılmaz, mesaj hemen gönderilir, kayda yalnızca
"giriş kodu gönderildi" yazılır.
"""

import logging

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import ayarlar, saat
from app.bildirim import metinler, push
from app.bildirim.saglayici import (
    AliciUlasilamaz, GonderimHatasi, Mesaj, eposta_gondericisi, telegram_gondericisi, telegram_hazir,
)
from app.bildirim.telegram_bagla import baglantiyi_kopar
from app.modeller import KOMISYON_ROLLERI, Basvuru, Bildirim, Kullanici, Rol
from app.yapilandirma import yapilandirma

log = logging.getLogger("uvicorn.error")

EPOSTA, TELEGRAM = "eposta", "telegram"
BEKLIYOR, GONDERILDI, HATA = "bekliyor", "gonderildi", "hata"
KANAL_ADLARI = {EPOSTA: "E-posta", TELEGRAM: "Telegram"}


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
    """Telegram, hesap bağlıysa ve Telegram sunucuda ayarlıysa. Öğrencinin başvuru mesajlarında ayrıca
    panelde "Telegram bildirimi" açık olmalı. Komisyon üyesi bağladıysa her mesajı Telegram'dan alır."""
    if kullanici.telegram_chat_id is None or not telegram_hazir():
        return EPOSTA
    if kullanici.rol in KOMISYON_ROLLERI or basvuru is None:
        return TELEGRAM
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
    return kullanici.kisisel_eposta or kullanici.eposta   # kişisel e-posta bağlıysa ona (okul filtresi)


def _gondericiler() -> dict:
    return {EPOSTA: eposta_gondericisi(), TELEGRAM: telegram_gondericisi()}


def sayfa_adresi(bildirim: Bildirim, kullanici: Kullanici) -> str:
    """Cihaz bildirimine tıklanınca açılan sayfa."""
    if bildirim.tur.startswith("soru_"):
        return "/hoca/sorular" if kullanici.rol in KOMISYON_ROLLERI else "/soru-sor"
    if kullanici.rol == Rol.ogrenci:
        return "/basvurum"
    if kullanici.rol == Rol.buro:
        return "/hoca/toplu-islem"
    return "/hoca/basvurular"


def _cihazlara(db: Session, bildirim: Bildirim, kullanici: Kullanici) -> None:
    """Cihaz bildirimi ek kanaldır: hata verirse mesajın durumu değişmez."""
    try:
        push.gonder(db, kullanici, push.PushMesaji(bildirim.konu, sayfa_adresi(bildirim, kullanici),
                                                   etiket=bildirim.tur))
    except Exception:  # noqa: BLE001 - ek kanal ana gönderimi bozmamalı
        log.warning("Bildirim %s cihazlara iletilemedi.", bildirim.id, exc_info=True)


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
            hatalar.append(f"{KANAL_ADLARI.get(kanal, kanal)}: adres yok")
            continue
        try:
            gondericiler[kanal].gonder(Mesaj(alici, bildirim.konu, bildirim.metin))
        except GonderimHatasi as e:
            hatalar.append(f"{KANAL_ADLARI.get(kanal, kanal)}: {e}")
            if kanal == TELEGRAM and isinstance(e, AliciUlasilamaz):
                baglantiyi_kopar(db, int(alici))
            continue
        if kanal != bildirim.kanal:
            bildirim.ayrinti = {
                **(bildirim.ayrinti or {}),
                "yedek_kanal": f"{KANAL_ADLARI.get(bildirim.kanal, bildirim.kanal)} gönderilemedi, e-posta gitti",
            }
            bildirim.kanal = kanal
        bildirim.durum, bildirim.gonderim, bildirim.hata = GONDERILDI, saat.simdi(), None
        _cihazlara(db, bildirim, kullanici)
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


def deneme_epostasi_gonder(db: Session, kullanici: Kullanici) -> tuple[bool, str]:
    """Yönetim panelindeki deneme düğmesi: başkanın adresine hemen gönderir, sonucu kayda yazar."""
    konu, metin = metinler.deneme_epostasi(kullanici.ad_soyad)
    kayit = Bildirim(kullanici_id=kullanici.id, tur="test_eposta", anahtar=f"test_eposta:{saat.simdi().isoformat()}",
                     kanal=EPOSTA, konu=konu, metin=metin, durum=BEKLIYOR, gun=saat.bugun(), deneme=1)
    try:
        eposta_gondericisi().gonder(Mesaj(kullanici.eposta, konu, metin))
        kayit.durum, kayit.gonderim, sonuc = GONDERILDI, saat.simdi(), "Deneme e-postası gönderildi."
    except GonderimHatasi as e:
        kayit.durum, kayit.hata = HATA, str(e)[:300]
        sonuc = f"Gönderilemedi: {e}"
    db.add(kayit)
    db.commit()
    return kayit.durum == GONDERILDI, sonuc
