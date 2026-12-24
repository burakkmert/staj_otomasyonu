"""Öğrencinin Telegram hesabını bağlama (güncel_ayarlar 10. bölüm).

1. Öğrenci "Telegram'dan bildirim al" deyince kod_uret tek kullanımlık, süreli bir kod üretir ve
   t.me/<bot>?start=<kod> bağlantısını verir. Veritabanında kodun yalnızca özeti durur.
   Yeni kod eskisini geçersiz kılar.
2. Öğrenci Telegram'da Başlat deyince bota "/start <kod>" gelir. guncelleme_isle kodu doğrular,
   sohbet numarasını (chat_id) öğrenciye yazar ve bota verilecek cevabı döndürür.
3. Bir Telegram hesabı tek öğrenciye bağlanır. Öğrenci bağlantıyı istediğinde kaldırır; bot
   engellenirse bağlantı kendiliğinden kalkar (telegram_koptu).

Bottan gelen yazıdan yalnızca kod okunur, başka hiçbir isteği yerine getirilmez. Grup sohbetleri yok sayılır.
Buradaki işlevler commit etmez.
"""

import hashlib
import secrets
from datetime import datetime, timedelta

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import saat
from app.bildirim.saglayici import telegram_adresi
from app.modeller import Kullanici, TelegramKodu
from app.yapilandirma import yapilandirma

BAGLANDI = "Bağlandı. Staj bildirimleriniz artık buradan gelecek. İsterseniz siteden bağlantıyı kaldırabilirsiniz."
ZATEN_BAGLI = "Bu hesap zaten bağlı. Staj bildirimleriniz buradan geliyor."
GECERSIZ = "Bağlantı kodu geçersiz ya da süresi dolmuş. Siteye dönüp \"Telegram'dan bildirim al\" düğmesine yeniden basın."
BASKASINA_BAGLI = ("Bu Telegram hesabı başka bir öğrenciye bağlı. Önce o öğrencinin hesabıyla siteye girip "
                   "bağlantıyı kaldırın, sonra yeniden deneyin.")
TANITIM = ("Bu bot yalnızca staj bildirimlerini gönderir. Bağlanmak için sitede \"Telegram'dan bildirim al\" "
           "düğmesine basın.")


class ZatenBagli(Exception):
    pass


def _ozet(kod: str) -> str:
    return hashlib.sha256(kod.encode()).hexdigest()


def _kodlari_iptal_et(db: Session, kullanici_id: int) -> None:
    db.execute(update(TelegramKodu).where(
        TelegramKodu.kullanici_id == kullanici_id, TelegramKodu.kullanildi.is_(False)).values(iptal=True))


def _kilitle(db: Session, kullanici_id: int) -> Kullanici:
    """Öğrencinin satırını kilitler ve güncel halini okur: aynı öğrenci için iki iş üst üste binmesin."""
    return db.get(Kullanici, kullanici_id, with_for_update=True, populate_existing=True)


def kod_uret(db: Session, kullanici: Kullanici) -> tuple[str, datetime]:
    """Yeni kod üretir; (bağlantı, son geçerlilik) döndürür."""
    kullanici = _kilitle(db, kullanici.id)
    if kullanici.telegram_chat_id is not None:
        raise ZatenBagli
    _kodlari_iptal_et(db, kullanici.id)
    kod = secrets.token_urlsafe(24)      # Telegram en çok 64 karakter; harf, rakam, _ ve - kabul eder
    simdi = saat.simdi()
    son = simdi + timedelta(minutes=yapilandirma().telegram_kod_dk)
    db.add(TelegramKodu(kullanici_id=kullanici.id, kod_ozeti=_ozet(kod), olusturma=simdi, son_gecerlilik=son))
    db.flush()
    return f"{telegram_adresi()}?start={kod}", son


def kaldir(db: Session, kullanici: Kullanici) -> None:
    """Öğrenci bağlantıyı kendisi kaldırır; bekleyen kodu da geçersiz olur."""
    kullanici = _kilitle(db, kullanici.id)
    kullanici.telegram_chat_id = None
    kullanici.telegram_koptu = False
    _kodlari_iptal_et(db, kullanici.id)


def baglantiyi_kopar(db: Session, chat_id: int) -> None:
    """Bot engellendi ya da sohbet silindi: bağlantı kalkar, öğrenci ekranda "yeniden bağla" görür."""
    db.execute(update(Kullanici).where(Kullanici.telegram_chat_id == chat_id)
               .values(telegram_chat_id=None, telegram_koptu=True))


def _bagla(db: Session, chat_id: int, kod: str) -> str:
    sorgu = select(TelegramKodu).where(TelegramKodu.kod_ozeti == _ozet(kod))
    kayit = db.scalar(sorgu)
    if kayit is None:
        return GECERSIZ
    kullanici = _kilitle(db, kayit.kullanici_id)
    db.refresh(kayit)                    # kilit beklenirken kod iptal edilmiş olabilir
    if kayit.kullanildi:
        # Öğrenci Başlat'a iki kez bastı ya da Telegram aynı mesajı yeniden verdi
        return ZATEN_BAGLI if kullanici.telegram_chat_id == chat_id else GECERSIZ
    if kayit.iptal or saat.simdi() > kayit.son_gecerlilik or kullanici.telegram_chat_id is not None:
        return GECERSIZ
    try:
        with db.begin_nested():
            kullanici.telegram_chat_id = chat_id
            kullanici.telegram_koptu = False
            kayit.kullanildi = True
            db.flush()
    except IntegrityError:               # telegram_chat_id tekildir
        return BASKASINA_BAGLI
    return BAGLANDI


def guncelleme_isle(db: Session, guncelleme: dict) -> tuple[int, str] | None:
    """Telegram'dan gelen bir olayı işler; (sohbet, verilecek cevap) döndürür, cevap yoksa None."""
    uyelik = guncelleme.get("my_chat_member")
    if uyelik:
        if uyelik["chat"].get("type") == "private" and uyelik["new_chat_member"].get("status") == "kicked":
            baglantiyi_kopar(db, uyelik["chat"]["id"])
        return None
    mesaj = guncelleme.get("message")
    if not mesaj or mesaj["chat"].get("type") != "private":
        return None
    chat_id = mesaj["chat"]["id"]
    parcalar = (mesaj.get("text") or "").split()
    if len(parcalar) == 2 and parcalar[0] == "/start":
        return chat_id, _bagla(db, chat_id, parcalar[1])
    return chat_id, TANITIM
