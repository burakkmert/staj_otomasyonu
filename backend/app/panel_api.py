"""Yönetim paneli uçları (taslak 8). Yalnızca komisyon başkanı girer; diğer herkes 403 alır."""

from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app import demo, ogrenci_bilgileri, panel
from app.basvuru_api import _hata
from app.basvuru_islemleri import IsKuraliHatasi
from app.bildirim.gonderim import deneme_epostasi_gonder
from app.bildirim.saglayici import eposta_yontemi
from app.bildirim.zamanlayici import hemen_gonder
from app.giris import KISISEL_AYAR, kisisel_giris_durumu, numara_hesabi, rol_gerekli
from app.modeller import Donem, GirisKodu, IslemKaydi, Kullanici, PanelGecmisi, Rol, SistemAyari
from app.okuma.baglanti import baglantiyi_dene, saglayici_bilgisi
from app.personel_eposta import AdresHatasi, kisisel_eposta_degistir
from app.veritabani import db_oturumu

router = APIRouter(prefix="/api/yonetim")
BASKAN = rol_gerekli(Rol.baskan)


class Degisiklik(BaseModel):
    donem_id: int
    tur: str = Field(max_length=20)
    anahtar: str = Field(max_length=100)
    deger: Any = None


class YeniMadde(BaseModel):
    donem_id: int
    belge: str = Field(max_length=50)
    aciklama: str = Field(max_length=300)


def _donem(db: Session, donem_id: int | None) -> Donem:
    donem = db.get(Donem, donem_id) if donem_id is not None else \
        db.scalars(select(Donem).order_by(Donem.yil.desc(), Donem.id.desc())).first()
    if donem is None:
        raise HTTPException(404, "Dönem bulunamadı.")
    return donem


@router.get("/panel")
def panel_getir(donem_id: int | None = None, kullanici: Kullanici = Depends(BASKAN),
                db: Session = Depends(db_oturumu)) -> dict:
    donem = _donem(db, donem_id)
    donemler = db.scalars(select(Donem).order_by(Donem.yil.desc(), Donem.staj_turu)).all()
    veri = panel.panel_verisi(db, donem)
    if demo.demo_mu(kullanici):     # değişiklik geçmişinde gerçek kişilerin adı görünmez
        veri["gecmis"] = [{**g, "kim": None} for g in veri["gecmis"]]
    return {**veri,
            "donemler": [{"id": d.id, "yil": d.yil, "staj_turu": d.staj_turu.value} for d in donemler]}


@router.post("/onizle")
def onizle(istek: Degisiklik, _: Kullanici = Depends(BASKAN), db: Session = Depends(db_oturumu)) -> dict:
    """Kaydetmeden önce: kaç başvuru etkilenir? Hiçbir şey kaydedilmez."""
    try:
        return panel.onizle(db, _donem(db, istek.donem_id), istek.tur, istek.anahtar, istek.deger)
    except IsKuraliHatasi as e:
        db.rollback()
        raise _hata(e)


@router.post("/kaydet")
def kaydet(istek: Degisiklik, kullanici: Kullanici = Depends(BASKAN), db: Session = Depends(db_oturumu)) -> dict:
    demo.yalniz_gercek(kullanici)
    try:
        kayit = panel.kaydet(db, _donem(db, istek.donem_id), istek.tur, istek.anahtar, istek.deger, kullanici)
    except IsKuraliHatasi as e:
        db.rollback()
        raise _hata(e)
    db.commit()
    hemen_gonder()      # "Eksik var"a dönenlerin mesajı
    return {"gecmis_id": kayit.id, "etkilenen": kayit.etkilenen}


@router.post("/maddeler")
def madde_ekle(istek: YeniMadde, kullanici: Kullanici = Depends(BASKAN), db: Session = Depends(db_oturumu)) -> dict:
    demo.yalniz_gercek(kullanici)
    try:
        kayit = panel.madde_ekle(db, _donem(db, istek.donem_id), istek.belge, istek.aciklama, kullanici)
    except IsKuraliHatasi as e:
        db.rollback()
        raise _hata(e)
    db.commit()
    hemen_gonder()      # "Eksik var"a dönenlerin mesajı
    return {"gecmis_id": kayit.id, "no": int(kayit.anahtar)}


def _gecmis_kaydi(db: Session, gecmis_id: int) -> PanelGecmisi:
    kayit = db.get(PanelGecmisi, gecmis_id)
    if kayit is None:
        raise HTTPException(404, "Değişiklik bulunamadı.")
    return kayit


@router.post("/gecmis/{gecmis_id}/geri-al/onizle")
def geri_al_onizle(gecmis_id: int, _: Kullanici = Depends(BASKAN), db: Session = Depends(db_oturumu)) -> dict:
    kayit = _gecmis_kaydi(db, gecmis_id)
    try:
        return panel.onizle(db, db.get(Donem, kayit.donem_id), kayit.tur, kayit.anahtar, panel.geri_alma_degeri(kayit))
    except IsKuraliHatasi as e:
        db.rollback()
        raise _hata(e)


@router.post("/gecmis/{gecmis_id}/geri-al")
def geri_al(gecmis_id: int, kullanici: Kullanici = Depends(BASKAN), db: Session = Depends(db_oturumu)) -> dict:
    """Eski değere döner; geri alma da yeni bir değişiklik olarak geçmişe yazılır."""
    demo.yalniz_gercek(kullanici)
    kayit = _gecmis_kaydi(db, gecmis_id)
    try:
        yeni = panel.kaydet(db, db.get(Donem, kayit.donem_id), kayit.tur, kayit.anahtar,
                            panel.geri_alma_degeri(kayit), kullanici, geri_alinan=kayit)
    except IsKuraliHatasi as e:
        db.rollback()
        raise _hata(e)
    db.commit()
    hemen_gonder()      # "Eksik var"a dönenlerin mesajı
    return {"gecmis_id": yeni.id, "etkilenen": yeni.etkilenen}


@router.post("/test-eposta")
def test_epostasi(kullanici: Kullanici = Depends(BASKAN), db: Session = Depends(db_oturumu)) -> dict:
    """E-posta ayarlarını dener: başkanın kendi adresine hemen bir deneme e-postası gönderir."""
    demo.yalniz_gercek(kullanici)
    gonderildi, mesaj = deneme_epostasi_gonder(db, kullanici)
    return {"gonderildi": gonderildi, "alici": kullanici.eposta, "yontem": eposta_yontemi(), "mesaj": mesaj}


@router.get("/yapay-zeka")
def yapay_zeka_bilgisi(_: Kullanici = Depends(BASKAN)) -> dict:
    """Kullanılan sağlayıcı ve model (salt okunur; .env'den değişir). Dışarıya istek gitmez."""
    return saglayici_bilgisi()


@router.post("/yapay-zeka/dene")
def yapay_zeka_dene(kullanici: Kullanici = Depends(BASKAN)) -> dict:
    """Seçili sağlayıcıya küçük bir deneme isteği atar; belge ya da kişi bilgisi gitmez."""
    demo.yalniz_gercek(kullanici)
    return baglantiyi_dene()


# --- Öğrenci girişi: kişisel e-posta -------------------------------------------------------


class AcikKapali(BaseModel):
    acik: bool


class NumaraIstegi(BaseModel):
    ogrenci_no: str = Field(max_length=20)


@router.get("/ogrenci-girisi")
def ogrenci_girisi(_: Kullanici = Depends(BASKAN), db: Session = Depends(db_oturumu)) -> dict:
    """Kişisel e-postayla öğrenci girişi: .env'deki (sunucu) ve paneldeki değer."""
    return kisisel_giris_durumu(db)


@router.post("/ogrenci-girisi")
def ogrenci_girisi_degistir(istek: AcikKapali, kullanici: Kullanici = Depends(BASKAN),
                            db: Session = Depends(db_oturumu)) -> dict:
    """Paneldeki değeri değiştirir; .env'de kapalıysa giriş yine kapalı kalır. Değişiklik işlem kaydına yazılır."""
    demo.yalniz_gercek(kullanici)
    kayit = db.get(SistemAyari, KISISEL_AYAR)
    eski = True if kayit is None else kayit.acik
    if kayit is None:
        kayit = SistemAyari(ad=KISISEL_AYAR, acik=istek.acik)
        db.add(kayit)
    kayit.acik, kayit.degistiren_id = istek.acik, kullanici.id
    db.add(IslemKaydi(kullanici_id=kullanici.id, islem="kisisel_eposta_girisi",
                      eski="açık" if eski else "kapalı", yeni="açık" if istek.acik else "kapalı"))
    db.commit()
    return kisisel_giris_durumu(db)


def _ogrenci_hesabi(db: Session, ogrenci_no: str, isteyen: Kullanici) -> Kullanici:
    numara = ogrenci_no.strip().replace(" ", "")
    kullanici = numara_hesabi(db, numara) if numara else None
    if kullanici is None or not demo.ayni_dunya(isteyen, kullanici):
        raise HTTPException(404, "Bu numarayla öğrenci hesabı yok.")
    return kullanici


def _hesap_bilgisi(k: Kullanici) -> dict:
    return {"ad_soyad": k.ad_soyad, "ogrenci_no": k.ogrenci_no, "telefon": k.telefon, "okul_eposta": k.eposta,
            "kisisel_eposta": k.kisisel_eposta, "okul_dogrulandi": k.okul_dogrulandi}


@router.get("/ogrenci-hesabi")
def ogrenci_hesabi(ogrenci_no: str, kullanici: Kullanici = Depends(BASKAN),
                   db: Session = Depends(db_oturumu)) -> dict:
    return _hesap_bilgisi(_ogrenci_hesabi(db, ogrenci_no, kullanici))


@router.post("/ogrenci-hesabi/kisisel-eposta-sifirla")
def kisisel_eposta_sifirla(istek: NumaraIstegi, kullanici: Kullanici = Depends(BASKAN),
                           db: Session = Depends(db_oturumu)) -> dict:
    """Hesaba bağlı kişisel e-postayı kaldırır: öğrenci okul e-postasıyla ya da yeni bir kişisel adresle girer.
    O adrese gönderilmiş, kullanılmamış kodlar iptal olur. Değişiklik işlem kaydına yazılır."""
    ogrenci = _ogrenci_hesabi(db, istek.ogrenci_no, kullanici)
    eski = ogrenci.kisisel_eposta
    if eski is None:
        raise HTTPException(400, "Bu hesaba bağlı kişisel e-posta yok.")
    db.execute(update(GirisKodu).where(GirisKodu.eposta == eski, GirisKodu.kullanildi.is_(False))
               .values(iptal=True))
    ogrenci.kisisel_eposta = None
    db.add(IslemKaydi(kullanici_id=kullanici.id, islem="kisisel_eposta_sifirlandi", eski=eski[:100],
                      ayrinti={"ogrenci_id": ogrenci.id}))
    db.commit()
    return _hesap_bilgisi(ogrenci)


class OgrenciBilgileriIstegi(NumaraIstegi):
    ad_soyad: str = Field(max_length=200)
    telefon: str = Field(max_length=20)


@router.post("/ogrenci-hesabi/bilgiler")
def ogrenci_bilgilerini_duzelt(istek: OgrenciBilgileriIstegi, kullanici: Kullanici = Depends(BASKAN),
                               db: Session = Depends(db_oturumu)) -> dict:
    """Başkan öğrencinin ad soyadını ve telefonunu her zaman düzeltir (biçim kuralları aynı; kayda geçer).
    Öğrencideki başvurularda formlar eskiyebilir; komisyona gönderilmiş başvurular geri gönderilmez."""
    ogrenci = _ogrenci_hesabi(db, istek.ogrenci_no, kullanici)
    try:
        eskiyen = ogrenci_bilgileri.bilgileri_degistir(db, ogrenci, istek.ad_soyad, istek.telefon,
                                                       degistiren=kullanici, baskan=True)
    except IsKuraliHatasi as e:
        db.rollback()
        raise _hata(e)
    db.commit()
    return {**_hesap_bilgisi(ogrenci), "eskiyen_formlar": eskiyen}


# --- Personelin kişisel e-postası ------------------------------------------------------------


class PersonelEpostaIstegi(BaseModel):
    kullanici_id: int
    kisisel_eposta: str = Field(default="", max_length=255)    # boş: siler


def _personel_bilgisi(k: Kullanici) -> dict:
    return {"id": k.id, "ad_soyad": k.ad_soyad, "rol": k.rol.value, "eposta": k.eposta,
            "kisisel_eposta": k.kisisel_eposta}


@router.get("/personel")
def personel_listesi(kullanici: Kullanici = Depends(BASKAN), db: Session = Depends(db_oturumu)) -> list[dict]:
    """Personel hesapları (başkan, üye, danışman, büro): kurum ve kişisel e-postası."""
    hesaplar = db.scalars(select(Kullanici).where(Kullanici.rol != Rol.ogrenci)
                          .order_by(Kullanici.ad_soyad, Kullanici.eposta)).all()
    return [_personel_bilgisi(k) for k in hesaplar if demo.ayni_dunya(kullanici, k)]


@router.post("/personel/kisisel-eposta")
def personel_kisisel_eposta(istek: PersonelEpostaIstegi, kullanici: Kullanici = Depends(BASKAN),
                            db: Session = Depends(db_oturumu)) -> dict:
    """Personelin kişisel e-postasını yazar ya da siler (boş). Eski adrese gönderilmiş kodlar iptal olur;
    değişiklik işlem kaydına yazılır."""
    demo.yalniz_gercek(kullanici)
    personel = db.get(Kullanici, istek.kullanici_id)
    if personel is None or personel.rol == Rol.ogrenci:
        raise HTTPException(404, "Personel hesabı bulunamadı.")
    try:
        kisisel_eposta_degistir(db, personel, istek.kisisel_eposta, kullanici)
    except AdresHatasi as e:
        db.rollback()
        raise HTTPException(400, str(e))
    db.commit()
    return _personel_bilgisi(personel)
