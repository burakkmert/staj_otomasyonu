"""Portal (M1): herkese açık ana sayfa verisi, boş formlar, staj süreci için ayarlar; duyuru yönetimi.

- GET /api/portal: açık duyurular, bu yılın yaz başvuru dönemi, indirilebilir formlar ve
  "Staj süreci" sayfasının kullandığı ayarlar (sayılar ve açık/kapalı şartlar). Girişsiz açılır.
- GET /api/portal/formlar/{tur}: boş EK-1, EK-1A, EK-2, sicil fişi ve staj defterinin kapak ve sayfa
  şablonları (bos_formlar/, taslak 9). EK-3'ü sistem doldurur, portalda yok. Panelde kapalı şartın
  formu (EK-2, sicil fişi, staj defteri) listede görünmez ve inmez; dosyası olmayan form listelenmez.
- /api/yonetim/duyurular: yalnızca komisyon başkanı ekler, düzenler, kapatır. Duyuru silinmez;
  kapatılan duyuru ana sayfadan ve soru-cevabın kaynağından çıkar. Her işlem işlem kaydına yazılır.
"""

from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import ayarlar, basvuru_islemleri as bi, demo, saat
from app.giris import rol_gerekli
from app.modeller import Donem, Duyuru, IslemKaydi, Kullanici, Rol
from app.sohbet import parcalar
from app.takvim import bahar_butunlemesi_son_gun
from app.tarih import basvuru_acik_mi, en_erken_baslangic
from app.veritabani import db_oturumu
from app.yapilandirma import yapilandirma

router = APIRouter()
BASKAN = rol_gerekli(Rol.baskan)

# Portalda indirilebilen formlar: (tür, dosya, ad, açıklama, panelde bağlı olduğu şart)
FORMLAR = (
    ("EK-1", "EK-1.docx", "EK-1 kabul formu", "Yaz stajı için", None),
    ("EK-1A", "EK-1A.docx", "EK-1A kabul formu", "Dönem içi staj için", None),
    ("EK-2", "EK-2.docx", "EK-2 ücret formu", "Ücret alan öğrenci için", "ek2"),
    ("SICIL", "Sicil_fisi.docx", "Sicil fişi", "İşyeri doldurur, kapalı zarfla teslim edilir", "sicil_fisi"),
    ("DEFTER-KAPAK", "Staj_defteri_kapak.docx", "Staj defteri kapağı", "Defterin ilk sayfası", "staj_defteri"),
    ("DEFTER-SAYFA", "Staj_defteri_sayfa.docx", "Staj defteri sayfası", "Her staj günü için en az bir sayfa", "staj_defteri"),
)
DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
# "Staj süreci" sayfasının metinlerine giren ayarlar
SAYILAR = ("zorunlu_staj_sayisi", "staj_suresi_is_gunu", "donem_ici_basvuru_son_gun", "teslim_en_az_gun_once",
           "ucret_alt_sinir_yuzde", "teslim_suresi_gun", "vlog_en_az_dakika")
SARTLAR = ("ek2", "staj_defteri", "vlog", "banka_dekontu", "sicil_fisi")


def _ayar(db: Session, donem_id: int, ad: str):
    try:
        return ayarlar.deger(db, donem_id, ad)
    except ayarlar.AyarBulunamadi:
        return None


def _yil() -> int:
    bugun = saat.bugun()
    return bugun.year if bugun.month <= 9 else bugun.year + 1


def _donem(db: Session) -> Donem | None:
    try:
        return bi.yaz_donemi(db, _yil())
    except bi.IsKuraliHatasi:
        return None


def duyuru_bilgisi(d: Duyuru) -> dict:
    return {"id": d.id, "baslik": d.baslik, "metin": d.metin, "acik": d.acik,
            "olusturma": d.olusturma, "guncelleme": d.guncelleme, "kapanis": d.kapanis}


@router.get("/api/portal")
def portal(db: Session = Depends(db_oturumu)) -> dict:
    donem = _donem(db)
    donem_bilgisi = None
    sayilar: dict = {}
    sartlar: dict = {s: True for s in SARTLAR}
    if donem is not None:
        butunleme = bahar_butunlemesi_son_gun(db, bi.akademik_yil(donem.yil))
        bugun = saat.bugun()
        donem_bilgisi = {
            "yil": donem.yil,
            "acilis": donem.acilis,
            "kapanis": donem.kapanis,
            "acik": basvuru_acik_mi(bugun, donem.acilis, donem.kapanis,
                                    _ayar(db, donem.id, "basvuru_ek_sure_gun") or 0),
            "acilmadi": bool(donem.acilis and bugun < donem.acilis),
            "en_erken_baslangic": en_erken_baslangic(butunleme) if butunleme else None,
        }
        for ad in SAYILAR:
            try:
                sayilar[ad] = ayarlar.deger(db, donem.id, ad)
            except ayarlar.AyarBulunamadi:
                pass
        for ad in SARTLAR:
            try:
                sartlar[ad] = ayarlar.acik_mi(db, donem.id, ad)
            except ayarlar.AyarBulunamadi:
                pass

    surumler = {}
    if donem is not None:
        try:
            surumler = ayarlar.deger(db, donem.id, "form_surumleri") or {}
        except ayarlar.AyarBulunamadi:
            pass
    formlar = []
    klasor = Path(yapilandirma().bos_formlar_klasoru)
    for tur, dosya, ad, aciklama, sart in FORMLAR:
        if sart and not sartlar.get(sart, True) or not (klasor / dosya).is_file():
            continue
        s = surumler.get(tur) or {}
        formlar.append({
            "tur": tur, "ad": ad, "aciklama": aciklama, "adres": f"/api/portal/formlar/{tur}",
            "dokuman_no": s.get("dokuman_no"), "revizyon_no": s.get("revizyon_no"),
            "revizyon_tarihi": s.get("revizyon_tarihi"),
        })

    duyurular = db.scalars(select(Duyuru).where(Duyuru.acik.is_(True)).order_by(Duyuru.id.desc()))
    return {
        "duyurular": [duyuru_bilgisi(d) for d in duyurular],
        "donem": donem_bilgisi,
        "formlar": formlar,
        "sayilar": sayilar,
        "sartlar": sartlar,
    }


@router.get("/api/portal/formlar/{tur}")
def bos_form(tur: str, db: Session = Depends(db_oturumu)):
    kayit = next((f for f in FORMLAR if f[0] == tur.upper()), None)
    if kayit is None:
        raise HTTPException(404, "Boş form bulunamadı.")
    _tur, dosya, _ad, _aciklama, sart = kayit
    donem = _donem(db)
    if sart and donem is not None:
        try:
            if not ayarlar.acik_mi(db, donem.id, sart):
                raise HTTPException(404, "Bu form bu dönem istenmiyor.")
        except ayarlar.AyarBulunamadi:
            pass
    yol = Path(yapilandirma().bos_formlar_klasoru) / dosya
    if not yol.is_file():
        raise HTTPException(404, "Boş form bulunamadı.")
    return FileResponse(
        yol, filename=dosya, media_type=DOCX,
        headers={"X-Content-Type-Options": "nosniff"},
    )


# --- Duyuru yönetimi (yalnızca komisyon başkanı) ------------------------------------


class DuyuruIstegi(BaseModel):
    baslik: str = Field(min_length=1, max_length=200)
    metin: str = Field(min_length=1, max_length=5000)


def _temiz(istek: DuyuruIstegi) -> tuple[str, str]:
    baslik, metin = istek.baslik.strip(), istek.metin.strip()
    if not baslik or not metin:
        raise HTTPException(422, "Başlık ve metin boş olamaz.")
    return baslik, metin


def _duyuru(db: Session, duyuru_id: int) -> Duyuru:
    d = db.get(Duyuru, duyuru_id)
    if d is None:
        raise HTTPException(404, "Duyuru bulunamadı.")
    return d


def _kaydet(db: Session, kullanici: Kullanici, islem: str, d: Duyuru) -> dict:
    db.flush()
    parcalar.duyurulari_guncelle(db)
    db.add(IslemKaydi(kullanici_id=kullanici.id, islem=islem, yeni=d.baslik[:100], ayrinti={"duyuru_id": d.id}))
    db.commit()
    db.refresh(d)
    return duyuru_bilgisi(d)


@router.get("/api/yonetim/duyurular")
def duyurular(_: Kullanici = Depends(BASKAN), db: Session = Depends(db_oturumu)) -> list[dict]:
    """Açıklar üstte, kapatılanlar altta; ikisi de en yeniden eskiye."""
    liste = db.scalars(select(Duyuru).order_by(Duyuru.acik.desc(), Duyuru.id.desc()))
    return [duyuru_bilgisi(d) for d in liste]


@router.post("/api/yonetim/duyurular")
def duyuru_ekle(istek: DuyuruIstegi, kullanici: Kullanici = Depends(BASKAN), db: Session = Depends(db_oturumu)) -> dict:
    demo.yalniz_gercek(kullanici)
    baslik, metin = _temiz(istek)
    d = Duyuru(baslik=baslik, metin=metin, acik=True, olusturan_id=kullanici.id)
    db.add(d)
    return _kaydet(db, kullanici, "duyuru_eklendi", d)


@router.put("/api/yonetim/duyurular/{duyuru_id}")
def duyuru_duzenle(duyuru_id: int, istek: DuyuruIstegi, kullanici: Kullanici = Depends(BASKAN),
                   db: Session = Depends(db_oturumu)) -> dict:
    demo.yalniz_gercek(kullanici)
    d = _duyuru(db, duyuru_id)
    if not d.acik:
        raise HTTPException(409, "Kapatılmış duyuru düzenlenemez.")
    d.baslik, d.metin = _temiz(istek)
    d.guncelleyen_id, d.guncelleme = kullanici.id, saat.simdi()
    return _kaydet(db, kullanici, "duyuru_duzenlendi", d)


@router.post("/api/yonetim/duyurular/{duyuru_id}/kapat")
def duyuru_kapat(duyuru_id: int, kullanici: Kullanici = Depends(BASKAN), db: Session = Depends(db_oturumu)) -> dict:
    demo.yalniz_gercek(kullanici)
    d = _duyuru(db, duyuru_id)
    if not d.acik:
        raise HTTPException(409, "Duyuru zaten kapalı.")
    d.acik, d.kapatan_id, d.kapanis = False, kullanici.id, saat.simdi()
    return _kaydet(db, kullanici, "duyuru_kapatildi", d)
