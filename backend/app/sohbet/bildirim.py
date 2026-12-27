"""Soru-cevap bildirimleri (hoca_kararlari 10. bölüm).

- komisyona: yapay zekâ cevap verdiğinde, soru komisyona düştüğünde ya da öğrenci ilettiğinde her komisyon
  üyesine bir mesaj yazılır. Komisyon üyesi oturum açınca soruyu "Sorular" ekranında da görür.
- soran_ogrenciye: komisyon cevabı onaylayınca ya da değiştirince soran kişiye bir mesaj yazılır.
Mesajlar bildirim kuyruğuna yazılır; kanal (e-posta, Telegram) ve gönderim app.bildirim'dedir.
Anahtar tekil olduğu için aynı olay iki kez yazılmaz.
"""

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import demo
from app.bildirim import gonderim, metinler
from app.modeller import KOMISYON_ROLLERI, Bildirim, Kullanici, SohbetSorusu, SoruDurumu


def komisyona(db: Session, soru: SohbetSorusu) -> int:
    neden = "yz_cevabi" if soru.durum == SoruDurumu.yz_cevabi.value else (soru.neden or "emin_degil")
    yz = soru.cevap if soru.durum == SoruDurumu.yz_cevabi.value or neden == "ogrenci_iletti" else None
    adet = 0
    soran = db.get(Kullanici, soru.soran_id) if soru.soran_id is not None else None
    for uye in db.scalars(select(Kullanici).where(Kullanici.rol.in_(KOMISYON_ROLLERI)).order_by(Kullanici.id)):
        if not demo.ayni_dunya(uye, soran):
            continue
        konu, metin = metinler.soru_komisyona(uye.ad_soyad, soru.soru, neden, yz)
        if gonderim.kuyruga_ekle(db, kullanici=uye, tur="soru_komisyona",
                                 anahtar=f"soru:{soru.id}:{neden}:uye:{uye.id}", konu=konu, metin=metin,
                                 ayrinti={"soru_id": soru.id}):
            adet += 1
    return adet


def soran_ogrenciye(db: Session, soru: SohbetSorusu) -> bool:
    """Komisyon cevabı sonradan düzeltirse yeni cevap yeniden gider (anahtarda kaçıncı cevap olduğu yazar)."""
    if soru.soran_id is None or not soru.hoca_cevabi:
        return False
    soran = db.get(Kullanici, soru.soran_id)
    if soran is None or soran.rol in KOMISYON_ROLLERI:
        return False
    onceki = db.scalar(select(func.count()).select_from(Bildirim).where(
        Bildirim.tur == "soru_cevaplandi", Bildirim.anahtar.like(f"soru:{soru.id}:cevap:%")))
    konu, metin = metinler.soru_cevaplandi(soran.ad_soyad, soru.soru, soru.hoca_cevabi)
    return gonderim.kuyruga_ekle(db, kullanici=soran, tur="soru_cevaplandi",
                                 anahtar=f"soru:{soru.id}:cevap:{onceki + 1}",
                                 konu=konu, metin=metin, ayrinti={"soru_id": soru.id}) is not None
