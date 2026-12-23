"""Başvuru uç noktaları (öğrenci). Ekranlar frontend/src/sayfalar altında.

Ekranlar ve kullandıkları uçlar (docs/taslaklar):
1. Ana sayfa: GET /api/basvurular, GET /api/basvuru-donemi
2. Staj günleri: GET /api/basvuru-donemi, GET /api/takvim/staj-gunleri,
   POST /api/basvurular, PUT /api/basvurular/{id}/gunler
3. EK-1 ve EK-2 yükleme: POST /api/basvurular/{id}/belgeler/{tur}, GET /api/belgeler/{id},
   GET /api/belgeler/{id}/dosya, GET /api/basvurular/{id}, PUT /api/basvurular/{id}/duzeltme
4. EK-3 onayı: GET /api/basvurular/{id}/ek3, PUT /api/basvurular/{id}/duzeltme,
   POST /api/basvurular/{id}/onay, POST /api/basvurular/{id}/gonder
5. Staj sonu: POST /api/basvurular/{id}/belgeler/DEFTER ve DEKONT, PUT /api/basvurular/{id}/vlog,
   PUT /api/basvurular/{id}/defter-itirazi; başvurudaki "staj_sonu" alanı (app.staj_sonu)
Boş EK-1 ve EK-2: GET /api/bos-formlar/{tur}
Başvuru özetindeki son_teslim: defter ve vlogun son teslim günü.

Öğrenci yalnızca kendi başvurusunu ve belgesini görür; belgeyi sahibi ve komisyon (başkan ve üye) açabilir.
Sicil fişini, içeriğini ve 34-37 numaralı kontrolleri yalnızca komisyon görür.
"""

from datetime import date, timedelta

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from pathlib import Path

from app import ayarlar, basvuru_islemleri as bi, belge_dosyasi, okuma_isi, pdf_inceleme, saat, staj_sonu, talepler
from app.sifreleme import gizle, hassas_mi
from app.kontroller import etiket
from app.yapilandirma import yapilandirma
from app.giris import gecerli_kullanici, rol_gerekli
from app.kontrol_listesi import donem_maddeleri
from app.modeller import (
    KOMISYON_ROLLERI, OGRENCIDE_DURUMLAR, Basvuru, BasvuruDurumu, Belge, KontrolSonucuKaydi, Kullanici, Rol, Tatil,
)
from app.takvim import bahar_butunlemesi_son_gun, takvimi_yukle
from app.tarih import PAZARTESI, TakvimEksikHatasi, basvuru_acik_mi, en_erken_baslangic, sayilir_mi
from app.veritabani import db_oturumu

router = APIRouter(prefix="/api")

# Belgeyi sahibinden başka yalnızca komisyon (başkan ve üye) açabilir; danışman ve büro açamaz.
BELGE_ACABILEN = KOMISYON_ROLLERI
OGRENCI = rol_gerekli(Rol.ogrenci)

SIRADAKI_ADIM = {
    "taslak": "EK-1'i yükle",
    "eksik_var": "Eksikleri düzelt",
    "onay_bekliyor": "EK-3'ü kontrol edip onayla, sonra gönder",
    "komisyonda": "Hocan inceliyor",
    "duzeltme_istendi": "Hocanın istediği düzeltmeyi yap",
    "belgeler_bekleniyor": "Staj sonu belgelerini tamamla",
    "degerlendirmede": "Hocan staj sonu belgelerini değerlendiriyor",
}


def _hata(e: bi.IsKuraliHatasi) -> HTTPException:
    return HTTPException(e.durum_kodu, {"mesaj": str(e), **e.ayrinti})


def _kendi_basvurusu(db: Session, basvuru_id: int, kullanici: Kullanici) -> Basvuru:
    basvuru = db.get(Basvuru, basvuru_id)
    if basvuru is None or basvuru.ogrenci_id != kullanici.id:
        raise HTTPException(404, "Başvuru bulunamadı.")
    return basvuru


# --- dönem ve takvim ---------------------------------------------------------------


@router.get("/basvuru-donemi")
def basvuru_donemi(
    _: Kullanici = Depends(gecerli_kullanici), db: Session = Depends(db_oturumu)
) -> dict:
    """Ana sayfa ve staj günleri ekranı için: dönemin tarihleri, en erken başlangıç, seçenekler."""
    bugun = saat.bugun()
    yil = bugun.year if bugun.month <= 9 else bugun.year + 1
    try:
        donem = bi.yaz_donemi(db, yil)
    except bi.IsKuraliHatasi as e:
        raise _hata(e)
    butunleme = bahar_butunlemesi_son_gun(db, bi.akademik_yil(yil))
    en_erken = en_erken_baslangic(butunleme) if butunleme else None
    secenekler = []
    if en_erken:
        takvim = takvimi_yukle(db)
        gun = en_erken
        while gun.year == yil and gun.month <= 8:
            try:
                if sayilir_mi(gun, takvim, frozenset({PAZARTESI})):
                    secenekler.append(gun.isoformat())
            except TakvimEksikHatasi:
                break
            gun += timedelta(days=7)
    ek_gun = ayarlar.deger(db, donem.id, "basvuru_ek_sure_gun") or 0
    acik = basvuru_acik_mi(bugun, donem.acilis, donem.kapanis, ek_gun)
    return {
        "yil": donem.yil,
        "staj_turleri": [{"tur": "yaz", "acik": True},
                         {"tur": "donem_ici", "acik": False, "mesaj": "Dönem içi staj henüz açık değil."}],
        "acilis": donem.acilis, "kapanis": donem.kapanis, "acik": acik,
        "kalan_gun": max((donem.kapanis - bugun).days, 0) if acik else None,
        # EK-1 staj başlangıcından en az bu kadar gün önce yüklenmeli; değilse geç başvuru uyarısı
        "en_az_gun_once": ayarlar.deger(db, donem.id, "teslim_en_az_gun_once"),
        "en_erken_baslangic": en_erken,
        "baslangic_secenekleri": secenekler,
        "zorunlu_staj_sayisi": ayarlar.deger(db, donem.id, "zorunlu_staj_sayisi"),
        "bugun": bugun,
    }


@router.get("/takvim/staj-gunleri")
def staj_gunleri(
    baslangic: date, cumartesi: bool = False,
    _: Kullanici = Depends(gecerli_kullanici), db: Session = Depends(db_oturumu),
) -> dict:
    """Seçilen başlangıçla bitişi ve takvimdeki her günün sayılıp sayılmadığını gösterir."""
    try:
        donem = bi.yaz_donemi(db, baslangic.year)
        bitis, pazartesi_disi = bi.gunleri_hesapla(db, donem, baslangic, cumartesi)
    except bi.IsKuraliHatasi as e:
        raise _hata(e)
    takvim = takvimi_yukle(db)
    tatil_adlari = {t.tarih: t.ad for t in db.scalars(select(Tatil))}
    gunler, sira, gun = [], 0, baslangic - timedelta(days=baslangic.weekday())
    son = bitis + timedelta(days=6 - bitis.weekday())
    while gun <= son:
        sayilir = baslangic <= gun <= bitis and sayilir_mi(gun, takvim, bi.sayilan_gunler(cumartesi))
        sira += sayilir
        gunler.append({"tarih": gun, "sayilir": sayilir, "sira": sira if sayilir else None,
                       "tatil": tatil_adlari.get(gun)})
        gun += timedelta(days=1)
    return {"baslangic": baslangic, "bitis": bitis, "cumartesi": cumartesi,
            "pazartesi_disi": pazartesi_disi, "sebep_gerekli": pazartesi_disi, "gunler": gunler}


# --- başvurular --------------------------------------------------------------------


class GunlerIstegi(BaseModel):
    kacinci_staj: int = Field(ge=1, le=9)
    baslangic: date
    cumartesi: bool = False
    # Pazartesi dışı başlangıçta zorunlu sebep; komisyon inceleme ekranında görür
    baslangic_sebebi: str | None = Field(default=None, max_length=500)


class BasvuruIstegi(GunlerIstegi):
    staj_turu: str = "yaz"


def _bos_degilse(metin: str | None) -> str | None:
    return metin.strip() or None if metin else None


def _son_teslim(db: Session, basvuru: Basvuru) -> date | None:
    return bi.son_teslim_gunu(db, basvuru)


def _ozet(db: Session, basvuru: Basvuru) -> dict:
    belgeler = bi.gecerli_belgeler(basvuru)
    sonuclar = db.scalars(select(KontrolSonucuKaydi).where(KontrolSonucuKaydi.basvuru_id == basvuru.id)).all()
    return {
        "id": basvuru.id, "staj_turu": basvuru.staj_turu, "kacinci_staj": basvuru.kacinci_staj,
        "baslangic": basvuru.baslangic, "bitis": basvuru.bitis, "cumartesi": basvuru.cumartesi,
        "son_teslim": _son_teslim(db, basvuru),
        "durum": basvuru.durum, "durum_metni": bi.DURUM_METINLERI[basvuru.durum],
        "siradaki_adim": SIRADAKI_ADIM.get(basvuru.durum),
        "donem_kapanis": basvuru.donem.kapanis,
        "baslangic_sebebi": basvuru.baslangic_sebebi,
        # EK-1 staj başlangıcından en az 10 gün (ayar) önce yüklenmedi: gönderilebilir, uyarı görünür
        "gec_basvuru": bi.gec_basvuru(db, basvuru),
        "belgeler": {t: bi.belge_bilgisi(belgeler.get(t)) for t in bi.BELGE_TURLERI},
        "eksik_sayisi": sum(s.sonuc in ("ogrenci_duzeltmeli", "durur") for s in sonuclar),
        "gonderim_zamani": basvuru.gonderim_zamani,
        # Komisyon "İncelemeye aldım" diyene kadar öğrenci geri çekebilir
        "geri_cekilebilir": bi.geri_cekilebilir_mi(basvuru),
        "incelemede": basvuru.incelemeye_alinma is not None,
        "hoca_notu": bi.hoca_notu(db, basvuru),
    }


@router.get("/basvurular")
def basvurularim(kullanici: Kullanici = Depends(OGRENCI), db: Session = Depends(db_oturumu)) -> list[dict]:
    basvurular = db.scalars(select(Basvuru).where(Basvuru.ogrenci_id == kullanici.id).order_by(Basvuru.id))
    return [_ozet(db, b) for b in basvurular]


@router.post("/basvurular", status_code=201)
def basvuru_ac(istek: BasvuruIstegi, kullanici: Kullanici = Depends(OGRENCI),
               db: Session = Depends(db_oturumu)) -> dict:
    try:
        basvuru = bi.basvuru_olustur(db, kullanici, istek.staj_turu, istek.kacinci_staj,
                                     istek.baslangic, istek.cumartesi, _bos_degilse(istek.baslangic_sebebi))
    except bi.IsKuraliHatasi as e:
        db.rollback()
        raise _hata(e)
    db.commit()
    return basvuru_detay(db, basvuru)


@router.put("/basvurular/{basvuru_id}/gunler")
def gunler(basvuru_id: int, istek: GunlerIstegi, kullanici: Kullanici = Depends(OGRENCI),
           db: Session = Depends(db_oturumu)) -> dict:
    basvuru = _kendi_basvurusu(db, basvuru_id, kullanici)
    try:
        bi.gunleri_degistir(db, basvuru, kullanici, istek.kacinci_staj, istek.baslangic, istek.cumartesi,
                            _bos_degilse(istek.baslangic_sebebi))
    except bi.IsKuraliHatasi as e:
        db.rollback()
        raise _hata(e)
    db.commit()
    return basvuru_detay(db, basvuru)


def basvuru_detay(db: Session, basvuru: Basvuru, sicil_gorunur: bool = False) -> dict:
    """sicil_gorunur: sicil fişi kontrolleri (34-37) listeye girsin mi; yalnızca komisyonda True."""
    durum = bi.durum_hesapla(db, basvuru)
    maddeler = donem_maddeleri(db, basvuru.donem_id)
    kayitli = db.scalars(select(KontrolSonucuKaydi).where(KontrolSonucuKaydi.basvuru_id == basvuru.id)
                         .order_by(KontrolSonucuKaydi.madde_no)).all()
    if not sicil_gorunur:
        kayitli = [k for k in kayitli if k.madde_no not in staj_sonu.SICIL_MADDELERI]
    engeller = bi.gonderim_engelleri(db, basvuru, durum)
    # 33 numaralı madde gönderimde çalışır; ekranda onay eksikliğini önceden de gösteriyoruz.
    onay_gerekli = ayarlar.acik_mi(db, basvuru.donem_id, "ek3_onay_kutusu")
    if onay_gerekli and durum.gecerli_onay is None and engeller != ["Başvuru zaten gönderildi."]:
        engeller.append("EK-3'ü okuyup onay kutusunu işaretlemelisin.")
    belgeler = {}
    for tur, gb in (("EK-1", durum.ek1), ("EK-2", durum.ek2)):
        bilgi = bi.belge_bilgisi(gb.belge if gb else None)
        if bilgi and gb.okunuyor is not None:
            bilgi["okunabildi"] = gb.okunuyor
            bilgi["okunamama_nedenleri"] = gb.nedenler
            if gb.okunuyor:
                bilgi["alanlar"] = {k: {"etiket": etiket(k), "deger": gizle(k, a.deger),
                                        "okunan": gizle(k, a.okunan), "gizli": hassas_mi(k),
                                        "durum": a.durum, "duzeltildi": a.duzeltildi}
                                    for k, a in gb.alanlar.items()}
                bilgi["isaretler"] = {k: {"etiket": etiket(k), "deger": i.deger, "okunan": i.okunan,
                                          "duzeltildi": i.duzeltildi} for k, i in gb.isaretler.items()}
        belgeler[tur] = bilgi
    return {
        **_ozet(db, basvuru),
        "belgeler": belgeler,
        # Komisyonun imzaladığı EK-1 (toplu işlemde dağıtılır); öğrenci indirir
        "imzali_ek1": bi.belge_bilgisi(bi.gecerli_belgeler(basvuru).get("EK-1-imza")),
        "ek2_gerekli": bi.ucretli_mi(durum.ek1) and ayarlar.acik_mi(db, basvuru.donem_id, "ek2"),
        "kontroller": [{
            "no": k.madde_no, "belge": maddeler[k.madde_no].belge, "aciklama": maddeler[k.madde_no].aciklama,
            "sonuc": k.sonuc, "mesaj": k.mesaj,
            "alanlar": [{**a, "etiket": etiket(a["alan"])} for a in k.alanlar or []],
            "duzeltilebilir": k.duzeltilebilir, "dikkat": k.dikkat,
        } for k in kayitli],
        "onay": None if durum.gecerli_onay is None else {"zaman": durum.gecerli_onay.zaman},
        "onay_gerekli": onay_gerekli,
        "gonderilebilir": not engeller,
        "engeller": engeller,
        "hocaya_isaretli": bi.hocaya_isaretli(durum),
        "duzeltilen_bilgiler": gizli_duzeltmeler(bi.duzeltilen_bilgiler(durum)),
        "staj_sonu": staj_sonu.bilgi(db, basvuru),
        "talep_edilebilir": talepler.talep_edilebilir_mi(basvuru) and talepler.bekleyen(db, basvuru) is None,
        "talepler": [talepler.bilgi(db, t) for t in talepler.liste(db, basvuru)],
    }


def gizli_duzeltmeler(liste: list[dict]) -> list[dict]:
    """TC ve IBAN ekrana gizlenmiş gider."""
    return [{**d, "okunan": gizle(d["alan"], d["okunan"]), "duzeltilen": gizle(d["alan"], d["duzeltilen"])}
            for d in liste]


def gizli_ek3(ek3: dict) -> dict:
    """EK-3 hücrelerindeki TC ve IBAN gizlenir; hücrede "gizli" işareti olur (düzeltme kutusu boş açılır)."""
    def hucre(h: dict) -> dict:
        return {**h, "deger": gizle(h["alan"], h["deger"]), "okunan": gizle(h["alan"], h["okunan"]),
                "gizli": hassas_mi(h["alan"])}
    return {**ek3, "ogrenci_bilgileri": [hucre(h) for h in ek3["ogrenci_bilgileri"]],
            "isletme_bilgileri": [hucre(h) for h in ek3["isletme_bilgileri"]]}


@router.get("/basvurular/{basvuru_id}")
def basvuru(basvuru_id: int, kullanici: Kullanici = Depends(OGRENCI), db: Session = Depends(db_oturumu)) -> dict:
    return basvuru_detay(db, _kendi_basvurusu(db, basvuru_id, kullanici))


@router.post("/basvurular/{basvuru_id}/geri-cek")
def geri_cek(basvuru_id: int, kullanici: Kullanici = Depends(OGRENCI), db: Session = Depends(db_oturumu)) -> dict:
    """Gönderilen başvuruyu komisyon incelemeye almadan geri çeker; öğrenci düzeltip yeniden gönderir."""
    basvuru = _kendi_basvurusu(db, basvuru_id, kullanici)
    try:
        bi.geri_cek(db, basvuru, kullanici)
    except bi.IsKuraliHatasi as e:
        db.rollback()
        raise _hata(e)
    db.commit()
    return basvuru_detay(db, basvuru)


class TalepIstegi(BaseModel):
    tur: str
    sebep: str = Field(max_length=1000)
    yeni_baslangic: date | None = None
    cumartesi: bool | None = None


@router.post("/basvurular/{basvuru_id}/talepler", status_code=201)
def talep_ac(basvuru_id: int, istek: TalepIstegi, kullanici: Kullanici = Depends(OGRENCI),
             db: Session = Depends(db_oturumu)) -> dict:
    """Onaylanmış başvuruda iptal ya da tarih değişikliği talebi; kararı komisyon verir."""
    basvuru = _kendi_basvurusu(db, basvuru_id, kullanici)
    try:
        talepler.olustur(db, basvuru, kullanici, istek.tur, istek.sebep, istek.yeni_baslangic, istek.cumartesi)
    except bi.IsKuraliHatasi as e:
        db.rollback()
        raise _hata(e)
    db.commit()
    return basvuru_detay(db, basvuru)


# --- belgeler ----------------------------------------------------------------------


@router.post("/basvurular/{basvuru_id}/belgeler/{tur}", status_code=202)
async def belge_yukle(
    basvuru_id: int, tur: str, dosya: UploadFile = File(...),
    kullanici: Kullanici = Depends(OGRENCI), db: Session = Depends(db_oturumu),
) -> dict:
    """Belge yüklenir, okuma arka planda yapılır. Durum GET /api/belgeler/{id} ile sorulur."""
    basvuru = _kendi_basvurusu(db, basvuru_id, kullanici)
    tur = tur.upper()
    if tur in staj_sonu.OGRENCI_TURLERI:
        return await _staj_sonu_yukle(db, basvuru, kullanici, tur, dosya)
    try:
        bi.belge_yuklenebilir_mi(db, basvuru, tur)
        icerik = await dosya_oku(dosya, ayarlar.deger(db, basvuru.donem_id, "en_buyuk_dosya_mb"))
        mime, uzanti = belge_dosyasi.tur_bul(icerik)
    except bi.IsKuraliHatasi as e:
        raise _hata(e)
    except belge_dosyasi.DosyaHatasi as e:
        raise HTTPException(e.durum_kodu, {"mesaj": str(e)})
    dosya_adi = belge_dosyasi.kaydet(icerik, uzanti)
    belge = bi.belge_ekle(db, basvuru, kullanici, tur, dosya_adi, belge_dosyasi.ozgun_ad_temizle(dosya.filename),
                          belge_dosyasi.ozet(icerik), mime, len(icerik),
                          resimler=pdf_inceleme.resimleri_bul(icerik) if mime == "application/pdf" else None)
    db.commit()
    okuma_isi.hemen_calistir()
    return {"belge": bi.belge_bilgisi(belge), "basvuru_durumu": basvuru.durum}


async def dosya_oku(dosya: UploadFile, en_cok_mb: float) -> bytes:
    """Dosyayı okur; sınırı aşan dosya belleğe bütünüyle alınmadan reddedilir."""
    icerik = await dosya.read(int(en_cok_mb * 1024 * 1024) + 1)
    belge_dosyasi.boyutu_denetle(icerik, en_cok_mb)
    return icerik


async def _staj_sonu_yukle(db: Session, basvuru: Basvuru, kullanici: Kullanici, tur: str, dosya: UploadFile) -> dict:
    try:
        staj_sonu.yuklenebilir_mi(db, basvuru, tur)
        icerik = await dosya_oku(dosya, staj_sonu.en_cok_mb(db, basvuru, tur))
        belge = staj_sonu.belge_ekle(db, basvuru, kullanici, tur, icerik, dosya.filename)
    except bi.IsKuraliHatasi as e:
        db.rollback()
        raise _hata(e)
    except belge_dosyasi.DosyaHatasi as e:
        raise HTTPException(e.durum_kodu, {"mesaj": str(e)})
    db.commit()
    okuma_isi.hemen_calistir()
    return {"belge": bi.belge_bilgisi(belge), "basvuru_durumu": basvuru.durum}


class VlogIstegi(BaseModel):
    baglanti: str = Field(max_length=600)


@router.put("/basvurular/{basvuru_id}/vlog")
def vlog(basvuru_id: int, istek: VlogIstegi, kullanici: Kullanici = Depends(OGRENCI),
         db: Session = Depends(db_oturumu)) -> dict:
    """Vlog bağlantısını kaydeder; sunucu bağlantıyı açmaz."""
    basvuru = _kendi_basvurusu(db, basvuru_id, kullanici)
    try:
        staj_sonu.vlog_yaz(db, basvuru, kullanici, istek.baglanti)
    except bi.IsKuraliHatasi as e:
        db.rollback()
        raise _hata(e)
    db.commit()
    return basvuru_detay(db, basvuru)


class ItirazIstegi(BaseModel):
    madde: int
    itiraz: bool = True


@router.put("/basvurular/{basvuru_id}/defter-itirazi")
def defter_itirazi(basvuru_id: int, istek: ItirazIstegi, kullanici: Kullanici = Depends(OGRENCI),
                   db: Session = Depends(db_oturumu)) -> dict:
    """"Defterimde doğru, yanlış okunmuş": sorun hocaya işaretli gider. itiraz: false geri alır."""
    basvuru = _kendi_basvurusu(db, basvuru_id, kullanici)
    try:
        staj_sonu.defter_itirazi(db, basvuru, kullanici, istek.madde, istek.itiraz)
    except bi.IsKuraliHatasi as e:
        db.rollback()
        raise _hata(e)
    db.commit()
    return basvuru_detay(db, basvuru)


def _gorebilir_mi(db: Session, belge: Belge, kullanici: Kullanici) -> bool:
    if kullanici.rol in BELGE_ACABILEN:
        return True
    if kullanici.rol != Rol.ogrenci:
        # Danışman ve staj bürosu komisyondan belge açamaz; denemesi de kaydedilir.
        bi.islem_yaz(db, "belge_acma_reddedildi", kullanici_id=kullanici.id, basvuru_id=belge.basvuru_id,
                     belge_id=belge.id, neden="Belgeyi yalnızca komisyon açabilir.")
        db.commit()
        raise HTTPException(403, "Belgeyi yalnızca komisyon açabilir.")
    if belge.tur == staj_sonu.SICIL:
        return False            # gizli: öğrenciye "bulunamadı" denir, varlığı da söylenmez
    return db.get(Basvuru, belge.basvuru_id).ogrenci_id == kullanici.id


@router.get("/belgeler/{belge_id}")
def belge_durumu(belge_id: int, kullanici: Kullanici = Depends(gecerli_kullanici),
                 db: Session = Depends(db_oturumu)) -> dict:
    belge = db.get(Belge, belge_id)
    if belge is None or not _gorebilir_mi(db, belge, kullanici):
        raise HTTPException(404, "Belge bulunamadı.")
    return bi.belge_bilgisi(belge)


@router.get("/belgeler/{belge_id}/dosya")
def belge_ac(belge_id: int, kullanici: Kullanici = Depends(gecerli_kullanici), db: Session = Depends(db_oturumu)):
    """Belgeyi yalnızca sahibi ve komisyon başkanı açabilir; her açılış işlem kaydına yazılır."""
    belge = db.get(Belge, belge_id)
    if belge is None or not _gorebilir_mi(db, belge, kullanici):
        raise HTTPException(404, "Belge bulunamadı.")
    try:
        yol = belge_dosyasi.yol(belge.dosya_adi)
    except belge_dosyasi.DosyaHatasi:
        raise HTTPException(404, "Belge bulunamadı.")
    bi.islem_yaz(db, "belge_acildi", kullanici_id=kullanici.id, basvuru_id=belge.basvuru_id, belge_id=belge.id)
    db.commit()
    uzanti = yol.suffix
    return FileResponse(
        yol, media_type=belge.mime_turu, filename=f"{belge.tur}{uzanti}", content_disposition_type="inline",
        headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "private, no-store"},
    )


# --- düzeltme, EK-3, onay, gönderim --------------------------------------------------


class DuzeltmeIstegi(BaseModel):
    belge: str
    alan: str
    deger: str | None = Field(default=None, max_length=300)


@router.put("/basvurular/{basvuru_id}/duzeltme")
def duzeltme(basvuru_id: int, istek: DuzeltmeIstegi, kullanici: Kullanici = Depends(OGRENCI),
             db: Session = Depends(db_oturumu)) -> dict:
    """"Yanlış okunmuş" deyip doğrusunu yaz ya da imza/kaşe için "formumda var" de (deger: "var").
    deger boş gönderilirse düzeltme geri alınır."""
    basvuru = _kendi_basvurusu(db, basvuru_id, kullanici)
    try:
        bi.duzelt(db, basvuru, kullanici, istek.belge.upper(), istek.alan, istek.deger)
    except bi.IsKuraliHatasi as e:
        db.rollback()
        raise _hata(e)
    db.commit()
    return basvuru_detay(db, basvuru)


@router.get("/basvurular/{basvuru_id}/ek3")
def ek3(basvuru_id: int, kullanici: Kullanici = Depends(OGRENCI), db: Session = Depends(db_oturumu)) -> dict:
    basvuru = _kendi_basvurusu(db, basvuru_id, kullanici)
    durum = bi.durum_hesapla(db, basvuru)
    return {**gizli_ek3(bi.ek3_olustur(durum)), "onay": None if durum.gecerli_onay is None
            else {"zaman": durum.gecerli_onay.zaman}}


@router.post("/basvurular/{basvuru_id}/onay")
def onay(basvuru_id: int, kullanici: Kullanici = Depends(OGRENCI), db: Session = Depends(db_oturumu)) -> dict:
    basvuru = _kendi_basvurusu(db, basvuru_id, kullanici)
    try:
        bi.onayla(db, basvuru, kullanici)
    except bi.IsKuraliHatasi as e:
        db.rollback()
        raise _hata(e)
    db.commit()
    return basvuru_detay(db, basvuru)


@router.post("/basvurular/{basvuru_id}/gonder")
def gonder(basvuru_id: int, kullanici: Kullanici = Depends(OGRENCI), db: Session = Depends(db_oturumu)):
    basvuru = _kendi_basvurusu(db, basvuru_id, kullanici)
    try:
        bi.gonder(db, basvuru, kullanici)
    except bi.IsKuraliHatasi as e:
        return JSONResponse(status_code=e.durum_kodu, content={"detail": {"mesaj": str(e), **e.ayrinti}})
    db.commit()
    return basvuru_detay(db, basvuru)



# --- boş formlar ---------------------------------------------------------------------

BOS_FORMLAR = {"EK-1": "EK-1.docx", "EK-2": "EK-2.docx"}


@router.get("/bos-formlar/{tur}")
def bos_form(tur: str, _: Kullanici = Depends(gecerli_kullanici)):
    """Kökteki bos_formlar/ klasöründeki boş EK-1 ve EK-2 formları indirilir."""
    ad = BOS_FORMLAR.get(tur.upper())
    yol = Path(yapilandirma().bos_formlar_klasoru) / ad if ad else None
    if yol is None or not yol.is_file():
        raise HTTPException(404, "Boş form bulunamadı.")
    return FileResponse(
        yol, filename=ad,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        headers={"X-Content-Type-Options": "nosniff"},
    )
