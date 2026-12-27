"""Ne zaman hangi mesaj gider (güncel_ayarlar 10. ve 12. bölüm; 19 Aralık 2026 kararları).

Eksik mesajı ve hatırlatmalar:
- Eksik sayılan başvuru: Eksik var, Onay bekliyor, Düzeltme istendi ve en az bir belgesi olan Taslak.
- Öğrenci ekrandayken eksik ekranda görünür, mesaj gitmez. "Çıkış yap"a basınca hemen, basmazsa son
  işleminden 30 dakika sonra (.env) ilk mesaj gider. Bütün eksikler tek mesajdadır.
- Sonra hatirlatma_araligi_gun (2) günde bir, en çok en_cok_hatirlatma (3) hatırlatma gider. Her mesaj
  o günkü eksik listesini taşır; liste değişince sayaç sıfırlanmaz.
- Son hatırlatmadan bir aralık sonra öğrenci hâlâ eksikteyse başvuru hocaya düşer: durum değişmez,
  hocanın listesinde "3 hatırlatmaya rağmen eksik" yazar, hocaya mesaj gitmez.
- Başvuru komisyondan öğrenciye geri dönerse (panel değişikliği, düzeltme isteği) yeni tur başlar
  (basvurular.eksik_turu); sayaç baştan. Bu turların ilk mesajı panelin ya da hocanın kararının mesajıdır.

Takvim hatırlatmaları (günler panelden değişir), her biri bir kez:
- Staja 10 gün kala, onay gelmediyse: komisyona yaz.
- Staja 7 gün kala: tarih değişikliğini ya da vazgeçmeyi en az 5 gün önce dilekçeyle bildir.
- Staja 3 gün kala: SGK kaydını e-Devlet'ten kontrol et.
- Bitiş günü ve son teslimden 10 gün önce: defter, vlog ve sicil fişi (panelde açık olanlar).
  Yalnızca öğrencinin henüz teslim etmedikleri yazılır; hepsi geldiyse mesaj gitmez.

Staj bürosuna (hoca_kararlari 4. bölüm): SGK listesinin son günü (pazartesi başlayan staj için önceki
çarşamba) yaklaşınca, SGK_LISTESI_GUN_ONCE gün kala, SGK girişi işaretlenmemiş öğrencilerin listesi her
büro görevlisine bir kez gider (aynı son güne düşen öğrenciler tek mesajda).

Staj sonu: "Belgeler bekleniyor" durumunda yüklenen defterde öğrencinin düzelteceği sorun varsa eksik
mesajı ve hatırlatma düzeni aynen işler. Hiç yüklenmemiş belge için yalnızca takvim hatırlatması gider.
"""

import logging
from datetime import date, datetime, timedelta

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app import basvuru_islemleri as bi, demo, saat, staj_sonu
from app.bildirim import metinler
from app.bildirim.eksikler import EksikListesi, eksik_listesi, staj_sonu_listesi
from app.bildirim.gonderim import ayar, kuyruga_ekle
from app.modeller import Basvuru, BasvuruDurumu, Belge, Bildirim, Kullanici, Rol, StajTuru
from app.tarih import sgk_son_gun
from app.yapilandirma import yapilandirma

log = logging.getLogger("uvicorn.error")

EKSIK_DURUMLARI = {BasvuruDurumu.taslak, BasvuruDurumu.eksik_var, BasvuruDurumu.onay_bekliyor,
                   BasvuruDurumu.duzeltme_istendi, BasvuruDurumu.belgeler_bekleniyor}
ONAYSIZ = {BasvuruDurumu.taslak, BasvuruDurumu.eksik_var, BasvuruDurumu.onay_bekliyor,
           BasvuruDurumu.komisyonda, BasvuruDurumu.duzeltme_istendi}
ONAYLI = {BasvuruDurumu.onaylandi, BasvuruDurumu.buroda, BasvuruDurumu.stajda}
TESLIM_DURUMLARI = ONAYLI | {BasvuruDurumu.belgeler_bekleniyor}

HOCAYA_DUSTU_METNI = "{n} hatırlatmaya rağmen eksik"
# SGK listesi son gününden kaç gün önce büroya yazılır (kendi kararım; kurallarda gün yok)
SGK_LISTESI_GUN_ONCE = 2
SGK_BEKLEYEN = (BasvuruDurumu.onaylandi.value, BasvuruDurumu.buroda.value)


def donem_adi(basvuru: Basvuru) -> str:
    tur = "yaz stajı" if basvuru.staj_turu == StajTuru.yaz.value else "dönem içi stajı"
    return f"{basvuru.donem.yil} {tur}"


def eksikte_mi(db: Session, basvuru: Basvuru) -> bool:
    durum = BasvuruDurumu(basvuru.durum)
    if durum not in EKSIK_DURUMLARI:
        return False
    if durum == BasvuruDurumu.belgeler_bekleniyor:
        return staj_sonu.defter_sorunlu(db, basvuru)
    if durum == BasvuruDurumu.taslak:
        return db.scalar(select(Belge.id).where(Belge.basvuru_id == basvuru.id).limit(1)) is not None
    return True


def _anahtar(basvuru: Basvuru, sira: int) -> str:
    return f"eksik:{basvuru.id}:{basvuru.eksik_turu}:{sira}"


def _turun_mesajlari(db: Session, basvuru: Basvuru) -> list[Bildirim]:
    """Bu eksik turunun mesajları, sıraya göre (0: ilk mesaj, 1..: hatırlatmalar)."""
    on_ek = f"eksik:{basvuru.id}:{basvuru.eksik_turu}:"
    mesajlar = db.scalars(select(Bildirim).where(Bildirim.anahtar.like(on_ek + "%"))).all()
    return sorted(mesajlar, key=lambda b: int(b.anahtar.rsplit(":", 1)[1]))


def _ayrinti(liste: EksikListesi, sira: int, basvuru: Basvuru) -> dict:
    return {"maddeler": liste.maddeler, "hatirlatma": sira, "eksik_turu": basvuru.eksik_turu}


def eksik_mesaji(db: Session, basvuru: Basvuru, sira: int) -> Bildirim | None:
    """Eksik mesajını (sira 0) ya da hatırlatmayı yazar. Yapılacak eksik yoksa mesaj yok."""
    sonda = basvuru.durum == BasvuruDurumu.belgeler_bekleniyor.value
    liste = staj_sonu_listesi(db, basvuru) if sonda else eksik_listesi(db, basvuru)
    if not liste.var:
        return None
    en_cok = ayar(db, basvuru.donem_id, "en_cok_hatirlatma", 3)
    metni_yaz = metinler.staj_sonu_eksik if sonda else metinler.eksik
    konu, metin = metni_yaz(basvuru.ogrenci.ad_soyad, liste.hepsi(), sira, en_cok)
    return kuyruga_ekle(db, kullanici=basvuru.ogrenci, basvuru=basvuru, tur="eksik" if sira == 0 else "hatirlatma",
                        anahtar=_anahtar(basvuru, sira), konu=konu, metin=metin,
                        ayrinti=_ayrinti(liste, sira, basvuru))


def _ogrencinin_eksikleri(db: Session, ogrenci: Kullanici) -> list[Basvuru]:
    basvurular = db.scalars(select(Basvuru).where(
        Basvuru.ogrenci_id == ogrenci.id, Basvuru.durum.in_([d.value for d in EKSIK_DURUMLARI]),
    ).order_by(Basvuru.id)).all()
    return [b for b in basvurular if eksikte_mi(db, b)]


def cikis_yapti(db: Session, ogrenci: Kullanici) -> int:
    """Öğrenci "Çıkış yap"a bastı: eksikli başvurusu varsa ilk mesaj hemen gider."""
    if ogrenci.rol != Rol.ogrenci:
        return 0
    return sum(eksik_mesaji(db, b, 0) is not None for b in _ogrencinin_eksikleri(db, ogrenci))


def cikanlari_isle(db: Session, simdi: datetime) -> int:
    """Son işleminden bu yana bekleme süresi geçmiş öğrencilerin eksik mesajı (bu turda gitmediyse)."""
    sinir = simdi - timedelta(minutes=yapilandirma().bildirim_cikis_bekleme_dk)
    basvurular = db.scalars(select(Basvuru).join(Kullanici, Kullanici.id == Basvuru.ogrenci_id).where(
        Basvuru.durum.in_([d.value for d in EKSIK_DURUMLARI]),
        or_(Kullanici.son_islem.is_(None), Kullanici.son_islem < sinir),
    ).order_by(Basvuru.id)).all()
    sayi = 0
    for b in basvurular:
        if eksikte_mi(db, b) and not _turun_mesajlari(db, b):
            sayi += eksik_mesaji(db, b, 0) is not None
    return sayi


def _son_mesaj(db: Session, basvuru: Basvuru) -> Bildirim | None:
    mesajlar = _turun_mesajlari(db, basvuru)
    return mesajlar[-1] if mesajlar else None


def _sira(b: Bildirim) -> int:
    return int(b.anahtar.rsplit(":", 1)[1])


def hatirlatmalari_isle(db: Session, bugun: date) -> int:
    """İlk mesajı gitmiş, hâlâ eksik olan başvurulara aralık dolunca hatırlatma."""
    basvurular = db.scalars(select(Basvuru).where(
        Basvuru.durum.in_([d.value for d in EKSIK_DURUMLARI])).order_by(Basvuru.id)).all()
    sayi = 0
    for b in basvurular:
        son = _son_mesaj(db, b)
        if son is None or not eksikte_mi(db, b):
            continue
        aralik = ayar(db, b.donem_id, "hatirlatma_araligi_gun", 2)
        en_cok = ayar(db, b.donem_id, "en_cok_hatirlatma", 3)
        if _sira(son) < en_cok and bugun >= son.gun + timedelta(days=aralik):
            sayi += eksik_mesaji(db, b, _sira(son) + 1) is not None
    return sayi


def hocaya_dustu_mu(db: Session, basvuru: Basvuru, bugun: date | None = None) -> str | None:
    """Son hatırlatmadan bir aralık geçti ve öğrenci hâlâ eksikteyse hocanın listesindeki yazı."""
    if not eksikte_mi(db, basvuru):
        return None
    son = _son_mesaj(db, basvuru)
    en_cok = ayar(db, basvuru.donem_id, "en_cok_hatirlatma", 3)
    if son is None or _sira(son) < en_cok:
        return None
    aralik = ayar(db, basvuru.donem_id, "hatirlatma_araligi_gun", 2)
    if (bugun or saat.bugun()) < son.gun + timedelta(days=aralik):
        return None
    return HOCAYA_DUSTU_METNI.format(n=en_cok)


# --- hocanın kararı ve panel değişikliği ----------------------------------------------


def karar_bildirimi(db: Session, basvuru: Basvuru, karar: str, notu: str | None) -> Bildirim | None:
    """Hocanın kararı. Düzeltme isteği yeni eksik turunun ilk mesajıdır (sonra hatırlatma düzeni)."""
    ad = basvuru.ogrenci.ad_soyad
    if karar == "onayla":
        konu, metin = metinler.karar_onay(ad, donem_adi(basvuru), basvuru.baslangic, basvuru.bitis)
        anahtar, tur = f"karar:{basvuru.id}:{basvuru.eksik_turu}:onay", "karar_onay"
    elif karar == "duzeltme":
        konu, metin = metinler.karar_duzeltme(ad, notu or "")
        anahtar, tur = _anahtar(basvuru, 0), "karar_duzeltme"
    elif karar == "reddet":
        konu, metin = metinler.karar_ret(ad, notu or "")
        anahtar, tur = f"karar:{basvuru.id}:{basvuru.eksik_turu}:ret", "karar_ret"
    else:
        raise ValueError(karar)
    return kuyruga_ekle(db, kullanici=basvuru.ogrenci, basvuru=basvuru, tur=tur, anahtar=anahtar,
                        konu=konu, metin=metin, ayrinti={"eksik_turu": basvuru.eksik_turu})


def defter_duzeltme_bildirimi(db: Session, basvuru: Basvuru) -> Bildirim | None:
    """Komisyon defterde düzeltme istedi: öğrenciye tek mesaj (gerekçe komisyonun kendi yazısı)."""
    konu, metin = metinler.defter_duzeltme(basvuru.ogrenci.ad_soyad, basvuru.defter_duzeltme or "")
    return kuyruga_ekle(db, kullanici=basvuru.ogrenci, basvuru=basvuru, tur="defter_duzeltme",
                        anahtar=f"defter_duzeltme:{basvuru.id}:{basvuru.defter_duzeltme_zamani.isoformat()}",
                        konu=konu, metin=metin)


def staj_sonucu_bildirimi(db: Session, basvuru: Basvuru) -> Bildirim | None:
    """Komisyon stajı kapattı: öğrenciye sonuç."""
    ad = basvuru.ogrenci.ad_soyad
    if basvuru.staj_sonucu == "basarili":
        konu, metin = metinler.staj_basarili(ad, basvuru.kabul_gun or 0, basvuru.sonuc_notu)
    else:
        konu, metin = metinler.staj_basarisiz(ad, basvuru.sonuc_notu or "")
    return kuyruga_ekle(db, kullanici=basvuru.ogrenci, basvuru=basvuru, tur=f"staj_{basvuru.staj_sonucu}",
                        anahtar=f"staj_sonucu:{basvuru.id}", konu=konu, metin=metin)


def panel_bildirimi(db: Session, basvuru: Basvuru) -> Bildirim | None:
    """Panel değişikliğiyle "Eksik var"a dönen başvuru: yeni turun ilk mesajı."""
    liste = eksik_listesi(db, basvuru)
    if not liste.var:
        return None
    konu, metin = metinler.panel_eksik(basvuru.ogrenci.ad_soyad, liste.hepsi())
    return kuyruga_ekle(db, kullanici=basvuru.ogrenci, basvuru=basvuru, tur="panel_eksik",
                        anahtar=_anahtar(basvuru, 0), konu=konu, metin=metin, ayrinti=_ayrinti(liste, 0, basvuru))


def panel_staj_sonu_bildirimi(db: Session, basvuru: Basvuru) -> Bildirim | None:
    """Panelde eklenen staj sonu şartıyla "Belgeler bekleniyor"a dönen başvuru."""
    liste = staj_sonu_listesi(db, basvuru)
    if not liste.var:
        return None
    konu, metin = metinler.panel_staj_sonu(basvuru.ogrenci.ad_soyad, liste.hepsi())
    return kuyruga_ekle(db, kullanici=basvuru.ogrenci, basvuru=basvuru, tur="panel_eksik",
                        anahtar=_anahtar(basvuru, 0), konu=konu, metin=metin, ayrinti=_ayrinti(liste, 0, basvuru))


# --- takvim hatırlatmaları -------------------------------------------------------------


def _takvim_mesaji(db: Session, b: Basvuru, tur: str, anahtar: str, mesaj: tuple[str, str] | None) -> int:
    if mesaj is None:
        return 0
    konu, metin = mesaj
    return kuyruga_ekle(db, kullanici=b.ogrenci, basvuru=b, tur=tur, anahtar=anahtar, konu=konu,
                        metin=metin) is not None


def takvim_hatirlatmalari(db: Session, bugun: date) -> int:
    durumlar = [d.value for d in ONAYSIZ | TESLIM_DURUMLARI]
    basvurular = db.scalars(select(Basvuru).where(Basvuru.durum.in_(durumlar)).order_by(Basvuru.id)).all()
    sayi = 0
    for b in basvurular:
        durum, d, ad = BasvuruDurumu(b.durum), b.donem_id, b.ogrenci.ad_soyad
        kalan = (b.baslangic - bugun).days
        if durum in ONAYSIZ and 0 < kalan <= ayar(db, d, "hatirlatma_onay_gun_kala", 10):
            sayi += _takvim_mesaji(db, b, "hatirlatma_onay", f"onay:{b.id}:{b.baslangic}",
                                   metinler.hatirlatma_onay(ad, b.baslangic))
        if durum in ONAYLI and 0 < kalan <= ayar(db, d, "hatirlatma_dilekce_gun_kala", 7):
            sayi += _takvim_mesaji(db, b, "hatirlatma_dilekce", f"dilekce:{b.id}:{b.baslangic}",
                                   metinler.hatirlatma_dilekce(ad, b.baslangic, ayar(db, d, "dilekce_en_az_gun", 5)))
        if durum in ONAYLI and 0 < kalan <= ayar(db, d, "hatirlatma_sgk_gun_kala", 3):
            sayi += _takvim_mesaji(db, b, "hatirlatma_sgk", f"sgk:{b.id}:{b.baslangic}",
                                   metinler.hatirlatma_sgk(ad, b.baslangic))
        if durum not in TESLIM_DURUMLARI:
            continue
        son_teslim = bi.son_teslim_gunu(db, b)
        if son_teslim is None:
            continue
        s = staj_sonu.hesapla(db, b, bugun)
        bekleyenler = dict(
            defter=s.istenen.defter and not s.defter_teslim, vlog=s.istenen.vlog and not s.vlog_teslim,
            sicil=s.istenen.sicil and not s.sicil_teslim, dekont=s.istenen.dekont and not s.dekont_teslim)
        once = ayar(db, d, "hatirlatma_teslim_gun_once", 10)
        if bugun == b.bitis:          # metin "stajın bugün bitiyor" der; yalnızca o gün
            sayi += _takvim_mesaji(db, b, "hatirlatma_teslim", f"teslim:{b.id}:{b.bitis}:1",
                                   metinler.hatirlatma_teslim(ad, b.bitis, son_teslim, **bekleyenler))
        kalan_teslim = (son_teslim - bugun).days
        if bugun > b.bitis and 0 <= kalan_teslim <= once:
            sayi += _takvim_mesaji(db, b, "hatirlatma_teslim", f"teslim:{b.id}:{b.bitis}:2",
                                   metinler.hatirlatma_teslim(ad, b.bitis, son_teslim, **bekleyenler,
                                                              kalan_gun=kalan_teslim))
    return sayi


def sgk_listesi_hatirlatmasi(db: Session, bugun: date) -> int:
    basvurular = db.scalars(select(Basvuru).where(Basvuru.durum.in_(SGK_BEKLEYEN))).all()
    gruplar: dict[date, list[Basvuru]] = {}
    for b in basvurular:
        son = sgk_son_gun(b.baslangic)
        if 0 <= (son - bugun).days <= SGK_LISTESI_GUN_ONCE:
            gruplar.setdefault(son, []).append(b)
    if not gruplar:
        return 0
    burolar = db.scalars(select(Kullanici).where(Kullanici.rol == Rol.buro).order_by(Kullanici.id)).all()
    sayi = 0
    for son, liste in sorted(gruplar.items()):
        liste.sort(key=lambda b: (b.ogrenci.ogrenci_no or "", b.id))
        for buro in burolar:
            # Demo başvuruları yalnız demo bürosuna, gerçekler yalnız gerçek büroya
            dunya = [b for b in liste if demo.ayni_dunya(buro, b.ogrenci)]
            if not dunya:
                continue
            ogrenciler = [(b.ogrenci.ad_soyad or "", b.ogrenci.ogrenci_no or "", b.baslangic) for b in dunya]
            konu, metin = metinler.sgk_listesi(buro.ad_soyad, son, ogrenciler)
            sayi += kuyruga_ekle(db, kullanici=buro, tur="sgk_listesi", anahtar=f"sgk_listesi:{son}:{buro.id}",
                                 konu=konu, metin=metin, ayrinti={"basvurular": [b.id for b in dunya]}) is not None
    return sayi


# --- bir tur ---------------------------------------------------------------------------


def tur_calistir(db: Session, simdi: datetime | None = None, bugun: date | None = None) -> dict:
    """Zamanlayıcının her turda yaptığı iş. Kaç kez çalışırsa çalışsın her mesaj bir kez yazılır."""
    simdi, bugun = simdi or saat.simdi(), bugun or saat.bugun()
    biten = staj_sonu.gunu_gelenleri_isle(db, bugun)      # önce durumlar, sonra mesajlar
    sonuc = {"biten_staj": biten, "eksik": cikanlari_isle(db, simdi), "hatirlatma": hatirlatmalari_isle(db, bugun),
             "takvim": takvim_hatirlatmalari(db, bugun), "sgk_listesi": sgk_listesi_hatirlatmasi(db, bugun)}
    db.commit()
    return sonuc


__all__ = ["cikis_yapti", "eksik_mesaji", "hocaya_dustu_mu", "karar_bildirimi", "panel_bildirimi",
           "panel_staj_sonu_bildirimi", "tur_calistir"]
