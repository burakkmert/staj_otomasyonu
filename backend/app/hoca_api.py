"""Hoca uç noktaları: başvuru listesi, başvuru inceleme, karar, kilit, talepler, OBS işareti.

Ekranlar (docs/taslaklar): 5 başvurular, 6 başvuru inceleme. Sayfalar frontend/src/sayfalar/hoca.

Kim ne yapar (23 Aralık 2026 kararı):
- Komisyon (başkan ve üye): her şeyi görür, belgeyi açar, "İncelemeye aldım" der (başvuru kilitlenir),
  onaylar, düzeltme ister, reddeder, iptal ve tarih değişikliği taleplerine karar verir. Birinin
  kararı yeterlidir.
- Yalnızca başkan: geç başvuruya istisna tanır (öğrenci görmez); yönetim paneli (app.panel_api).
- Danışman: yalnızca tamamlanan stajları görür, "OBS'ye işlendi" işaretler. Belge açamaz.
- Staj bürosu: onaylanan başvuruları görür (EK-3 Excel ve SGK işareti app.toplu_api'de). Belge açamaz.
- Öğrenci: bu uçların hiçbirine giremez (403).

Her karar ve istisna işlem kaydına kim, ne zaman, neden bilgisiyle yazılır.
"""

from datetime import date

from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app import ayarlar, basvuru_islemleri as bi, belge_dosyasi, demo, denetim_raporu, okuma_isi, saat, staj_sonu, talepler
from app.basvuru_api import basvuru_detay, dosya_oku, gizli_ek3
from app.bildirim.gonderim import KANAL_ADLARI
from app.bildirim.kurallar import (
    defter_duzeltme_bildirimi, hocaya_dustu_mu, karar_bildirimi, staj_sonucu_bildirimi,
)
from app.bildirim.zamanlayici import hemen_gonder
from app.giris import rol_gerekli
from app.kontroller import etiket
from app.modeller import (
    OGRENCIDE_DURUMLAR,
    Basvuru,
    BasvuruDurumu,
    Belge,
    Bildirim,
    Donem,
    IslemKaydi,
    KOMISYON_ROLLERI,
    KontrolSonucuKaydi,
    Kullanici,
    Rol,
    Talep,
)
from app.tarih import TakvimEksikHatasi, sgk_son_gun
from app.veritabani import db_oturumu

router = APIRouter(prefix="/api/hoca")

HOCA_ROLLERI = (Rol.baskan, Rol.uye, Rol.danisman, Rol.buro)
HOCA = rol_gerekli(*HOCA_ROLLERI)
KOMISYON = rol_gerekli(*KOMISYON_ROLLERI)
BASKAN = rol_gerekli(Rol.baskan)
DANISMAN = rol_gerekli(Rol.danisman)

ROL_METINLERI = {
    Rol.ogrenci: "Öğrenci", Rol.baskan: "Komisyon başkanı", Rol.uye: "Komisyon üyesi", Rol.danisman: "Danışman",
    Rol.buro: "Staj bürosu",
}

# Listedeki sekmeler: hangi durumlar hangi sekmede görünür
SEKMELER = {
    "bekleyen": {BasvuruDurumu.komisyonda},
    "ogrencide": set(OGRENCIDE_DURUMLAR),
    "onaylanan": {BasvuruDurumu.onaylandi, BasvuruDurumu.buroda, BasvuruDurumu.stajda,
                  BasvuruDurumu.tamamlandi},
    "staj_sonu": {BasvuruDurumu.belgeler_bekleniyor, BasvuruDurumu.degerlendirmede},
    "reddedilen": {BasvuruDurumu.reddedildi, BasvuruDurumu.iptal},
}
SEKME_ADLARI = {"bekleyen": "Bekleyen", "ogrencide": "Öğrencide", "onaylanan": "Onaylanan",
                "staj_sonu": "Staj sonu", "reddedilen": "Reddedilen"}

# Rolün görebildiği başvuru durumları (komisyon hepsini görür)
GORUNEN_DURUMLAR = {
    Rol.buro: SEKMELER["onaylanan"],
    Rol.danisman: {BasvuruDurumu.tamamlandi},
}


def komisyon_mu(kullanici: Kullanici) -> bool:
    return kullanici.rol in KOMISYON_ROLLERI


def gorebilir_mi(kullanici: Kullanici, basvuru: Basvuru) -> bool:
    if not demo.ayni_dunya(kullanici, basvuru.ogrenci):
        return False
    durumlar = GORUNEN_DURUMLAR.get(kullanici.rol)
    if kullanici.rol == Rol.danisman and basvuru.staj_sonucu != "basarili":
        return False            # danışman yalnızca başarıyla kapanan stajı görür (OBS'ye işler)
    return durumlar is None or BasvuruDurumu(basvuru.durum) in durumlar

KARARLAR = {
    "onayla": (BasvuruDurumu.onaylandi, "Başvuru onaylandı."),
    "duzeltme": (BasvuruDurumu.duzeltme_istendi, "Düzeltme istendi."),
    "reddet": (BasvuruDurumu.reddedildi, "Başvuru reddedildi."),
}


def _hoca_basvurusu(db: Session, basvuru_id: int, kullanici: Kullanici) -> Basvuru:
    basvuru = db.get(Basvuru, basvuru_id)
    if basvuru is None or not demo.ayni_dunya(kullanici, basvuru.ogrenci):
        raise HTTPException(404, "Başvuru bulunamadı.")
    return basvuru


def _okunan(basvuru: Basvuru, tur: str, alan: str) -> str | None:
    """Belgedeki bir bilginin geçerli değeri (öğrencinin düzeltmesi varsa o); kontrol çalıştırmadan."""
    belge = bi.gecerli_belgeler(basvuru).get(tur)
    okuma = belge.okuma if belge else None
    if okuma is None:
        return None
    duzeltme = (okuma.duzeltmeler or {}).get(alan)
    if duzeltme:
        return duzeltme.get("deger")
    return ((okuma.veri or {}).get("alanlar") or {}).get(alan, {}).get("deger")


def _duzeltilen_alanlar(basvuru: Basvuru) -> list[str]:
    cikti = []
    for tur, belge in bi.gecerli_belgeler(basvuru).items():
        # Defterdeki "yanlış okunmuş" 38-40'ın kendi yazısında görünür
        # Sistemde doldurulan formda "yanlış okunmuş" itirazı 56. maddenin yazısında görünür
        if belge.okuma is not None and tur not in staj_sonu.TURLER:
            cikti += [f"{tur}: {etiket(a)}" for a, d in (belge.okuma.duzeltmeler or {}).items()
                      if not (isinstance(d, dict) and d.get("itiraz"))]
    return cikti


def _liste_satiri(db: Session, basvuru: Basvuru, komisyon: bool) -> dict:
    sonuclar = db.scalars(select(KontrolSonucuKaydi).where(
        KontrolSonucuKaydi.basvuru_id == basvuru.id, KontrolSonucuKaydi.sonuc == "hocaya_duser",
    ).order_by(KontrolSonucuKaydi.madde_no)).all()
    if not komisyon:        # sicil fişi gizlidir
        sonuclar = [s for s in sonuclar if s.madde_no not in staj_sonu.SICIL_MADDELERI]
    dikkat = [f"{a} bilgisini öğrenci düzeltti" for a in _duzeltilen_alanlar(basvuru)]
    istisna = basvuru.gec_istisna_zamani is not None
    # Geç başvuruya istisna tanındıysa 54. maddenin uyarısı işaret sayılmaz
    dikkat += [s.mesaj for s in sonuclar if s.dikkat and s.mesaj and not (istisna and s.madde_no == 54)]
    if db.scalar(select(Talep.id).where(Talep.basvuru_id == basvuru.id, Talep.durum == "bekliyor").limit(1)):
        dikkat.append("Öğrencinin talebi bekliyor")
    hatirlatma = hocaya_dustu_mu(db, basvuru)
    if hatirlatma:
        dikkat.append(hatirlatma)
    rutin = [s.mesaj for s in sonuclar if not s.dikkat and s.mesaj]
    if istisna:
        rutin.append("Geç başvuru: komisyon istisna tanıdı.")
    ogrenci = basvuru.ogrenci
    return {
        "id": basvuru.id,
        # Okul e-postasıyla hiç girmemiş (yalnızca kişisel e-postayla giren) öğrenci: bilgi, engel değil
        "ogrenci": {"ad_soyad": ogrenci.ad_soyad, "ogrenci_no": ogrenci.ogrenci_no,
                    "okul_dogrulandi": ogrenci.okul_dogrulandi},
        "donem": {"id": basvuru.donem_id, "yil": basvuru.donem.yil, "staj_turu": basvuru.donem.staj_turu.value},
        "kacinci_staj": basvuru.kacinci_staj,
        "baslangic": basvuru.baslangic, "bitis": basvuru.bitis, "cumartesi": basvuru.cumartesi,
        "sgk_son_gun": sgk_son_gun(basvuru.baslangic),
        "isyeri": _okunan(basvuru, "EK-1", "isyeri_adi"),
        "durum": basvuru.durum, "durum_metni": bi.DURUM_METINLERI[basvuru.durum],
        "gonderim_zamani": basvuru.gonderim_zamani,
        "incelemede": basvuru.incelemeye_alinma is not None,
        "obs_islendi": basvuru.obs_islendi,
        "staj_sonucu": basvuru.staj_sonucu,
        "kabul_gun": basvuru.kabul_gun,
        "isaretli": bool(dikkat),
        "dikkat": dikkat,
        "rutin": rutin,
    }


@router.get("/basvurular")
def basvurular(
    sekme: str = "bekleyen", ogrenci: str = "", donem_id: int | None = None,
    kullanici: Kullanici = Depends(HOCA), db: Session = Depends(db_oturumu),
) -> dict:
    """İşaretli (dikkat isteyen) başvurular üstte. Durum sekmesine, öğrenci adına ya da numarasına
    ve döneme göre süzülür."""
    if sekme not in SEKMELER and sekme != "hepsi":
        raise HTTPException(422, "Bilinmeyen sekme.")
    donemler = db.scalars(select(Donem).order_by(Donem.yil.desc(), Donem.staj_turu)).all()
    sorgu = select(Basvuru).join(Kullanici, Kullanici.id == Basvuru.ogrenci_id)
    if donem_id is not None:
        sorgu = sorgu.where(Basvuru.donem_id == donem_id)
    aranan = ogrenci.strip()
    if aranan:
        sorgu = sorgu.where(or_(Kullanici.ad_soyad.ilike(f"%{aranan}%"), Kullanici.ogrenci_no.ilike(f"%{aranan}%")))
    hepsi = [b for b in db.scalars(sorgu.order_by(Basvuru.id)).all() if gorebilir_mi(kullanici, b)]

    sayilar = {s: sum(BasvuruDurumu(b.durum) in d for b in hepsi) for s, d in SEKMELER.items()}
    secili = hepsi if sekme == "hepsi" else [b for b in hepsi if BasvuruDurumu(b.durum) in SEKMELER[sekme]]

    satirlar = [_liste_satiri(db, b, komisyon_mu(kullanici)) for b in secili]
    # İşaretliler üstte; sonra gönderim sırası (önce gönderen önce)
    satirlar.sort(key=lambda s: (
        not s["isaretli"],
        s["gonderim_zamani"].timestamp() if s["gonderim_zamani"] else float("inf"),
        s["id"],
    ))
    return {
        "sekme": sekme,
        "sekmeler": [{"ad": s, "metin": SEKME_ADLARI[s], "sayi": sayilar[s]} for s in SEKMELER],
        "donemler": [{"id": d.id, "yil": d.yil, "staj_turu": d.staj_turu.value, "kapanis": d.kapanis,
                      "acilis": d.acilis} for d in donemler],
        "basvurular": satirlar,
        "karar_verebilir": komisyon_mu(kullanici),
    }


def _gecmis(db: Session, basvuru: Basvuru) -> list[dict]:
    """Durum geçişleri ve kararlar: kim, ne zaman, neden."""
    kayitlar = db.execute(
        select(IslemKaydi, Kullanici).outerjoin(Kullanici, Kullanici.id == IslemKaydi.kullanici_id)
        .where(IslemKaydi.basvuru_id == basvuru.id, IslemKaydi.islem.in_(("durum", "gec_istisna", "incelemeye_alindi", "geri_cekildi", "talep",
                                                                      "talep_karari", "obs_islendi",
                                                                      "defter_duzeltme_istendi", "zarf_teslim")))
        .order_by(IslemKaydi.zaman, IslemKaydi.id)
    ).all()
    return [{
        "islem": k.islem,
        "eski": bi.DURUM_METINLERI.get(k.eski, k.eski) if k.islem == "durum" else k.eski,
        "yeni": bi.DURUM_METINLERI.get(k.yeni, k.yeni) if k.islem == "durum" else k.yeni,
        "neden": k.neden, "zaman": k.zaman,
        "kim": "Sistem" if u is None else (u.ad_soyad or u.eposta),
        "rol": None if u is None else ROL_METINLERI[u.rol],
    } for k, u in kayitlar]


@router.get("/basvurular/{basvuru_id}")
def basvuru_incele(basvuru_id: int, kullanici: Kullanici = Depends(HOCA),
                   db: Session = Depends(db_oturumu)) -> dict:
    basvuru = _hoca_basvurusu(db, basvuru_id, kullanici)
    if not gorebilir_mi(kullanici, basvuru):
        raise HTTPException(403, f"{ROL_METINLERI[kullanici.rol]} bu başvuruyu göremez.")
    baskan = kullanici.rol == Rol.baskan
    komisyon = komisyon_mu(kullanici)
    detay = basvuru_detay(db, basvuru, sicil_gorunur=komisyon)
    durum = bi.durum_hesapla(db, basvuru)
    ogrenci = basvuru.ogrenci
    belgeler = bi.gecerli_belgeler(basvuru)
    for tur, bilgi in detay["belgeler"].items():
        if bilgi is not None:
            bilgi["mime_turu"] = belgeler[tur].mime_turu
    return {
        **detay,
        # Sicil fişinin kendisi ve okunanları yalnızca komisyona gider
        "sicil_fisi": staj_sonu.sicil_bilgisi(db, basvuru) if komisyon and detay["staj_sonu"] else None,
        "ogrenci": {"ad_soyad": ogrenci.ad_soyad, "ogrenci_no": ogrenci.ogrenci_no, "eposta": ogrenci.eposta,
                    "telefon": ogrenci.telefon, "kisisel_eposta": ogrenci.kisisel_eposta,
                    "okul_dogrulandi": ogrenci.okul_dogrulandi},
        "donem": {"id": basvuru.donem_id, "yil": basvuru.donem.yil, "staj_turu": basvuru.donem.staj_turu.value},
        "ek3": gizli_ek3(bi.ek3_olustur(durum)),
        "gecmis": _gecmis(db, basvuru),
        "denetim_raporu": denetim_raporu.basvuru_raporu(db, basvuru),
        "belge_acabilir": komisyon,
        "karar_verebilir": komisyon and basvuru.durum == BasvuruDurumu.komisyonda.value,
        "incelemeye_alinabilir": (komisyon and basvuru.durum == BasvuruDurumu.komisyonda.value
                                  and basvuru.incelemeye_alinma is None),
        "inceleme_kilidi": _kilit_bilgisi(db, basvuru),
        "talep_karari_verebilir": komisyon,
        "obs_isaretlenebilir": (kullanici.rol == Rol.danisman and basvuru.durum == BasvuruDurumu.tamamlandi.value
                                and basvuru.obs_islendi is None),
        "obs": _obs_bilgisi(db, basvuru),
        "staj_sonucu": staj_sonu.sonuc_bilgisi(basvuru),
        "sonuc_verilebilir": komisyon and basvuru.durum == BasvuruDurumu.degerlendirmede.value,
        "defter_duzeltme_istenebilir": (komisyon and basvuru.durum in (
            BasvuruDurumu.belgeler_bekleniyor.value, BasvuruDurumu.degerlendirmede.value)
            and staj_sonu.DEFTER in bi.gecerli_belgeler(basvuru)),
        "staj_gunu": _staj_gunu(db, basvuru),
        "sgk_son_gun": sgk_son_gun(basvuru.baslangic),
        "gec_istisna": _istisna_bilgisi(db, basvuru),
        "istisna_taninabilir": baskan and detay["gec_basvuru"] and basvuru.gec_istisna_zamani is None,
        "bildirimler": _bildirimler(db, basvuru),
    }


BILDIRIM_TURLERI = {
    "eksik": "Eksik mesajı", "hatirlatma": "Eksik hatırlatması", "panel_eksik": "Yeni şart (panel)",
    "karar_onay": "Karar: onay", "karar_duzeltme": "Karar: düzeltme", "karar_ret": "Karar: ret",
    "hatirlatma_onay": "Onay gelmedi hatırlatması", "hatirlatma_dilekce": "Dilekçe hatırlatması",
    "hatirlatma_sgk": "SGK hatırlatması", "hatirlatma_teslim": "Teslim hatırlatması",
    "defter_duzeltme": "Defterde düzeltme", "staj_basarili": "Staj başarılı", "staj_basarisiz": "Staj başarısız",
}
BILDIRIM_DURUMLARI = {"bekliyor": "Gönderilecek", "gonderildi": "Gönderildi", "hata": "Gönderilemedi"}


def _bildirimler(db: Session, basvuru: Basvuru) -> list[dict]:
    """Öğrenciye bu başvuru için giden mesajlar (yeniden eskiye)."""
    return [{
        "id": b.id, "tur": b.tur, "tur_metni": BILDIRIM_TURLERI.get(b.tur, b.tur),
        "kanal": b.kanal, "kanal_metni": KANAL_ADLARI.get(b.kanal, b.kanal),
        "durum": b.durum, "durum_metni": BILDIRIM_DURUMLARI.get(b.durum, b.durum),
        "konu": b.konu, "metin": b.metin, "gun": b.gun, "olusturma": b.olusturma, "gonderim": b.gonderim,
        "hatirlatma": (b.ayrinti or {}).get("hatirlatma"), "yedek": (b.ayrinti or {}).get("yedek_kanal"),
    } for b in db.scalars(select(Bildirim).where(Bildirim.basvuru_id == basvuru.id).order_by(Bildirim.id.desc()))]


@router.get("/denetim-raporu.xlsx")
def denetim_raporu_indir(donem_id: int | None = None, kullanici: Kullanici = Depends(KOMISYON),
                         db: Session = Depends(db_oturumu)) -> Response:
    """Dönemdeki bütün başvurular için hocanın EK-1 maddelerine göre kararlar ve gerekçeler."""
    donem = db.get(Donem, donem_id) if donem_id is not None else \
        db.scalars(select(Donem).order_by(Donem.yil.desc(), Donem.id.desc())).first()
    if donem is None:
        raise HTTPException(404, "Dönem bulunamadı.")
    icerik = denetim_raporu.donem_excel(db, donem, kullanici)
    ad = f"denetim_raporu_{donem.yil}_{donem.staj_turu.value}.xlsx"
    return Response(icerik, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f'attachment; filename="{ad}"'})


class KararIstegi(BaseModel):
    karar: str
    gerekce: str | None = Field(default=None, max_length=2000)


@router.post("/basvurular/{basvuru_id}/karar")
def karar_ver(basvuru_id: int, istek: KararIstegi, kullanici: Kullanici = Depends(KOMISYON),
              db: Session = Depends(db_oturumu)) -> dict:
    """Onayla, düzeltme iste ya da reddet. Düzeltme ve ret için gerekçe zorunludur."""
    if istek.karar not in KARARLAR:
        raise HTTPException(422, "Karar onayla, duzeltme ya da reddet olmalı.")
    basvuru = _hoca_basvurusu(db, basvuru_id, kullanici)
    if basvuru.durum != BasvuruDurumu.komisyonda.value:
        raise HTTPException(409, f"Bu başvuru şu an \"{bi.DURUM_METINLERI[basvuru.durum]}\" durumunda; "
                                 "yalnızca komisyondaki başvuruya karar verilir.")
    gerekce = (istek.gerekce or "").strip()
    if istek.karar != "onayla" and not gerekce:
        raise HTTPException(422, "Düzeltme isterken ve reddederken gerekçe yazmalısınız; öğrenci bunu görecek.")
    yeni, metin = KARARLAR[istek.karar]
    bi.durum_degistir(db, basvuru, yeni, kullanici.id, gerekce or metin)
    karar_bildirimi(db, basvuru, istek.karar, gerekce or None)     # öğrenciye mesaj
    db.commit()
    hemen_gonder()
    return basvuru_incele(basvuru_id, kullanici, db)


# --- staj sonu: sicil fişi --------------------------------------------------------------


class ZarfIstegi(BaseModel):
    gun: date | None = None          # boş: işareti geri al


@router.put("/basvurular/{basvuru_id}/zarf")
def zarf(basvuru_id: int, istek: ZarfIstegi, kullanici: Kullanici = Depends(KOMISYON),
         db: Session = Depends(db_oturumu)) -> dict:
    """Öğrencinin elden getirdiği sicil fişi zarfının teslim alındığı gün."""
    basvuru = _hoca_basvurusu(db, basvuru_id, kullanici)
    try:
        staj_sonu.zarf_isaretle(db, basvuru, kullanici, istek.gun)
    except bi.IsKuraliHatasi as e:
        db.rollback()
        raise HTTPException(e.durum_kodu, str(e))
    db.commit()
    return basvuru_incele(basvuru_id, kullanici, db)


@router.post("/basvurular/{basvuru_id}/sicil-fisi", status_code=202)
async def sicil_fisi(basvuru_id: int, dosya: UploadFile = File(...), kullanici: Kullanici = Depends(KOMISYON),
                     db: Session = Depends(db_oturumu)) -> dict:
    """Zarftan çıkan sicil fişini yükler; okuma arka planda yapılır. Öğrenci bu belgeyi göremez."""
    basvuru = _hoca_basvurusu(db, basvuru_id, kullanici)
    try:
        staj_sonu.sicil_yuklenebilir_mi(db, basvuru)
        icerik = await dosya_oku(dosya, ayarlar.deger(db, basvuru.donem_id, "en_buyuk_dosya_mb"))
    except (bi.IsKuraliHatasi, belge_dosyasi.DosyaHatasi) as e:
        db.rollback()
        raise HTTPException(e.durum_kodu, str(e))
    belge = sicil_isle(db, basvuru, kullanici, icerik, dosya.filename)
    await run_in_threadpool(okuma_isi.hemen_calistir, belge.id)
    return basvuru_incele(basvuru_id, kullanici, db)


def sicil_isle(db: Session, basvuru: Basvuru, kullanici: Kullanici, icerik: bytes, ozgun_ad: str | None) -> Belge:
    """Sicil fişini denetler, saklar, kaydeder (commit edilmiş). Form ya da Blob'dan gelen dosya için ortak."""
    try:
        staj_sonu.sicil_yuklenebilir_mi(db, basvuru)
        belge_dosyasi.boyutu_denetle(icerik, ayarlar.deger(db, basvuru.donem_id, "en_buyuk_dosya_mb"))
        belge = staj_sonu.belge_ekle(db, basvuru, kullanici, staj_sonu.SICIL, icerik, ozgun_ad)
    except (bi.IsKuraliHatasi, belge_dosyasi.DosyaHatasi) as e:
        db.rollback()
        raise HTTPException(e.durum_kodu, str(e))
    db.commit()
    return belge


class DefterDuzeltmeIstegi(BaseModel):
    gerekce: str = Field(max_length=2000)


@router.post("/basvurular/{basvuru_id}/defter-duzeltme")
def defter_duzeltme(basvuru_id: int, istek: DefterDuzeltmeIstegi, kullanici: Kullanici = Depends(KOMISYON),
                    db: Session = Depends(db_oturumu)) -> dict:
    """Komisyon defterde düzeltme ister; öğrenciye bildirim gider, yeni defteri yükler."""
    basvuru = _hoca_basvurusu(db, basvuru_id, kullanici)
    try:
        staj_sonu.defter_duzeltme_iste(db, basvuru, kullanici, istek.gerekce)
    except bi.IsKuraliHatasi as e:
        db.rollback()
        raise HTTPException(e.durum_kodu, str(e))
    defter_duzeltme_bildirimi(db, basvuru)
    db.commit()
    hemen_gonder()
    return basvuru_incele(basvuru_id, kullanici, db)


class StajSonucuIstegi(BaseModel):
    sonuc: str
    kabul_gun: int | None = None
    not_: str | None = Field(default=None, max_length=2000, alias="not")


@router.post("/basvurular/{basvuru_id}/staj-sonucu")
def staj_sonucu(basvuru_id: int, istek: StajSonucuIstegi, kullanici: Kullanici = Depends(KOMISYON),
                db: Session = Depends(db_oturumu)) -> dict:
    """Komisyon stajı değerlendirip kapatır: başarılı (kabul edilen iş günüyle) ya da başarısız."""
    basvuru = _hoca_basvurusu(db, basvuru_id, kullanici)
    try:
        staj_sonu.staj_sonucu_ver(db, basvuru, kullanici, istek.sonuc, istek.kabul_gun, istek.not_)
    except bi.IsKuraliHatasi as e:
        db.rollback()
        raise HTTPException(e.durum_kodu, str(e))
    staj_sonucu_bildirimi(db, basvuru)
    db.commit()
    hemen_gonder()
    return basvuru_incele(basvuru_id, kullanici, db)


def _staj_gunu(db: Session, basvuru: Basvuru) -> int | None:
    try:
        return len(staj_sonu.staj_gunleri(db, basvuru))
    except TakvimEksikHatasi:
        return None


# --- geç başvuru istisnası --------------------------------------------------------------


def _istisna_bilgisi(db: Session, basvuru: Basvuru) -> dict | None:
    if basvuru.gec_istisna_zamani is None:
        return None
    veren = db.get(Kullanici, basvuru.gec_istisna_veren_id) if basvuru.gec_istisna_veren_id else None
    return {"zaman": basvuru.gec_istisna_zamani, "not": basvuru.gec_istisna_notu,
            "veren": None if veren is None else (veren.ad_soyad or veren.eposta)}


class IstisnaIstegi(BaseModel):
    not_: str | None = Field(default=None, max_length=1000, alias="not")


@router.post("/basvurular/{basvuru_id}/gec-istisna")
def gec_istisna(basvuru_id: int, istek: IstisnaIstegi, kullanici: Kullanici = Depends(BASKAN),
                db: Session = Depends(db_oturumu)) -> dict:
    """Geç başvuruya (EK-1 staj başlangıcından 10 günden az önce yüklendi) istisna tanır.
    Öğrenci bunu görmez; listede başvurunun işareti kalkar. İşlem kaydına yazılır."""
    basvuru = _hoca_basvurusu(db, basvuru_id, kullanici)
    if not bi.gec_basvuru(db, basvuru):
        raise HTTPException(409, "Bu başvuru geç başvuru değil; istisnaya gerek yok.")
    if basvuru.gec_istisna_zamani is not None:
        raise HTTPException(409, "Bu başvuruya zaten istisna tanındı.")
    basvuru.gec_istisna_zamani = saat.simdi()
    basvuru.gec_istisna_veren_id = kullanici.id
    basvuru.gec_istisna_notu = (istek.not_ or "").strip() or None
    neden = "Geç başvuruya istisna tanındı." + (f" Not: {basvuru.gec_istisna_notu}" if basvuru.gec_istisna_notu else "")
    bi.islem_yaz(db, "gec_istisna", kullanici_id=kullanici.id, basvuru_id=basvuru.id, yeni="istisna", neden=neden)
    db.commit()
    return basvuru_incele(basvuru_id, kullanici, db)


# --- inceleme kilidi, talepler, OBS işareti (23 Aralık 2026) -------------------------------------


def _kisi(db: Session, kullanici_id: int | None) -> str | None:
    k = db.get(Kullanici, kullanici_id) if kullanici_id else None
    return None if k is None else (k.ad_soyad or k.eposta)


def _kilit_bilgisi(db: Session, basvuru: Basvuru) -> dict | None:
    if basvuru.incelemeye_alinma is None:
        return None
    return {"zaman": basvuru.incelemeye_alinma, "kim": _kisi(db, basvuru.inceleyen_id)}


def _obs_bilgisi(db: Session, basvuru: Basvuru) -> dict | None:
    if basvuru.obs_islendi is None:
        return None
    return {"zaman": basvuru.obs_islendi, "kim": _kisi(db, basvuru.obs_isleyen_id)}


@router.post("/basvurular/{basvuru_id}/incelemeye-al")
def incelemeye_al(basvuru_id: int, kullanici: Kullanici = Depends(KOMISYON),
                  db: Session = Depends(db_oturumu)) -> dict:
    """Başvuruyu incelemeye alır: öğrenci artık geri çekemez. İşlem kaydına yazılır."""
    basvuru = _hoca_basvurusu(db, basvuru_id, kullanici)
    try:
        bi.incelemeye_al(db, basvuru, kullanici)
    except bi.IsKuraliHatasi as e:
        db.rollback()
        raise HTTPException(e.durum_kodu, str(e))
    db.commit()
    return basvuru_incele(basvuru_id, kullanici, db)


class TalepKarari(BaseModel):
    karar: str
    not_: str | None = Field(default=None, max_length=1000, alias="not")


@router.post("/talepler/{talep_id}/karar")
def talep_karari(talep_id: int, istek: TalepKarari, kullanici: Kullanici = Depends(KOMISYON),
                 db: Session = Depends(db_oturumu)) -> dict:
    """İptal ya da tarih değişikliği talebini kabul eder ya da reddeder (ret için gerekçe zorunlu)."""
    if istek.karar not in ("kabul", "ret"):
        raise HTTPException(422, "Karar kabul ya da ret olmalı.")
    talep = db.get(Talep, talep_id)
    if talep is None:
        raise HTTPException(404, "Talep bulunamadı.")
    try:
        talepler.karar_ver(db, talep, kullanici, istek.karar == "kabul", istek.not_)
    except bi.IsKuraliHatasi as e:
        db.rollback()
        raise HTTPException(e.durum_kodu, str(e))
    db.commit()
    return basvuru_incele(talep.basvuru_id, kullanici, db)


@router.post("/basvurular/{basvuru_id}/obs")
def obs_isaretle(basvuru_id: int, kullanici: Kullanici = Depends(DANISMAN),
                 db: Session = Depends(db_oturumu)) -> dict:
    """Danışman, tamamlanan stajın OBS'ye işlendiğini işaretler."""
    basvuru = _hoca_basvurusu(db, basvuru_id, kullanici)
    if basvuru.durum != BasvuruDurumu.tamamlandi.value:
        raise HTTPException(409, "Yalnızca tamamlanan staj OBS'ye işlenir.")
    if basvuru.obs_islendi is not None:
        raise HTTPException(409, "Bu staj zaten OBS'ye işlendi olarak işaretli.")
    basvuru.obs_islendi, basvuru.obs_isleyen_id = saat.simdi(), kullanici.id
    bi.islem_yaz(db, "obs_islendi", kullanici_id=kullanici.id, basvuru_id=basvuru.id, yeni="obs",
                 neden="Danışman stajı OBS'ye işledi.")
    db.commit()
    return basvuru_incele(basvuru_id, kullanici, db)
