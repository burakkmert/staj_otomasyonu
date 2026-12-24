"""Bir sorunun yolculuğu (hoca_kararlari 10. bölüm). Cevabın gösterilip gösterilmeyeceğine kod karar verir.

1. Kaynak dosya değiştiyse parçalar yenilenir.
2. Benzer soru: onaylı cevapların sorularında PostgreSQL metin araması yapılır. Örtüşen varsa model
   "yeni soru bunlardan biriyle aynı mı?" diye sorulur. Aynıysa o sorunun onaylı cevabı gösterilir (onayli).
3. Yoksa kaynaklarda (kurallar, yönetmelik/yönerge gibi yüklenen belgeler, duyurular, onaylı cevaplar)
   arama yapılır ve bulunan parçalar modele gider. Parça bulunamasa da model sorunun stajla ilgisini
   söyleyebilsin diye boş listeyle sorulur.
4. Model "alakasiz" derse soru reddedilir (alakasiz).
5. Model "cevap" derse ve cevabı verilen parçalardan birine dayanıyorsa yapay zekâ cevabı gösterilir
   (yz_cevabi) ve komisyona bildirilir; komisyon onaylar ya da değiştirir.
6. Model emin değilse, kaynak göstermezse, verilmeyen bir parça numarası yazarsa ya da model
   ulaşılamazsa soru komisyona düşer (komisyonda) ve komisyona bildirilir.
Her soru sohbet_sorulari tablosuna yazılır.
"""

import logging

from sqlalchemy.orm import Session

from app.modeller import KaynakParcasi, Kullanici, SohbetSorusu, SoruDurumu
from app.sohbet import arama, bildirim, parcalar
from app.sohbet.saglayici import (
    ALAKASIZ, CEVAP, BenzerGirdisi, Cevaplayici, ParcaGirdisi, cevaplayici_olustur,
)
from app.yapilandirma import yapilandirma

gunluk = logging.getLogger(__name__)

NEDENLER = {
    "emin_degil": "Yapay zekâ kaynaklarda kesin bir cevap bulamadı.",
    "gecersiz_kaynak": "Yapay zekâ cevabının kaynağını göstermedi ya da verilmeyen bir bölüm gösterdi.",
    "servis_hatasi": "Yapay zekâ şu an cevap veremedi (bağlantı, kota ya da hata).",
    "ogrenci_iletti": "Öğrenci gösterilen cevaptan tatmin olmadı ve soruyu komisyona iletti.",
    "alakasiz": "Soru stajla ilgili değil.",
}


def kaynak_bilgisi(p: KaynakParcasi) -> dict:
    return {"parca_id": p.id, "kaynak": p.kaynak, "kaynak_adi": parcalar.KAYNAK_ADLARI.get(p.kaynak, p.kaynak),
            "bolum": p.bolum, "ref_id": p.ref_id}


def _kullanim(kayit: SohbetSorusu, cevap) -> None:
    kayit.saglayici, kayit.model = cevap.saglayici, cevap.model
    kayit.giris_token = (kayit.giris_token or 0) + cevap.giris_token
    kayit.cikis_token = (kayit.cikis_token or 0) + cevap.cikis_token


def _onayli_bul(db: Session, kayit: SohbetSorusu, c: Cevaplayici) -> SohbetSorusu | None:
    """Daha önce onaylanmış aynı soru (model karar verir)."""
    ayar = yapilandirma()
    bulunan = arama.benzer_sorular(db, kayit.soru, ayar.sohbet_benzer_esigi, ayar.sohbet_benzer_sayisi)
    sorular = []
    for b in bulunan:
        s = db.get(SohbetSorusu, b.parca.ref_id) if b.parca.ref_id else None
        if s is not None and s.hoca_cevabi and s.kaynak_olsun:
            sorular.append(s)
    if not sorular:
        return None
    try:
        karar = c.benzer(kayit.soru, [BenzerGirdisi(i + 1, s.soru, s.hoca_cevabi) for i, s in enumerate(sorular)])
    except Exception as e:  # benzerine bakılamadıysa kaynaklardan cevaplanmaya devam edilir
        gunluk.warning("Benzer soruya bakılamadı (%s): %s", type(e).__name__, e)
        return None
    _kullanim(kayit, karar)
    if 1 <= karar.ayni_soru_no <= len(sorular):
        return sorular[karar.ayni_soru_no - 1]
    return None


def sor(db: Session, soru: str, soran: Kullanici | None, cevaplayici: Cevaplayici | None = None,
        bildir: bool = True) -> SohbetSorusu:
    ayar = yapilandirma()
    soru = soru.strip()
    try:
        with db.begin_nested():     # hata olursa yalnızca bu adım geri alınır
            parcalar.ayarlari_guncelle(db)
    except Exception as e:  # kaynak okunamasa da soru kaybolmasın; var olan parçalarla aranır
        gunluk.error("Soru-cevap kaynağı yenilenemedi: %s", e)

    kayit = SohbetSorusu(soru=soru, soran_id=soran.id if soran else None,
                         durum=SoruDurumu.komisyonda.value, kaynaklar=[])
    db.add(kayit)
    db.flush()

    try:
        c = cevaplayici or cevaplayici_olustur()
    except Exception as e:  # anahtar yok, sağlayıcı bilinmiyor: soru komisyona düşer
        gunluk.warning("Soru-cevap sağlayıcısı kurulamadı: %s", e)
        return _komisyona(db, kayit, "servis_hatasi", bildir)

    onayli = _onayli_bul(db, kayit, c)
    if onayli is not None:
        kayit.durum = SoruDurumu.onayli.value
        kayit.onayli_soru_id = onayli.id
        kayit.cevap = onayli.hoca_cevabi
        db.flush()
        return kayit

    bulunan = arama.ara(db, soru, ayar.sohbet_arama_esigi, ayar.sohbet_parca_sayisi)
    girdiler = [ParcaGirdisi(i + 1, b.parca.kaynak, b.parca.bolum, b.parca.metin) for i, b in enumerate(bulunan)]
    kayit.kaynaklar = [kaynak_bilgisi(b.parca) for b in bulunan]     # modele gidenler
    try:
        cevap = c.cevapla(soru, girdiler)
    except Exception as e:  # bağlantı, kota, bozuk cevap: soru komisyona düşer
        gunluk.warning("Soru-cevap cevap veremedi (%s): %s", type(e).__name__, e)
        return _komisyona(db, kayit, "servis_hatasi", bildir)

    _kullanim(kayit, cevap)
    nolar = list(dict.fromkeys(cevap.kaynak_nolari))
    if cevap.karar == ALAKASIZ:
        kayit.durum, kayit.neden = SoruDurumu.alakasiz.value, "alakasiz"
        kayit.kaynaklar = []
        db.flush()
        return kayit
    if cevap.karar != CEVAP or not cevap.cevap.strip():
        return _komisyona(db, kayit, "emin_degil", bildir)
    if not nolar or any(n < 1 or n > len(bulunan) for n in nolar):
        return _komisyona(db, kayit, "gecersiz_kaynak", bildir)
    kayit.durum = SoruDurumu.yz_cevabi.value
    kayit.cevap = cevap.cevap.strip()
    kayit.kaynaklar = [kaynak_bilgisi(bulunan[n - 1].parca) for n in nolar]
    db.flush()
    if bildir:
        bildirim.komisyona(db, kayit)
    return kayit


def _komisyona(db: Session, kayit: SohbetSorusu, neden: str, bildir: bool) -> SohbetSorusu:
    kayit.durum, kayit.neden = SoruDurumu.komisyonda.value, neden
    db.flush()
    if bildir:
        bildirim.komisyona(db, kayit)
    return kayit


def komisyona_ilet(db: Session, kayit: SohbetSorusu) -> SohbetSorusu:
    """Öğrenci gösterilen cevaptan tatmin olmadı (3. adım)."""
    kayit.durum, kayit.neden, kayit.iletildi = SoruDurumu.komisyonda.value, "ogrenci_iletti", True
    db.flush()
    bildirim.komisyona(db, kayit)
    return kayit
