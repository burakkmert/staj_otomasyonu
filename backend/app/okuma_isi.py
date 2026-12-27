"""Arka planda belge okuma.

Kuyruk veritabanındadır: yüklenen belge "sirada" durumuyla kaydedilir. Bu modül sıradaki
belgeleri tek tek alır, okur, sonucu kaydeder ve başvurunun kontrollerini yeniden çalıştırır.
Uygulama kapanıp açılınca yarım kalan ("okunuyor") belgeler yeniden sıraya girer; kuyruk
veritabanında durduğu için hiçbir iş kaybolmaz.

- Aynı dosya (aynı içerik özeti) aynı ayarlarla daha önce okunduysa sağlayıcıya gidilmez,
  önceki okuma kullanılır; kota harcanmaz.
- Servis hatası (500-504, zaman aşımı) ya da günlük kota dolması: belge "okuma bekliyor"
  olur, öğrenciden yeni dosya istenmez; zamanlayıcı belirli süre sonra yeniden dener.
- APScheduler kuyruğa belirli aralıklarla bakar; yükleme olunca da hemen bir tur çalıştırır.
- Sunucusuzda (ARKA_PLAN=istek; Vercel) zamanlayıcı yoktur: yüklenen belge yükleme isteğinin içinde okunur.
  İstek süre sınırında kesilirse belge "okunuyor"da kalır; KESILEN_OKUMA_DK sonra günlük iş (ya da sonraki
  yükleme) onu yeniden sıraya alır.
"""

import hashlib
import json
import logging
import threading
from collections.abc import Callable
from datetime import timedelta

from sqlalchemy import or_, select, update
from sqlalchemy.orm import Session

from app import ayarlar, saat, sifreleme, staj_sonu
from app.basvuru_islemleri import belge_esigi, islem_yaz, yeniden_kontrol
from app.belge_dosyasi import DosyaHatasi, oku as dosya_oku
from app.modeller import Belge, Okuma, OkumaDurumu
from app.okuma import defter, ikinci_bakis, okuyucu_olustur
from app.okuma.alanlar import BelgeTanimi, belge_tanimi, dogrulama_tanimi
from app.okuma.sema import alan_listesi_metni, json_semasi, talimat
from app.okuma.temel import Belge as OkunacakBelge
from app.okuma.temel import GunlukSinirDoldu, OkumaHatasi, Okuyucu, ServisHatasi
from app.veritabani import OturumYap
from app.yapilandirma import yapilandirma

gunluk = logging.getLogger("okuma_isi")
_kilit = threading.Lock()
# Sunucusuzda: "okunuyor" durumunda bu kadar dakikadan uzun kalan belge kesilmiş sayılır (fonksiyon en çok 5 dk)
KESILEN_OKUMA_DK = 10


def onbellek_anahtari(ozet: str, tanim: BelgeTanimi, okuyucu: Okuyucu) -> str:
    """Dosya içeriği + belge türü + sağlayıcı, model, çözünürlük, düşünme + talimat, şema ve ikinci bakış.
    Doğrulamada girilen değerler alan listesinin içindedir: aynı dosya başka bilgilerle yeniden doğrulanır."""
    parcalar = {
        "ozet": ozet,
        "belge": tanim.belge,
        "saglayici": okuyucu.saglayici,
        "model": okuyucu.model,
        "cozunurluk": getattr(okuyucu, "cozunurluk", None),
        "dusunme": getattr(okuyucu, "dusunme", None),
        "talimat": talimat(tanim),
        "alanlar": alan_listesi_metni(tanim),
        "sema": json_semasi(tanim),
        "ikinci_bakis": [ikinci_bakis.TALIMAT, repr(ikinci_bakis.kutular(tanim))],
    }
    return hashlib.sha256(json.dumps(parcalar, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def defter_anahtari(ozet: str, okuyucu: Okuyucu) -> str:
    """Staj defterinin önbellek anahtarı; parça boyutu da cevabı etkileyebileceği için içindedir."""
    parcalar = {
        "ozet": ozet, "belge": staj_sonu.DEFTER, "saglayici": okuyucu.saglayici, "model": okuyucu.model,
        "cozunurluk": getattr(okuyucu, "cozunurluk", None), "dusunme": getattr(okuyucu, "dusunme", None),
        "talimat": defter.TALIMAT, "sema": defter.SEMA, "parca": defter.PARCA_SAYFA,
        "ornek": defter.RASTGELE_SAYFA,
    }
    return hashlib.sha256(json.dumps(parcalar, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def yarim_kalanlari_kurtar(oturum_yap: Callable[[], Session] = OturumYap) -> int:
    """Uygulama okurken kapandıysa o belgeleri yeniden sıraya koyar."""
    with oturum_yap() as db:
        sonuc = db.execute(
            update(Belge).where(Belge.okuma_durumu == OkumaDurumu.okunuyor.value)
            .values(okuma_durumu=OkumaDurumu.sirada.value)
        )
        db.commit()
        return sonuc.rowcount or 0


def kesilenleri_kurtar(oturum_yap: Callable[[], Session] = OturumYap) -> int:
    """Sunucusuzda: okunurken istek süresi dolan (uzun süredir "okunuyor") belgeleri yeniden sıraya koyar.
    "okunuyor" yapılırken sonraki_deneme'ye kesilme sınırı yazılır (_siradaki)."""
    with oturum_yap() as db:
        sonuc = db.execute(
            update(Belge).where(Belge.okuma_durumu == OkumaDurumu.okunuyor.value,
                                Belge.sonraki_deneme <= saat.simdi())
            .values(okuma_durumu=OkumaDurumu.sirada.value)
        )
        db.commit()
        return sonuc.rowcount or 0


def _siradaki(db: Session, belge_id: int | None = None) -> Belge | None:
    """Sıradaki belgeyi alır ve "okunuyor" yapar. Aynı belgeyi iki iş birden almaz.
    belge_id verilirse yalnızca o belge (sıradaysa) alınır."""
    sorgu = select(Belge).where(or_(
        Belge.okuma_durumu == OkumaDurumu.sirada.value,
        (Belge.okuma_durumu == OkumaDurumu.okuma_bekliyor.value) & (Belge.sonraki_deneme <= saat.simdi()),
    ))
    if belge_id is not None:
        sorgu = sorgu.where(Belge.id == belge_id)
    belge = db.scalar(sorgu.order_by(Belge.id).limit(1).with_for_update(skip_locked=True))
    if belge is not None:
        belge.okuma_durumu = OkumaDurumu.okunuyor.value
        belge.okuma_denemesi += 1
        if yapilandirma().istekte_calisir:
            belge.sonraki_deneme = saat.simdi() + timedelta(minutes=KESILEN_OKUMA_DK)
        db.commit()
    return belge


def bir_belge_oku(db: Session, belge: Belge, okuyucu: Okuyucu) -> None:
    try:
        # Sonuç şifrelenemeyecekse okuma servisine hiç gidilmez (kota harcanmaz); anahtar
        # eklenince belge kendiliğinden yeniden okunur.
        sifreleme.anahtar_denetle()
    except sifreleme.SifrelemeHatasi as e:
        belge.okuma_durumu = OkumaDurumu.okuma_bekliyor.value
        belge.sonraki_deneme = saat.simdi() + timedelta(minutes=yapilandirma().okuma_yeniden_deneme_dk)
        belge.okuma_hatasi = str(e)[:500]
        islem_yaz(db, "okuma_bekliyor", kullanici_id=None, basvuru_id=belge.basvuru_id, belge_id=belge.id,
                  neden=str(e)[:500])
        return
    # EK-1'in başlık kutusu sorusu dönemin form sürümlerinden (panel: takvim ve formlar) kurulur
    if belge.tur == staj_sonu.DEFTER:
        tanim, anahtar = None, defter_anahtari(belge.ozet, okuyucu)
    else:
        tanim = belge_tanimi(belge.tur, ayarlar.deger(db, belge.basvuru.donem_id, "form_surumleri"))
        if belge.form_surumu is not None:
            # Yeni akış: belge, öğrencinin sistemde girdiği ve indirdiği form sürümüyle doğrulanır
            from app.formlar.islemler import form_turu, surum_degerleri

            beklenen = surum_degerleri(db, belge.basvuru_id, form_turu(belge.basvuru, belge.tur), belge.form_surumu)
            tanim = dogrulama_tanimi(tanim, beklenen or {})
        anahtar = onbellek_anahtari(belge.ozet, tanim, okuyucu)
    onceki = db.scalar(select(Okuma).where(Okuma.onbellek_anahtari == anahtar).order_by(Okuma.id).limit(1))
    if onceki is not None:
        db.add(Okuma(
            belge_id=belge.id, saglayici=onceki.saglayici, model=onceki.model, onbellek_anahtari=anahtar,
            onbellekten=True, veri=onceki.veri, duzeltmeler={}, zaman=saat.simdi(),
        ))
        belge.okuma_durumu = OkumaDurumu.okundu.value
        islem_yaz(db, "okundu", kullanici_id=None, basvuru_id=belge.basvuru_id, belge_id=belge.id,
                  neden="Aynı dosya aynı ayarlarla daha önce okunmuştu; önceki okuma kullanıldı.")
        return

    yeniden_dk = yapilandirma().okuma_yeniden_deneme_dk
    try:
        icerik = dosya_oku(belge.dosya_adi)
        okunacak = OkunacakBelge(icerik, belge.mime_turu)
        sonuc = okuyucu.defter_oku(okunacak) if tanim is None else ikinci_bakis.iki_bakisla_oku(
            okuyucu, okunacak, tanim, belge_esigi(db, belge.basvuru))
    except (ServisHatasi, GunlukSinirDoldu) as e:
        belge.okuma_durumu = OkumaDurumu.okuma_bekliyor.value
        belge.sonraki_deneme = saat.simdi() + timedelta(minutes=yeniden_dk)
        belge.okuma_hatasi = str(e)[:500]
        islem_yaz(db, "okuma_bekliyor", kullanici_id=None, basvuru_id=belge.basvuru_id, belge_id=belge.id,
                  neden=f"Okuma servisine ulaşılamadı; {yeniden_dk} dakika sonra yeniden denenecek.")
        return
    except (OkumaHatasi, OSError, DosyaHatasi) as e:
        belge.okuma_durumu = OkumaDurumu.hata.value
        belge.okuma_hatasi = str(e)[:500]
        islem_yaz(db, "okuma_hatasi", kullanici_id=None, basvuru_id=belge.basvuru_id, belge_id=belge.id,
                  neden=str(e)[:500])
        return

    db.add(Okuma(
        belge_id=belge.id, saglayici=sonuc.saglayici, model=sonuc.model, onbellek_anahtari=anahtar,
        onbellekten=False, veri=sonuc.veri, duzeltmeler={}, giris_token=sonuc.giris_token,
        cikis_token=sonuc.cikis_token, zaman=saat.simdi(),
    ))
    belge.okuma_durumu = OkumaDurumu.okundu.value
    belge.okuma_hatasi = None
    islem_yaz(db, "okundu", kullanici_id=None, basvuru_id=belge.basvuru_id, belge_id=belge.id,
              neden=f"{sonuc.saglayici} / {sonuc.model}")


def _anahtar_var() -> bool:
    try:
        sifreleme.anahtar_denetle()
    except sifreleme.SifrelemeHatasi:
        return False
    return True


def bekleyenleri_isle(
    okuyucu: Okuyucu | None = None,
    oturum_yap: Callable[[], Session] = OturumYap,
    en_cok: int = 50,
    yalniz: int | None = None,
    son_an=None,
) -> int:
    """Sıradaki belgeleri okur. Kaç belge işlendiğini döndürür.
    yalniz: yalnızca bu numaralı belge. son_an: bu andan (saat.simdi()) sonra yeni belgeye başlanmaz."""
    if not _kilit.acquire(blocking=False):
        return 0                       # başka bir tur zaten çalışıyor
    try:
        islenen = 0
        okuyucu = okuyucu or okuyucu_olustur()
        while islenen < en_cok:
            if son_an is not None and saat.simdi() >= son_an:
                break
            with oturum_yap() as db:
                belge = _siradaki(db, yalniz)
                if belge is None:
                    break
                belge_id = belge.id
                try:
                    bir_belge_oku(db, belge, okuyucu)
                    db.flush()
                    if belge.okuma_durumu == OkumaDurumu.okuma_bekliyor.value and not _anahtar_var():
                        # Şifreleme anahtarı yok: girilen form bilgileri de çözülemez, kontroller sonra
                        db.commit()
                        islenen += 1
                        continue
                    db.refresh(belge.basvuru, ["belgeler"])
                    if belge.tur in staj_sonu.TURLER:
                        staj_sonu.yeniden_kontrol(db, belge.basvuru, None, f"{staj_sonu.ADLAR[belge.tur]} okundu.")
                    else:
                        yeniden_kontrol(db, belge.basvuru, None, f"{belge.tur} okuması bitti.")
                    db.commit()
                except Exception:
                    db.rollback()
                    gunluk.exception("Belge %s okunurken beklenmeyen hata", belge_id)
                    db.execute(update(Belge).where(Belge.id == belge_id).values(
                        okuma_durumu=OkumaDurumu.hata.value, okuma_hatasi="Beklenmeyen hata."))
                    db.commit()
            islenen += 1
        return islenen
    finally:
        _kilit.release()


# --- zamanlayıcı ---------------------------------------------------------------------

_zamanlayici = None


def zamanlayiciyi_baslat() -> None:
    """Uygulama açılınca çalışır: yarım kalanları kurtarır, kuyruğa düzenli bakar."""
    global _zamanlayici
    ayar = yapilandirma()
    if not ayar.okuma_zamanlayici or ayar.istekte_calisir or _zamanlayici is not None:
        return
    from apscheduler.schedulers.background import BackgroundScheduler

    kurtarilan = yarim_kalanlari_kurtar()
    if kurtarilan:
        gunluk.info("Yarım kalan %s okuma yeniden sıraya alındı.", kurtarilan)
    _zamanlayici = BackgroundScheduler(timezone="UTC")
    _zamanlayici.add_job(
        bekleyenleri_isle, "interval", seconds=ayar.okuma_kuyruk_aralik_sn, id="okuma_kuyrugu",
        max_instances=1, coalesce=True, next_run_time=saat.simdi(),
    )
    _zamanlayici.start()


def zamanlayiciyi_durdur() -> None:
    global _zamanlayici
    if _zamanlayici is not None:
        _zamanlayici.shutdown(wait=False)
        _zamanlayici = None


def hemen_calistir(belge_id: int | None = None) -> None:
    """Yeni belge yüklenince kuyruğu beklemeden bir tur çalıştırır (zamanlayıcı açıksa).
    ARKA_PLAN=istek ise (zamanlayıcı yok) yüklenen belge bu çağrının içinde okunur."""
    if yapilandirma().istekte_calisir:
        if belge_id is not None:
            bekleyenleri_isle(en_cok=1, yalniz=belge_id)
        return
    if _zamanlayici is not None:
        _zamanlayici.add_job(bekleyenleri_isle, id="okuma_hemen", replace_existing=True,
                             max_instances=1, next_run_time=saat.simdi())
