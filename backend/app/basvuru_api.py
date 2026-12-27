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
6. Formlar (yeni akış, hoca_kararlari 12. bölüm): GET /api/basvurular/{id}/formlar,
   GET ve PUT /api/basvurular/{id}/formlar/{tur}, GET /api/basvurular/{id}/formlar/{tur}/pdf,
   PUT /api/basvurular/{id}/yanlis-okunmus
Boş EK-1 ve EK-2: GET /api/bos-formlar/{tur}
Başvuru özetindeki son_teslim: defter ve vlogun son teslim günü.

Öğrenci yalnızca kendi başvurusunu ve belgesini görür; belgeyi sahibi ve komisyon (başkan ve üye) açabilir.
Sicil fişini, içeriğini ve 34-37 numaralı kontrolleri yalnızca komisyon görür.
"""

from datetime import date, timedelta

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from pathlib import Path

from fastapi.responses import Response

from app import ayarlar, basvuru_islemleri as bi, belge_dosyasi, demo, okuma_isi, pdf_inceleme, saat, staj_sonu, talepler
from app.formlar import islemler as formlar
from app.formlar import sablon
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
    "taslak": "Formları doldurup indirin, imzalatıp yükleyin",
    "eksik_var": "Eksikleri düzeltin",
    "onay_bekliyor": "EK-3'ü kontrol edip onaylayın, sonra gönderin",
    "komisyonda": "Hocan inceliyor",
    "duzeltme_istendi": "Hocanın istediği düzeltmeyi yap",
    "belgeler_bekleniyor": "Staj sonu belgelerinizi tamamlayın",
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
        "formlar": _form_ozetleri(db, basvuru),
    }


def _form_ozetleri(db: Session, basvuru: Basvuru) -> list[dict]:
    """Doldurulacak formların kısa durumu (ana sayfa ve belgeler ekranı)."""
    cikti = []
    for tur in formlar.istenen_formlar(db, basvuru):
        son = formlar.son_indirilen(db, basvuru.id, tur)
        guncel = formlar.gecerli_surum(db, basvuru, tur)
        cikti.append({
            "tur": tur, "belge": formlar.belge_turu(tur),
            "kaydedildi": formlar.taslak(db, basvuru, tur) is not None,
            "hatali": bool(formlar.hatalar(db, basvuru, tur)),
            "indirildi": son is not None, "guncel_surum": guncel.surum if guncel else None,
            "yeniden_indirilmeli": son is not None and guncel is None,
        })
    return cikti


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
        engeller.append("EK-3'ü okuyup onay kutusunu işaretlemelisiniz.")
    belgeler = {}
    for tur, gb in (("EK-1", durum.ek1), ("EK-2", durum.ek2)):
        bilgi = bi.belge_bilgisi(gb.belge if gb else None)
        if bilgi and gb.okunuyor is not None:
            bilgi["okunabildi"] = gb.okunuyor
            bilgi["okunamama_nedenleri"] = gb.nedenler
            if gb.okunuyor:
                bilgi["alanlar"] = {k: {"etiket": etiket(k), "deger": gizle(k, a.deger),
                                        "okunan": gizle(k, a.okunan), "gizli": hassas_mi(k),
                                        "durum": a.durum, "duzeltildi": a.duzeltildi,
                                        "uyum": a.uyum, "belgede": gizle(k, a.belgede), "elle": a.elle,
                                        "itiraz": a.itiraz}
                                    for k, a in gb.alanlar.items()}
                bilgi["isaretler"] = {k: {"etiket": etiket(k), "deger": i.deger, "okunan": i.okunan,
                                          "duzeltildi": i.duzeltildi} for k, i in gb.isaretler.items()}
        if bilgi:
            # Yeni akış: belge sistemde indirilen formun hangi sürümüne bağlı, bilgiler sonradan değişti mi
            bilgi["dogrulama"] = gb.dogrulama
            bilgi["form_surumu"] = gb.form_surumu
            bilgi["eski_surum"] = gb.eski_surum
        belgeler[tur] = bilgi
    return {
        **_ozet(db, basvuru),
        "belgeler": belgeler,
        # Komisyonun imzaladığı EK-1 (toplu işlemde dağıtılır); öğrenci indirir
        "imzali_ek1": bi.belge_bilgisi(bi.gecerli_belgeler(basvuru).get("EK-1-imza")),
        "ek2_gerekli": bi.ucretli_mi(durum.ek1, durum) and ayarlar.acik_mi(db, basvuru.donem_id, "ek2"),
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
    try:
        belge_on_denetim(db, basvuru, tur)
        icerik = await dosya_oku(dosya, en_cok_mb(db, basvuru, tur))
    except bi.IsKuraliHatasi as e:
        db.rollback()
        raise _hata(e)
    except belge_dosyasi.DosyaHatasi as e:
        raise HTTPException(e.durum_kodu, {"mesaj": str(e)})
    belge = belge_isle(db, basvuru, kullanici, tur, icerik, dosya.filename)
    return await _okut_ve_don(db, basvuru, belge)


def en_cok_mb(db: Session, basvuru: Basvuru, tur: str) -> float:
    if tur in staj_sonu.OGRENCI_TURLERI:
        return staj_sonu.en_cok_mb(db, basvuru, tur)
    return ayarlar.deger(db, basvuru.donem_id, "en_buyuk_dosya_mb")


def belge_on_denetim(db: Session, basvuru: Basvuru, tur: str) -> None:
    """Dosya gelmeden önce: bu belge şu an yüklenebilir mi (Blob'a yükleme izni de buna bakar)."""
    if tur in staj_sonu.OGRENCI_TURLERI:
        staj_sonu.yuklenebilir_mi(db, basvuru, tur)
    else:
        bi.belge_yuklenebilir_mi(db, basvuru, tur)


def belge_isle(db: Session, basvuru: Basvuru, kullanici: Kullanici, tur: str, icerik: bytes,
               ozgun_ad: str | None) -> Belge:
    """Gelen dosyayı denetler, saklar ve belgeyi kaydeder (commit edilmiş). Dosya ister forma ister
    Blob'dan gelsin aynı yol izlenir."""
    if tur in staj_sonu.OGRENCI_TURLERI:
        try:
            staj_sonu.yuklenebilir_mi(db, basvuru, tur)
            belge_dosyasi.boyutu_denetle(icerik, en_cok_mb(db, basvuru, tur))
            belge = staj_sonu.belge_ekle(db, basvuru, kullanici, tur, icerik, ozgun_ad)
        except bi.IsKuraliHatasi as e:
            db.rollback()
            raise _hata(e)
        except belge_dosyasi.DosyaHatasi as e:
            raise HTTPException(e.durum_kodu, {"mesaj": str(e)})
        db.commit()
        return belge
    try:
        bi.belge_yuklenebilir_mi(db, basvuru, tur)
        belge_dosyasi.boyutu_denetle(icerik, en_cok_mb(db, basvuru, tur))
        mime, uzanti = belge_dosyasi.tur_bul(icerik)
        # Belge, sistemde doldurulup indirilen formun güncel sürümüne bağlanır; başka başvurunun ya da
        # eski bilgilerin PDF'i burada reddedilir
        surum, kimlik = formlar.yuklemeyi_eslestir(db, basvuru, tur, icerik)
    except bi.IsKuraliHatasi as e:
        if e.ayrinti.get("kod") in ("baska_basvuru", "baska_form", "eski_surum"):
            bi.islem_yaz(db, "yukleme_reddedildi", kullanici_id=kullanici.id, basvuru_id=basvuru.id,
                         yeni=tur, neden=str(e), ayrinti={"kod": e.ayrinti["kod"]})
            db.commit()
        raise _hata(e)
    except belge_dosyasi.DosyaHatasi as e:
        raise HTTPException(e.durum_kodu, {"mesaj": str(e)})
    dosya_adi = belge_dosyasi.kaydet(icerik, uzanti, mime)
    resimler = pdf_inceleme.resimleri_bul(icerik) if mime == "application/pdf" else None
    if resimler and kimlik == "eslesti":
        # Sistemin bastığı formun kendi resmi (logo) yapıştırılmış imza ya da kaşe sayılmaz
        logo = sablon.sablon_resimleri(formlar.form_turu(basvuru, tur))
        resimler = [r for r in resimler if r["ozet"] not in logo]
    belge = bi.belge_ekle(db, basvuru, kullanici, tur, dosya_adi, belge_dosyasi.ozgun_ad_temizle(ozgun_ad),
                          belge_dosyasi.ozet(icerik), mime, len(icerik), resimler=resimler,
                          form_surumu=surum, form_kimligi=kimlik)
    db.commit()
    return belge


async def _okut_ve_don(db: Session, basvuru: Basvuru, belge: Belge) -> dict:
    """Okumayı başlatır. ARKA_PLAN=istek ise okuma bu istekte yapılır ve sonucu cevapta döner."""
    await run_in_threadpool(okuma_isi.hemen_calistir, belge.id)
    db.refresh(belge)
    db.refresh(basvuru)
    return {"belge": bi.belge_bilgisi(belge), "basvuru_durumu": basvuru.durum}


async def dosya_oku(dosya: UploadFile, en_cok_mb: float) -> bytes:
    """Dosyayı okur; sınırı aşan dosya belleğe bütünüyle alınmadan reddedilir."""
    icerik = await dosya.read(int(en_cok_mb * 1024 * 1024) + 1)
    belge_dosyasi.boyutu_denetle(icerik, en_cok_mb)
    return icerik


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
        return demo.ayni_dunya(kullanici, db.get(Basvuru, belge.basvuru_id).ogrenci)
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
        parcalar = belge_dosyasi.akis(belge.dosya_adi)
    except belge_dosyasi.DosyaHatasi:
        raise HTTPException(404, "Belge bulunamadı.")
    bi.islem_yaz(db, "belge_acildi", kullanici_id=kullanici.id, basvuru_id=belge.basvuru_id, belge_id=belge.id)
    db.commit()
    uzanti = Path(belge.dosya_adi).suffix
    ad = f"{belge.tur}{uzanti}"
    return StreamingResponse(
        parcalar, media_type=belge.mime_turu,
        headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "private, no-store",
                 "Content-Disposition": f'inline; filename="{ad}"', "Content-Length": str(belge.boyut)},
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


# --- formlar (sistemde doldurulur) -------------------------------------------------------


class FormIstegi(BaseModel):
    degerler: dict[str, str | None]


def _form_turu(basvuru: Basvuru, tur: str) -> str:
    tur = tur.upper()
    if tur not in ("EK-1", "EK-1A", "EK-2"):
        raise HTTPException(404, "Form bulunamadı.")
    return formlar.ek1_turu(basvuru) if tur in ("EK-1", "EK-1A") else tur


@router.get("/basvurular/{basvuru_id}/formlar")
def form_listesi(basvuru_id: int, kullanici: Kullanici = Depends(OGRENCI), db: Session = Depends(db_oturumu)) -> dict:
    basvuru = _kendi_basvurusu(db, basvuru_id, kullanici)
    return {"formlar": _form_ozetleri(db, basvuru), "ek2_acik": ayarlar.acik_mi(db, basvuru.donem_id, "ek2"),
            "degistirilebilir": BasvuruDurumu(basvuru.durum) in OGRENCIDE_DURUMLAR}


@router.get("/basvurular/{basvuru_id}/formlar/{tur}")
def form_getir(basvuru_id: int, tur: str, kullanici: Kullanici = Depends(OGRENCI),
               db: Session = Depends(db_oturumu)) -> dict:
    """Form ekranı. Öğrenci kendi girdiği TC ve IBAN'ı tam görür (düzeltebilsin diye); başkasına gizli gider."""
    basvuru = _kendi_basvurusu(db, basvuru_id, kullanici)
    tur = _form_turu(basvuru, tur)
    try:
        formlar._turu_denetle(db, basvuru, tur)
    except bi.IsKuraliHatasi as e:
        raise _hata(e)
    return {**formlar.ekran(db, basvuru, tur),
            "degistirilebilir": BasvuruDurumu(basvuru.durum) in OGRENCIDE_DURUMLAR}


@router.put("/basvurular/{basvuru_id}/formlar/{tur}")
def form_kaydet(basvuru_id: int, tur: str, istek: FormIstegi, kullanici: Kullanici = Depends(OGRENCI),
                db: Session = Depends(db_oturumu)) -> dict:
    """Taslağı kaydeder (hatalı alanlar da kaydedilir; hatalar cevaptadır, indirme kapalı kalır).
    yeniden_indirilmesi_gereken: daha önce indirilmiş ama bilgisi değişen formlar."""
    basvuru = _kendi_basvurusu(db, basvuru_id, kullanici)
    tur = _form_turu(basvuru, tur)
    try:
        eskiyen = formlar.kaydet(db, basvuru, kullanici, tur, istek.degerler)
    except bi.IsKuraliHatasi as e:
        db.rollback()
        raise _hata(e)
    db.commit()
    return {**formlar.ekran(db, basvuru, tur), "degistirilebilir": True, "yeniden_indirilmesi_gereken": eskiyen}


@router.get("/basvurular/{basvuru_id}/formlar/{tur}/pdf")
def form_indir(basvuru_id: int, tur: str, kullanici: Kullanici = Depends(OGRENCI), db: Session = Depends(db_oturumu)):
    """Resmi şablon girilen bilgilerle doldurulur; PDF'in adı öğrenci numarası ve form adını taşır."""
    basvuru = _kendi_basvurusu(db, basvuru_id, kullanici)
    tur = _form_turu(basvuru, tur)
    try:
        pdf, ad = formlar.indir(db, basvuru, kullanici, tur)
    except bi.IsKuraliHatasi as e:
        db.rollback()
        raise _hata(e)
    db.commit()
    return Response(pdf, media_type="application/pdf", headers={
        "Content-Disposition": f'attachment; filename="{ad}"', "X-Content-Type-Options": "nosniff",
        "Cache-Control": "private, no-store"})


class YanlisOkunmusIstegi(BaseModel):
    belge: str
    alan: str
    itiraz: bool = True


@router.put("/basvurular/{basvuru_id}/yanlis-okunmus")
def yanlis_okunmus(basvuru_id: int, istek: YanlisOkunmusIstegi, kullanici: Kullanici = Depends(OGRENCI),
                   db: Session = Depends(db_oturumu)) -> dict:
    """"Formumda doğru yazıyor, yanlış okunmuş": alan komisyona işaretli düşer. itiraz: false geri alır."""
    basvuru = _kendi_basvurusu(db, basvuru_id, kullanici)
    try:
        bi.yanlis_okunmus(db, basvuru, kullanici, istek.belge.upper(), istek.alan, istek.itiraz)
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
