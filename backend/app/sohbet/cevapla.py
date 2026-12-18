"""Bir sorunun yolculuğu. Cevabın gösterilip gösterilmeyeceğine kod karar verir, model değil.

1. Kaynak dosya değiştiyse parçalar yenilenir.
2. Arama eşiği geçen parça yoksa modele gidilmez: soru hocaya düşer (kaynak_yok).
3. Model "cevap yok" derse ya da boş cevap verirse hocaya düşer (model_cevaplamadi).
4. Model hiç parça göstermezse ya da kendisine verilmemiş bir parça numarası yazarsa cevap
   gösterilmez, hocaya düşer (gecersiz_kaynak).
5. Model ulaşılamaz, kota dolmuş ya da bozuk cevap verirse soru kaybolmaz, hocaya düşer
   (servis_hatasi).
Her soru sohbet_sorulari tablosuna yazılır.
"""

import logging

from sqlalchemy.orm import Session

from app.modeller import KaynakParcasi, Kullanici, SohbetSorusu, SoruDurumu
from app.sohbet import arama, parcalar
from app.sohbet.saglayici import Cevaplayici, ParcaGirdisi, cevaplayici_olustur
from app.yapilandirma import yapilandirma

gunluk = logging.getLogger(__name__)

NEDENLER = {
    "kaynak_yok": "Kaynaklarda soruyla örtüşen bölüm bulunamadı.",
    "model_cevaplamadi": "Model, verilen bölümlerde cevap olmadığını söyledi.",
    "gecersiz_kaynak": "Model cevabının kaynağını göstermedi ya da verilmeyen bir bölüm gösterdi.",
    "servis_hatasi": "Model şu an cevap veremedi (bağlantı, kota ya da hata).",
}


def kaynak_bilgisi(p: KaynakParcasi) -> dict:
    return {"parca_id": p.id, "kaynak": p.kaynak, "kaynak_adi": parcalar.KAYNAK_ADLARI.get(p.kaynak, p.kaynak),
            "bolum": p.bolum, "ref_id": p.ref_id}


def sor(db: Session, soru: str, soran: Kullanici | None, cevaplayici: Cevaplayici | None = None) -> SohbetSorusu:
    ayar = yapilandirma()
    soru = soru.strip()
    try:
        with db.begin_nested():     # hata olursa yalnızca bu adım geri alınır
            parcalar.ayarlari_guncelle(db)
    except Exception as e:  # kaynak okunamasa da soru kaybolmasın; var olan parçalarla aranır
        gunluk.error("Chatbot kaynağı yenilenemedi: %s", e)

    kayit = SohbetSorusu(soru=soru, soran_id=soran.id if soran else None,
                         durum=SoruDurumu.hocada.value, kaynaklar=[])
    db.add(kayit)

    bulunan = arama.ara(db, soru, ayar.sohbet_arama_esigi, ayar.sohbet_parca_sayisi)
    if not bulunan:
        kayit.neden = "kaynak_yok"
        db.flush()
        return kayit

    girdiler = [ParcaGirdisi(i + 1, b.parca.kaynak, b.parca.bolum, b.parca.metin) for i, b in enumerate(bulunan)]
    kayit.kaynaklar = [kaynak_bilgisi(b.parca) for b in bulunan]     # modele gidenler
    try:
        cevap = (cevaplayici or cevaplayici_olustur()).cevapla(soru, girdiler)
    except Exception as e:  # bağlantı, kota, bozuk cevap: soru hocaya düşer
        gunluk.warning("Chatbot cevap veremedi (%s): %s", type(e).__name__, e)
        kayit.neden = "servis_hatasi"
        db.flush()
        return kayit

    kayit.saglayici, kayit.model = cevap.saglayici, cevap.model
    kayit.giris_token, kayit.cikis_token = cevap.giris_token, cevap.cikis_token
    nolar = list(dict.fromkeys(cevap.kaynak_nolari))
    if not cevap.cevap_var or not cevap.cevap.strip():
        kayit.neden = "model_cevaplamadi"
    elif not nolar or any(n < 1 or n > len(bulunan) for n in nolar):
        kayit.neden = "gecersiz_kaynak"
    else:
        kayit.durum = SoruDurumu.cevaplandi.value
        kayit.cevap = cevap.cevap.strip()
        kayit.kaynaklar = [kaynak_bilgisi(bulunan[n - 1].parca) for n in nolar]
    db.flush()
    return kayit
