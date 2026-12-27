"""Soru-cevap uçları (hoca_kararlari 10. bölüm).

Herkese açık:
- POST /api/sohbet/sor: herkes sorabilir. Girişsiz sorularda IP başına dakikalık sınır var.
- GET /api/sohbet/sss: komisyonun onayladığı sorular ve cevaplar (aranabilir).
Giriş yapan:
- GET /api/sohbet/sorularim: kendi soruları ve cevapları.
- POST /api/sohbet/sorular/{id}/ilet: gösterilen cevaptan tatmin olmayan soruyu komisyona iletir.
Komisyon (başkan ve üye):
- GET /api/hoca/sorular: bekleyen (komisyonda ve yapay zekâ cevapları), cevaplanan, alakasız, hepsi.
- POST /api/hoca/sorular/{id}/cevap: cevabı onaylar ya da değiştirir; cevap kaynağa eklenir, soran öğrenciye
  bildirim gider. Onaylı bir cevabı düzeltmek için de kullanılır.
- POST /api/hoca/sorular/{id}/alakasiz: soruyu stajla ilgisiz diye kapatır.
- POST /api/hoca/sorular/{id}/kaldir: onaylı cevabı herkese açık listeden ve kaynaktan kaldırır.
- POST /api/hoca/sorular/ice-aktar, GET /api/hoca/sorular/sablon.csv: geçmiş soru-cevaplar.
- GET/POST/DELETE /api/hoca/kaynaklar: yönetmelik, yönerge, el kitabı gibi kaynak belgeler.
"""

import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, Response, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app import demo, depolama, saat
from app.giris import gecerli_kullanici, istege_bagli_kullanici
from app.hoca_api import KOMISYON
from app.modeller import IslemKaydi, KaynakBelge, KaynakParcasi, Kullanici, SohbetSorusu, SoruDurumu
from app.sohbet import arama, bildirim, cevapla, ice_aktarma, kaynak_belge, parcalar, sinir
from app.sohbet.metin import terimler
from app.veritabani import db_oturumu
from app.yapilandirma import yapilandirma

router = APIRouter()

KOMISYONA_ILETILDI = "Sorunuz komisyona iletildi. Cevaplandığında size bildirim gönderilecektir."
ALAKASIZ_MESAJI = ("Bu bölüm yalnızca staj sorularını cevaplar. Başvuru, formlar, staj günleri ya da staj sonu "
                   "belgeleri hakkında bir sorunuz varsa yazabilirsiniz.")
YZ_NOTU = "Yapay zekâ cevabı, komisyon değiştirebilir veya onaylayabilir."
DURUM_ADLARI = {
    SoruDurumu.onayli.value: "Komisyonun onaylı cevabı",
    SoruDurumu.yz_cevabi.value: "Yapay zekâ cevabı",
    SoruDurumu.komisyonda.value: "Komisyonda",
    SoruDurumu.komisyon_cevapladi.value: "Komisyon cevapladı",
    SoruDurumu.alakasiz.value: "Stajla ilgili değil",
}
ILETILEBILIR = (SoruDurumu.yz_cevabi.value, SoruDurumu.onayli.value)


class SoruIstegi(BaseModel):
    soru: str = Field(max_length=2000)    # asıl sınır SOHBET_SORU_EN_UZUN, aşağıda


class CevapIstegi(BaseModel):
    cevap: str = Field(min_length=1, max_length=5000)


def istemci_ip(request: Request) -> str:
    """Vite vekili gerçek adresi X-Forwarded-For'un sonuna ekler; istemcinin yazdığı baştaki
    değerlere güvenilmez."""
    ileten = request.headers.get("x-forwarded-for")
    if ileten:
        return ileten.split(",")[-1].strip()
    return request.client.host if request.client else "bilinmiyor"


def _gorunen_cevap(s: SohbetSorusu) -> tuple[str | None, str | None]:
    """Soranın gördüğü cevap ve kimden geldiği. Komisyondaki sorunun yapay zekâ cevabı ya da parçaları
    gösterilmez (öğrenci ilettiyse daha önce gördüğü cevap kalır)."""
    if s.durum == SoruDurumu.onayli.value:
        onayli = s.onayli_soru
        return (onayli.hoca_cevabi if onayli is not None and onayli.hoca_cevabi else s.cevap), "komisyon"
    if s.durum == SoruDurumu.yz_cevabi.value:
        return s.cevap, "yapay_zeka"
    if s.durum == SoruDurumu.komisyon_cevapladi.value:
        return s.hoca_cevabi, "komisyon"
    return None, None


def soru_bilgisi(s: SohbetSorusu) -> dict:
    cevap, kim = _gorunen_cevap(s)
    kaynaklar = (s.kaynaklar or []) if s.durum == SoruDurumu.yz_cevabi.value else []
    mesaj = None
    if s.durum == SoruDurumu.komisyonda.value:
        mesaj = KOMISYONA_ILETILDI
    elif s.durum == SoruDurumu.alakasiz.value:
        mesaj = ALAKASIZ_MESAJI
    elif s.durum == SoruDurumu.yz_cevabi.value:
        mesaj = YZ_NOTU
    return {
        "id": s.id,
        "soru": s.soru,
        "durum": s.durum,
        "durum_metni": DURUM_ADLARI.get(s.durum, s.durum),
        "cevap": cevap,
        "cevaplayan": kim,
        "mesaj": mesaj,
        "iletilebilir": s.durum in ILETILEBILIR and s.soran_id is not None,
        "iletildi": s.iletildi,
        "kaynaklar": [{"kaynak": k["kaynak"], "kaynak_adi": k["kaynak_adi"], "bolum": k["bolum"]} for k in kaynaklar],
        "olusturma": s.olusturma,
        "cevap_zamani": s.cevap_zamani,
    }


@router.post("/api/sohbet/sor")
def sor(
    istek: SoruIstegi,
    request: Request,
    kullanici: Kullanici | None = Depends(istege_bagli_kullanici),
    db: Session = Depends(db_oturumu),
) -> dict:
    ayar = yapilandirma()
    soru = " ".join(istek.soru.split())
    if not soru:
        raise HTTPException(422, "Sorunuzu yazın.")
    if len(soru) > ayar.sohbet_soru_en_uzun:
        raise HTTPException(422, f"Soru en çok {ayar.sohbet_soru_en_uzun} karakter olabilir.")
    if kullanici is None and not sinir.izin_var(istemci_ip(request), ayar.sohbet_dakikada_soru):
        raise HTTPException(429, "Çok sık soru sordunuz. Bir dakika sonra yeniden deneyin.")
    kayit = cevapla.sor(db, soru, kullanici)
    db.commit()
    db.refresh(kayit)
    bilgi = soru_bilgisi(kayit)
    bilgi["girisli"] = kullanici is not None
    return bilgi


@router.get("/api/sohbet/sorularim")
def sorularim(kullanici: Kullanici = Depends(gecerli_kullanici), db: Session = Depends(db_oturumu)) -> list[dict]:
    sorular = db.scalars(select(SohbetSorusu).where(SohbetSorusu.soran_id == kullanici.id)
                         .order_by(SohbetSorusu.id.desc()))
    return [soru_bilgisi(s) for s in sorular]


@router.post("/api/sohbet/sorular/{soru_id}/ilet")
def komisyona_ilet(soru_id: int, kullanici: Kullanici = Depends(gecerli_kullanici),
                   db: Session = Depends(db_oturumu)) -> dict:
    soru = db.get(SohbetSorusu, soru_id)
    if soru is None or soru.soran_id != kullanici.id:
        raise HTTPException(404, "Soru bulunamadı.")
    if soru.durum not in ILETILEBILIR:
        raise HTTPException(409, "Bu soru zaten komisyonda ya da cevaplanmış.")
    cevapla.komisyona_ilet(db, soru)
    db.add(IslemKaydi(kullanici_id=kullanici.id, islem="soru_iletildi", ayrinti={"soru_id": soru.id}))
    db.commit()
    db.refresh(soru)
    return soru_bilgisi(soru)


def _onayli_sorgu():
    return select(SohbetSorusu).where(SohbetSorusu.durum == SoruDurumu.komisyon_cevapladi.value,
                                      SohbetSorusu.kaynak_olsun.is_(True))


@router.get("/api/sohbet/sss")
def sik_sorulanlar(ara: str = "", db: Session = Depends(db_oturumu)) -> list[dict]:
    """Herkese açık onaylı soru-cevaplar. ara verilirse PostgreSQL metin aramasıyla süzülür."""
    ara = " ".join(ara.split())[:200]
    if ara:
        t = terimler(ara)
        bulunan = [b for b in arama.adaylar(db, t, parcalar.KAYNAK_HOCA) if b.kapsama >= 0.5]
        bulunan.sort(key=lambda b: (-b.kapsama, -b.puan))
        idler = [b.parca.ref_id for b in bulunan]
        sorular = {s.id: s for s in db.scalars(_onayli_sorgu().where(SohbetSorusu.id.in_(idler)))} if idler else {}
        liste = [sorular[i] for i in idler if i in sorular]
    else:
        liste = list(db.scalars(_onayli_sorgu().order_by(SohbetSorusu.cevap_zamani.desc().nullslast(),
                                                         SohbetSorusu.id.desc()).limit(300)))
    return [{"id": s.id, "soru": s.soru, "cevap": s.hoca_cevabi, "tarih": s.cevap_zamani} for s in liste]


# --- Komisyon ----------------------------------------------------------------------------------------

SEKMELER = {
    "bekleyen": [SoruDurumu.komisyonda.value, SoruDurumu.yz_cevabi.value],
    "cevaplanan": [SoruDurumu.komisyon_cevapladi.value],
    "alakasiz": [SoruDurumu.alakasiz.value],
    "hepsi": [d.value for d in SoruDurumu],
}


def hoca_soru_bilgisi(s: SohbetSorusu) -> dict:
    soran = s.soran
    return {
        **soru_bilgisi(s),
        "soran": (soran.ad_soyad or soran.eposta) if soran else None,
        "neden": s.neden,
        "neden_metni": cevapla.NEDENLER.get(s.neden) if s.neden else None,
        "yz_cevabi": s.cevap,
        "bakilan_bolumler": [{"kaynak_adi": k["kaynak_adi"], "bolum": k["bolum"]} for k in (s.kaynaklar or [])],
        "komisyon_cevabi": s.hoca_cevabi,
        "listede": s.kaynak_olsun,
        "ice_aktarildi": s.ice_aktarildi,
        "saglayici": s.saglayici,
    }


@router.get("/api/hoca/sorular")
def hoca_sorulari(durum: str = "bekleyen", kullanici: Kullanici = Depends(KOMISYON),
                  db: Session = Depends(db_oturumu)) -> dict:
    if durum not in SEKMELER:
        raise HTTPException(422, "Bilinmeyen sekme.")
    # Demo hesabı yalnız demo hesaplarının sorularını, gerçek komisyon yalnız gerçek soruları görür
    demo_soranlar = select(Kullanici.id).where(Kullanici.eposta.like(demo.ON_EK + "%" + demo.ALAN))
    dunya = (SohbetSorusu.soran_id.in_(demo_soranlar) if demo.demo_mu(kullanici)
             else or_(SohbetSorusu.soran_id.is_(None), SohbetSorusu.soran_id.not_in(demo_soranlar)))
    sorular = db.scalars(select(SohbetSorusu).where(SohbetSorusu.durum.in_(SEKMELER[durum]), dunya)
                         .order_by(SohbetSorusu.id.desc()).limit(500))
    sayilar = dict(db.execute(select(SohbetSorusu.durum, func.count()).where(dunya)
                              .group_by(SohbetSorusu.durum)).all())
    return {
        "sorular": [hoca_soru_bilgisi(s) for s in sorular],
        "bekleyen": sum(sayilar.get(d, 0) for d in SEKMELER["bekleyen"]),
        "sayilar": {ad: sum(sayilar.get(d, 0) for d in durumlar) for ad, durumlar in SEKMELER.items()},
    }


def _soru(db: Session, soru_id: int, isteyen: Kullanici) -> SohbetSorusu:
    soru = db.get(SohbetSorusu, soru_id)
    if soru is None or not demo.ayni_dunya(isteyen, soru.soran):
        raise HTTPException(404, "Soru bulunamadı.")
    return soru


@router.post("/api/hoca/sorular/{soru_id}/cevap")
def hoca_cevapla(
    soru_id: int,
    istek: CevapIstegi,
    kullanici: Kullanici = Depends(KOMISYON),
    db: Session = Depends(db_oturumu),
) -> dict:
    soru = _soru(db, soru_id, kullanici)
    if soru.durum == SoruDurumu.onayli.value:
        raise HTTPException(409, "Bu soruya onaylı bir cevap gösterildi; o cevabı kendi sorusundan düzenleyin.")
    metin = istek.cevap.strip()
    if not metin:
        raise HTTPException(422, "Cevabı yazın.")
    eski_durum, eski_cevap = soru.durum, soru.hoca_cevabi
    onaylandi = soru.durum == SoruDurumu.yz_cevabi.value and metin == (soru.cevap or "").strip()
    soru.hoca_cevabi = metin
    soru.kaynak_olsun = not demo.demo_mu(kullanici)     # demo cevabı herkese açık listeye ve kaynağa girmez
    soru.cevaplayan_id = kullanici.id
    soru.cevap_zamani = saat.simdi()
    soru.durum = SoruDurumu.komisyon_cevapladi.value
    parcalar.hoca_cevabini_guncelle(db, soru)
    if eski_cevap != metin:
        bildirim.soran_ogrenciye(db, soru)
    db.add(IslemKaydi(kullanici_id=kullanici.id, islem="soru_cevaplandi", eski=eski_durum, yeni=soru.durum,
                      ayrinti={"soru_id": soru.id, "yz_cevabi_onaylandi": onaylandi}))
    db.commit()
    db.refresh(soru)
    return hoca_soru_bilgisi(soru)


@router.post("/api/hoca/sorular/{soru_id}/alakasiz")
def hoca_alakasiz(soru_id: int, kullanici: Kullanici = Depends(KOMISYON), db: Session = Depends(db_oturumu)) -> dict:
    soru = _soru(db, soru_id, kullanici)
    eski = soru.durum
    soru.durum, soru.neden, soru.kaynak_olsun = SoruDurumu.alakasiz.value, "alakasiz", False
    parcalar.hoca_cevabini_guncelle(db, soru)
    db.add(IslemKaydi(kullanici_id=kullanici.id, islem="soru_alakasiz", eski=eski, yeni=soru.durum,
                      ayrinti={"soru_id": soru.id}))
    db.commit()
    db.refresh(soru)
    return hoca_soru_bilgisi(soru)


@router.post("/api/hoca/sorular/{soru_id}/kaldir")
def hoca_listeden_kaldir(soru_id: int, kullanici: Kullanici = Depends(KOMISYON),
                         db: Session = Depends(db_oturumu)) -> dict:
    soru = _soru(db, soru_id, kullanici)
    if soru.durum != SoruDurumu.komisyon_cevapladi.value:
        raise HTTPException(409, "Yalnızca onaylı cevaplar listeden kaldırılabilir.")
    soru.kaynak_olsun = False
    parcalar.hoca_cevabini_guncelle(db, soru)
    db.add(IslemKaydi(kullanici_id=kullanici.id, islem="soru_listeden_kaldirildi", ayrinti={"soru_id": soru.id}))
    db.commit()
    db.refresh(soru)
    return hoca_soru_bilgisi(soru)


@router.get("/api/hoca/sorular/sablon.csv")
def ice_aktarma_sablonu(_: Kullanici = Depends(KOMISYON)) -> Response:
    return Response(ice_aktarma.sablon_csv(), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": 'attachment; filename="soru_cevap_sablonu.csv"'})


@router.post("/api/hoca/sorular/ice-aktar")
async def soru_cevap_ice_aktar(dosya: UploadFile = File(...), kullanici: Kullanici = Depends(KOMISYON),
                               db: Session = Depends(db_oturumu)) -> dict:
    demo.yalniz_gercek(kullanici)
    icerik = await dosya.read(5 * 1024 * 1024 + 1)
    if len(icerik) > 5 * 1024 * 1024:
        raise HTTPException(413, "Dosya 5 MB'tan büyük olamaz.")
    try:
        sonuc = ice_aktarma.ice_aktar(db, dosya.filename or "", icerik, kullanici)
    except ice_aktarma.IceAktarmaHatasi as e:
        raise HTTPException(422, str(e)) from None
    db.add(IslemKaydi(kullanici_id=kullanici.id, islem="soru_cevap_ice_aktarildi",
                      ayrinti={"eklenen": sonuc.eklenen, "atlanan": sonuc.atlanan}))
    db.commit()
    return {"eklenen": sonuc.eklenen, "atlanan": sonuc.atlanan, "notlar": sonuc.notlar[:50]}


# --- Kaynak belgeler -----------------------------------------------------------------------------------


def _belge_bilgisi(db: Session, b: KaynakBelge) -> dict:
    parca = db.scalar(select(func.count()).select_from(KaynakParcasi).where(
        KaynakParcasi.kaynak == parcalar.KAYNAK_BELGE, KaynakParcasi.ref_id == b.id))
    return {"id": b.id, "ad": b.ad, "boyut": b.boyut, "karakter": b.karakter, "parca": parca,
            "olusturma": b.olusturma}


KAYNAK_KLASORU = "kaynak_belgeler"


@router.get("/api/hoca/kaynaklar")
def kaynak_belgeler(_: Kullanici = Depends(KOMISYON), db: Session = Depends(db_oturumu)) -> list[dict]:
    return [_belge_bilgisi(db, b) for b in db.scalars(select(KaynakBelge).order_by(KaynakBelge.id.desc()))]


@router.post("/api/hoca/kaynaklar")
async def kaynak_belge_yukle(dosya: UploadFile = File(...), ad: str = Form(""),
                             kullanici: Kullanici = Depends(KOMISYON), db: Session = Depends(db_oturumu)) -> dict:
    demo.yalniz_gercek(kullanici)
    icerik = await dosya.read(kaynak_belge.EN_BUYUK_BAYT + 1)
    return kaynak_isle(db, kullanici, icerik, dosya.filename, ad)


def kaynak_isle(db: Session, kullanici: Kullanici, icerik: bytes, dosya_adi: str | None, ad: str) -> dict:
    """Kaynak belgeyi denetler, metnini çıkarır, saklar (veri/ ya da Blob) ve parçalarını yazar."""
    mime = kaynak_belge.mime_turu(dosya_adi or "")
    if mime is None:
        raise HTTPException(422, "Yalnızca PDF, Word (.docx), .txt ya da .md dosyası yüklenebilir.")
    try:
        metin = kaynak_belge.metin_cikar(icerik, mime)
    except kaynak_belge.BelgeOkunamadi as e:
        raise HTTPException(422, str(e)) from None
    ad = " ".join(ad.split())[:200] or Path(dosya_adi or "Belge").stem[:200]
    uzanti = Path(dosya_adi or "").suffix.lower()
    yol = f"{KAYNAK_KLASORU}/{uuid.uuid4().hex}{uzanti}"
    depolama.depo().yaz(yol, icerik, mime)
    belge = KaynakBelge(ad=ad, dosya_yolu=yol, mime_turu=mime, boyut=len(icerik), karakter=len(metin),
                        yukleyen_id=kullanici.id)
    db.add(belge)
    db.flush()
    parcalar.belgeyi_guncelle(db, belge, metin)
    db.add(IslemKaydi(kullanici_id=kullanici.id, islem="kaynak_belge_yuklendi", ayrinti={"belge_id": belge.id}))
    db.commit()
    return _belge_bilgisi(db, belge)


@router.delete("/api/hoca/kaynaklar/{belge_id}")
def kaynak_belge_sil(belge_id: int, kullanici: Kullanici = Depends(KOMISYON), db: Session = Depends(db_oturumu)) -> dict:
    demo.yalniz_gercek(kullanici)
    belge = db.get(KaynakBelge, belge_id)
    if belge is None:
        raise HTTPException(404, "Belge bulunamadı.")
    parcalar.belgeyi_guncelle(db, belge, None)
    yol = belge.dosya_yolu
    db.delete(belge)
    db.add(IslemKaydi(kullanici_id=kullanici.id, islem="kaynak_belge_silindi",
                      ayrinti={"belge_id": belge_id, "ad": belge.ad}))
    db.commit()
    if Path(yol).is_absolute():           # eski kayıtlar: tam disk yolu
        Path(yol).unlink(missing_ok=True)
    else:
        try:
            depolama.depo().sil(yol)
        except depolama.DosyaYok:
            pass
    return {"silindi": belge_id}
