"""Hoca uç noktaları: başvuru listesi, başvuru inceleme, karar ve izin istekleri.

Ekranlar (docs/taslaklar): 5 başvurular, 6 başvuru inceleme. Sayfalar frontend/src/sayfalar/hoca.

Kim ne yapar (18 Aralık 2026 kararı):
- Komisyon başkanı: her şeyi görür, belgeyi açar, onaylar, düzeltme ister, reddeder, izin verir.
- Danışman ve staj bürosu: listeyi ve okunan bilgileri salt okunur görür; belge açamaz, karar veremez.
- Öğrenci: bu uçların hiçbirine giremez (403).

Her karar ve izin cevabı işlem kaydına kim, ne zaman, neden bilgisiyle yazılır.
"""

from datetime import date

from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app import ayarlar, basvuru_islemleri as bi, belge_dosyasi, denetim_raporu, okuma_isi, saat, staj_sonu
from app.basvuru_api import basvuru_detay, dosya_oku, gizli_ek3
from app.bildirim.gonderim import KANAL_ADLARI
from app.bildirim.kurallar import hocaya_dustu_mu, karar_bildirimi
from app.bildirim.zamanlayici import hemen_gonder
from app.giris import rol_gerekli
from app.kontroller import etiket
from app.modeller import (
    OGRENCIDE_DURUMLAR,
    Basvuru,
    BasvuruDurumu,
    Bildirim,
    Donem,
    IslemKaydi,
    Izin,
    KontrolSonucuKaydi,
    Kullanici,
    Rol,
)
from app.veritabani import db_oturumu

router = APIRouter(prefix="/api/hoca")

HOCA_ROLLERI = (Rol.baskan, Rol.danisman, Rol.buro)
HOCA = rol_gerekli(*HOCA_ROLLERI)
BASKAN = rol_gerekli(Rol.baskan)

ROL_METINLERI = {
    Rol.ogrenci: "Öğrenci", Rol.baskan: "Komisyon başkanı", Rol.danisman: "Danışman", Rol.buro: "Staj bürosu",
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

IZIN_TURLERI = {"farkli_gun": "Pazartesi dışı başlangıç", "gec_basvuru": "Geç başvuru (özel izin)"}

KARARLAR = {
    "onayla": (BasvuruDurumu.onaylandi, "Başvuru onaylandı."),
    "duzeltme": (BasvuruDurumu.duzeltme_istendi, "Düzeltme istendi."),
    "reddet": (BasvuruDurumu.reddedildi, "Başvuru reddedildi."),
}


def _hoca_basvurusu(db: Session, basvuru_id: int) -> Basvuru:
    basvuru = db.get(Basvuru, basvuru_id)
    if basvuru is None:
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
        if belge.okuma is not None and tur not in staj_sonu.TURLER:
            cikti += [f"{tur}: {etiket(a)}" for a in (belge.okuma.duzeltmeler or {})]
    return cikti


def _liste_satiri(db: Session, basvuru: Basvuru, bekleyen_izinler: list[Izin], baskan: bool) -> dict:
    sonuclar = db.scalars(select(KontrolSonucuKaydi).where(
        KontrolSonucuKaydi.basvuru_id == basvuru.id, KontrolSonucuKaydi.sonuc == "hocaya_duser",
    ).order_by(KontrolSonucuKaydi.madde_no)).all()
    if not baskan:          # sicil fişi gizlidir
        sonuclar = [s for s in sonuclar if s.madde_no not in staj_sonu.SICIL_MADDELERI]
    dikkat = [f"{a} bilgisini öğrenci düzeltti" for a in _duzeltilen_alanlar(basvuru)]
    dikkat += [s.mesaj for s in sonuclar if s.dikkat and s.mesaj]
    dikkat += [f"İzin bekliyor: {IZIN_TURLERI.get(i.tur, i.tur).lower()}" for i in bekleyen_izinler]
    hatirlatma = hocaya_dustu_mu(db, basvuru)
    if hatirlatma:
        dikkat.append(hatirlatma)
    rutin = [s.mesaj for s in sonuclar if not s.dikkat and s.mesaj]
    ogrenci = basvuru.ogrenci
    return {
        "id": basvuru.id,
        "ogrenci": {"ad_soyad": ogrenci.ad_soyad, "ogrenci_no": ogrenci.ogrenci_no},
        "donem": {"id": basvuru.donem_id, "yil": basvuru.donem.yil, "staj_turu": basvuru.donem.staj_turu.value},
        "kacinci_staj": basvuru.kacinci_staj,
        "baslangic": basvuru.baslangic, "bitis": basvuru.bitis, "cumartesi": basvuru.cumartesi,
        "isyeri": _okunan(basvuru, "EK-1", "isyeri_adi"),
        "durum": basvuru.durum, "durum_metni": bi.DURUM_METINLERI[basvuru.durum],
        "gonderim_zamani": basvuru.gonderim_zamani,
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
    hepsi = db.scalars(sorgu.order_by(Basvuru.id)).all()

    sayilar = {s: sum(BasvuruDurumu(b.durum) in d for b in hepsi) for s, d in SEKMELER.items()}
    secili = hepsi if sekme == "hepsi" else [b for b in hepsi if BasvuruDurumu(b.durum) in SEKMELER[sekme]]

    bekleyen = db.scalars(select(Izin).where(Izin.durum == "bekliyor")).all()
    izin_basvuruya: dict[int, list[Izin]] = {}
    for i in bekleyen:
        izin_basvuruya.setdefault(i.basvuru_id, []).append(i)
    satirlar = [_liste_satiri(db, b, izin_basvuruya.get(b.id, []), kullanici.rol == Rol.baskan) for b in secili]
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
        "karar_verebilir": kullanici.rol == Rol.baskan,
    }


def _gecmis(db: Session, basvuru: Basvuru) -> list[dict]:
    """Durum geçişleri ve kararlar: kim, ne zaman, neden."""
    kayitlar = db.execute(
        select(IslemKaydi, Kullanici).outerjoin(Kullanici, Kullanici.id == IslemKaydi.kullanici_id)
        .where(IslemKaydi.basvuru_id == basvuru.id, IslemKaydi.islem.in_(("durum", "izin_cevap")))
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
    basvuru = _hoca_basvurusu(db, basvuru_id)
    baskan = kullanici.rol == Rol.baskan
    detay = basvuru_detay(db, basvuru, sicil_gorunur=baskan)
    durum = bi.durum_hesapla(db, basvuru)
    ogrenci = basvuru.ogrenci
    belgeler = bi.gecerli_belgeler(basvuru)
    for tur, bilgi in detay["belgeler"].items():
        if bilgi is not None:
            bilgi["mime_turu"] = belgeler[tur].mime_turu
    return {
        **detay,
        # Sicil fişinin kendisi ve okunanları yalnızca başkana gider
        "sicil_fisi": staj_sonu.sicil_bilgisi(db, basvuru) if baskan and detay["staj_sonu"] else None,
        "ogrenci": {"ad_soyad": ogrenci.ad_soyad, "ogrenci_no": ogrenci.ogrenci_no, "eposta": ogrenci.eposta,
                    "telefon": ogrenci.telefon},
        "donem": {"id": basvuru.donem_id, "yil": basvuru.donem.yil, "staj_turu": basvuru.donem.staj_turu.value},
        "ek3": gizli_ek3(bi.ek3_olustur(durum)),
        "gecmis": _gecmis(db, basvuru),
        "denetim_raporu": denetim_raporu.basvuru_raporu(db, basvuru),
        "belge_acabilir": baskan,
        "karar_verebilir": baskan and basvuru.durum == BasvuruDurumu.komisyonda.value,
        "izinler": [_izin_bilgisi(db, i) for i in db.scalars(
            select(Izin).where(Izin.basvuru_id == basvuru.id).order_by(Izin.id))],
        "bildirimler": _bildirimler(db, basvuru),
    }


BILDIRIM_TURLERI = {
    "eksik": "Eksik mesajı", "hatirlatma": "Eksik hatırlatması", "panel_eksik": "Yeni şart (panel)",
    "karar_onay": "Karar: onay", "karar_duzeltme": "Karar: düzeltme", "karar_ret": "Karar: ret",
    "hatirlatma_onay": "Onay gelmedi hatırlatması", "hatirlatma_dilekce": "Dilekçe hatırlatması",
    "hatirlatma_sgk": "SGK hatırlatması", "hatirlatma_teslim": "Teslim hatırlatması",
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
def denetim_raporu_indir(donem_id: int | None = None, _: Kullanici = Depends(BASKAN),
                         db: Session = Depends(db_oturumu)) -> Response:
    """Dönemdeki bütün başvurular için hocanın EK-1 maddelerine göre kararlar ve gerekçeler."""
    donem = db.get(Donem, donem_id) if donem_id is not None else \
        db.scalars(select(Donem).order_by(Donem.yil.desc(), Donem.id.desc())).first()
    if donem is None:
        raise HTTPException(404, "Dönem bulunamadı.")
    icerik = denetim_raporu.donem_excel(db, donem)
    ad = f"denetim_raporu_{donem.yil}_{donem.staj_turu.value}.xlsx"
    return Response(icerik, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f'attachment; filename="{ad}"'})


class KararIstegi(BaseModel):
    karar: str
    gerekce: str | None = Field(default=None, max_length=2000)


@router.post("/basvurular/{basvuru_id}/karar")
def karar_ver(basvuru_id: int, istek: KararIstegi, kullanici: Kullanici = Depends(BASKAN),
              db: Session = Depends(db_oturumu)) -> dict:
    """Onayla, düzeltme iste ya da reddet. Düzeltme ve ret için gerekçe zorunludur."""
    if istek.karar not in KARARLAR:
        raise HTTPException(422, "Karar onayla, duzeltme ya da reddet olmalı.")
    basvuru = _hoca_basvurusu(db, basvuru_id)
    if basvuru.durum != BasvuruDurumu.komisyonda.value:
        raise HTTPException(409, f"Bu başvuru şu an \"{bi.DURUM_METINLERI[basvuru.durum]}\" durumunda; "
                                 "yalnızca komisyondaki başvuruya karar verilir.")
    gerekce = (istek.gerekce or "").strip()
    if istek.karar != "onayla" and not gerekce:
        raise HTTPException(422, "Düzeltme isterken ve reddederken gerekçe yazmalısın; öğrenci bunu görecek.")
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
def zarf(basvuru_id: int, istek: ZarfIstegi, kullanici: Kullanici = Depends(BASKAN),
         db: Session = Depends(db_oturumu)) -> dict:
    """Öğrencinin elden getirdiği sicil fişi zarfının teslim alındığı gün."""
    basvuru = _hoca_basvurusu(db, basvuru_id)
    try:
        staj_sonu.zarf_isaretle(db, basvuru, kullanici, istek.gun)
    except bi.IsKuraliHatasi as e:
        db.rollback()
        raise HTTPException(e.durum_kodu, str(e))
    db.commit()
    return basvuru_incele(basvuru_id, kullanici, db)


@router.post("/basvurular/{basvuru_id}/sicil-fisi", status_code=202)
async def sicil_fisi(basvuru_id: int, dosya: UploadFile = File(...), kullanici: Kullanici = Depends(BASKAN),
                     db: Session = Depends(db_oturumu)) -> dict:
    """Zarftan çıkan sicil fişini yükler; okuma arka planda yapılır. Öğrenci bu belgeyi göremez."""
    basvuru = _hoca_basvurusu(db, basvuru_id)
    try:
        staj_sonu.sicil_yuklenebilir_mi(db, basvuru)
        icerik = await dosya_oku(dosya, ayarlar.deger(db, basvuru.donem_id, "en_buyuk_dosya_mb"))
        staj_sonu.belge_ekle(db, basvuru, kullanici, staj_sonu.SICIL, icerik, dosya.filename)
    except (bi.IsKuraliHatasi, belge_dosyasi.DosyaHatasi) as e:
        db.rollback()
        raise HTTPException(e.durum_kodu, str(e))
    db.commit()
    okuma_isi.hemen_calistir()
    return basvuru_incele(basvuru_id, kullanici, db)


# --- izin istekleri ------------------------------------------------------------------


def _izin_bilgisi(db: Session, izin: Izin) -> dict:
    basvuru = db.get(Basvuru, izin.basvuru_id) if izin.basvuru_id else None
    ogrenci = db.get(Kullanici, izin.ogrenci_id)
    cevaplayan = db.get(Kullanici, izin.cevaplayan_id) if izin.cevaplayan_id else None
    return {
        "id": izin.id, "tur": izin.tur, "tur_metni": IZIN_TURLERI.get(izin.tur, izin.tur),
        "durum": izin.durum, "istenen_gun": izin.istenen_gun, "aciklama": izin.aciklama,
        "olusturma": izin.olusturma, "cevap_notu": izin.cevap_notu, "cevap_zamani": izin.cevap_zamani,
        "cevaplayan": None if cevaplayan is None else (cevaplayan.ad_soyad or cevaplayan.eposta),
        "ogrenci": {"ad_soyad": ogrenci.ad_soyad, "ogrenci_no": ogrenci.ogrenci_no},
        "basvuru": None if basvuru is None else {
            "id": basvuru.id, "baslangic": basvuru.baslangic, "bitis": basvuru.bitis,
            "durum_metni": bi.DURUM_METINLERI[basvuru.durum],
        },
    }


@router.get("/izinler")
def izinler(durum: str = "bekliyor", _: Kullanici = Depends(HOCA), db: Session = Depends(db_oturumu)) -> list[dict]:
    sorgu = select(Izin).order_by(Izin.olusturma, Izin.id)
    if durum != "hepsi":
        sorgu = sorgu.where(Izin.durum == durum)
    return [_izin_bilgisi(db, i) for i in db.scalars(sorgu)]


class IzinCevabi(BaseModel):
    karar: str
    not_: str | None = Field(default=None, max_length=1000, alias="not")


@router.post("/izinler/{izin_id}/cevap")
def izin_cevapla(izin_id: int, istek: IzinCevabi, kullanici: Kullanici = Depends(BASKAN),
                 db: Session = Depends(db_oturumu)) -> dict:
    """İzni kabul eder ya da reddeder; başvurunun kontrolleri yeniden çalışır ve öğrencinin
    ekranındaki "izin bekleniyor" buna göre değişir."""
    if istek.karar not in ("onayla", "reddet"):
        raise HTTPException(422, "Karar onayla ya da reddet olmalı.")
    izin = db.get(Izin, izin_id)
    if izin is None:
        raise HTTPException(404, "İzin isteği bulunamadı.")
    if izin.durum != "bekliyor":
        raise HTTPException(409, "Bu izin isteği zaten cevaplandı ya da öğrenci tarafından değiştirildi.")
    izin.durum = "onaylandi" if istek.karar == "onayla" else "reddedildi"
    izin.cevaplayan_id = kullanici.id
    izin.cevap_zamani = saat.simdi()
    izin.cevap_notu = (istek.not_ or "").strip() or None
    neden = f"{IZIN_TURLERI.get(izin.tur, izin.tur)}: {'izin verildi' if izin.durum == 'onaylandi' else 'reddedildi'}."
    if izin.cevap_notu:
        neden += f" Not: {izin.cevap_notu}"
    bi.islem_yaz(db, "izin_cevap", kullanici_id=kullanici.id, basvuru_id=izin.basvuru_id, eski="bekliyor",
                 yeni=izin.durum, neden=neden, ayrinti={"izin_id": izin.id, "tur": izin.tur})
    db.flush()
    if izin.basvuru_id:
        bi.yeniden_kontrol(db, db.get(Basvuru, izin.basvuru_id), kullanici.id, neden)
    db.commit()
    return _izin_bilgisi(db, izin)
