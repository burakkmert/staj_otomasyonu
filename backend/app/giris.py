"""E-posta koduyla giriş (güncel_ayarlar 4. bölüm, Giriş ayarları ve Hesap açma).

Akış:
1. Kullanıcı e-postasını yazar. Alan adı izinli olmalı. Kod şu iki durumda üretilir:
   - kullanıcı kayıtlıysa,
   - kayıtlı değil ama öğrenci alan adından geliyorsa (hesabı 2. adımda açılacak).
   Kodun kendisi saklanmaz, yalnızca özeti (HMAC-SHA256) saklanır. Geliştirmede kod terminale yazılır.
2. Kullanıcı kodu girer. Kod doğruysa ve kişi kayıtlı değilse hesabı şimdi açılır; rolü her
   zaman öğrencidir. Ardından rol bilgisi taşıyan JWT, httpOnly çereze yazılır.
   Sayfadaki JavaScript bu çerezi okuyamaz.
3. Her istekte çerezdeki JWT doğrulanır; rol veritabanından okunur.

Hoca ve başkan hesapları kendiliğinden açılmaz; başkan ekler.
"""

import hashlib
import hmac
import logging
import secrets
from datetime import timedelta

import jwt
from fastapi import APIRouter, Cookie, Depends, HTTPException, Response, status
from pydantic import BaseModel
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app import saat
from app.bildirim.gonderim import giris_kodu_gonder
from app.bildirim.kurallar import cikis_yapti
from app.bildirim.zamanlayici import hemen_gonder
from app.modeller import GirisKodu, Kullanici, Rol
from app.veritabani import db_oturumu
from app.yapilandirma import yapilandirma

log = logging.getLogger("uvicorn.error")

KOD_HANE = 6
KOD_GECERLILIK = timedelta(minutes=10)
EN_COK_YANLIS = 5
YENI_KOD_BEKLEME = timedelta(seconds=60)
OTURUM_SURESI = timedelta(hours=8)
CEREZ_ADI = "staj_oturum"
JWT_ALGORITMA = "HS256"

GENEL_MESAJ = "E-posta adresi kayıtlıysa giriş kodu gönderildi."

router = APIRouter(prefix="/api/giris", tags=["giriş"])


# --- Yardımcılar -------------------------------------------------------------


def kod_ozeti(kod: str) -> str:
    anahtar = yapilandirma().jwt_gizli_anahtar.encode()
    return hmac.new(anahtar, kod.encode(), hashlib.sha256).hexdigest()


def _alan_adi(eposta: str) -> str | None:
    if eposta.count("@") != 1 or not eposta.split("@")[0]:
        return None
    return eposta.rsplit("@", 1)[1]


def alan_adi_izinli(eposta: str) -> bool:
    return _alan_adi(eposta) in yapilandirma().alan_adlari


def ogrenci_alan_adi_mi(eposta: str) -> bool:
    return _alan_adi(eposta) in yapilandirma().ogrenci_alan_adlari_kumesi


def jwt_uret(kullanici: Kullanici) -> str:
    simdi = saat.simdi()
    yuk = {
        "sub": str(kullanici.id),
        "rol": kullanici.rol.value,
        "iat": simdi,
        "exp": simdi + OTURUM_SURESI,
    }
    return jwt.encode(yuk, yapilandirma().jwt_gizli_anahtar, algorithm=JWT_ALGORITMA)


def _kullanici_bul(db: Session, eposta: str) -> Kullanici | None:
    return db.scalar(select(Kullanici).where(Kullanici.eposta == eposta))


# --- Uç noktalar -------------------------------------------------------------


class KodIstegi(BaseModel):
    eposta: str


class KodGirisi(BaseModel):
    # Yalnızca bu iki alan okunur; istekte "rol" gönderilse de dikkate alınmaz.
    eposta: str
    kod: str


@router.post("/kod-iste")
def kod_iste(istek: KodIstegi, db: Session = Depends(db_oturumu)) -> dict:
    eposta = istek.eposta.strip().lower()
    if not alan_adi_izinli(eposta):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Okul e-posta adresinizle giriş yapın.")

    if _kullanici_bul(db, eposta) is None and not ogrenci_alan_adi_mi(eposta):
        # Kimin kayıtlı olduğu dışarıdan anlaşılmasın diye aynı mesaj döner.
        if yapilandirma().gelistirme:
            log.info("[GELİŞTİRME] %s kayıtlı değil, kod üretilmedi.", eposta)
        return {"mesaj": GENEL_MESAJ}

    simdi = saat.simdi()
    son_kod = db.scalar(
        select(GirisKodu)
        .where(GirisKodu.eposta == eposta)
        .order_by(GirisKodu.olusturma.desc())
        .limit(1)
    )
    if son_kod is not None and simdi - son_kod.olusturma < YENI_KOD_BEKLEME:
        kalan = YENI_KOD_BEKLEME - (simdi - son_kod.olusturma)
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            f"Yeni kod için {int(kalan.total_seconds()) + 1} saniye bekleyin.",
        )

    # Yeni kod gelince eskiler geçersiz olur.
    db.execute(
        update(GirisKodu)
        .where(GirisKodu.eposta == eposta, GirisKodu.kullanildi.is_(False))
        .values(iptal=True)
    )
    kod = f"{secrets.randbelow(10**KOD_HANE):0{KOD_HANE}d}"
    if yapilandirma().gelistirme and yapilandirma().e2e_giris_kodu:
        kod = yapilandirma().e2e_giris_kodu   # yalnızca uçtan uca testlerde (e2e/)
    kayit = GirisKodu(
        eposta=eposta,
        kod_ozeti=kod_ozeti(kod),
        olusturma=simdi,
        son_gecerlilik=simdi + KOD_GECERLILIK,
    )
    db.add(kayit)
    db.commit()

    if yapilandirma().gelistirme:
        log.warning("[GELİŞTİRME] %s için giriş kodu: %s", eposta, kod)
    # Kod e-postayla gider (geliştirmede Mailpit'e). Gönderilemezse de aynı mesaj döner.
    giris_kodu_gonder(db, eposta, kod, kayit.id, _kullanici_bul(db, eposta), KOD_GECERLILIK)
    return {"mesaj": GENEL_MESAJ}


@router.post("/kod-gir")
def kod_gir(istek: KodGirisi, response: Response, db: Session = Depends(db_oturumu)) -> dict:
    eposta = istek.eposta.strip().lower()
    hata = HTTPException(status.HTTP_400_BAD_REQUEST, "Kod yanlış ya da süresi dolmuş. Yeni kod isteyin.")

    kayit = db.scalar(
        select(GirisKodu)
        .where(
            GirisKodu.eposta == eposta,
            GirisKodu.kullanildi.is_(False),
            GirisKodu.iptal.is_(False),
        )
        .order_by(GirisKodu.olusturma.desc())
        .limit(1)
    )
    if kayit is None or saat.simdi() > kayit.son_gecerlilik:
        raise hata

    if not hmac.compare_digest(kayit.kod_ozeti, kod_ozeti(istek.kod.strip())):
        kayit.yanlis_deneme += 1
        if kayit.yanlis_deneme >= EN_COK_YANLIS:
            kayit.iptal = True
            db.commit()
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST,
                f"{EN_COK_YANLIS} kez yanlış girildi, kod iptal edildi. Yeni kod isteyin.",
            )
        db.commit()
        kalan = EN_COK_YANLIS - kayit.yanlis_deneme
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"Kod yanlış. {kalan} hakkınız kaldı.")

    kullanici = _kullanici_bul(db, eposta)
    if kullanici is None:
        if not ogrenci_alan_adi_mi(eposta):
            raise hata
        # Hesap ancak kod doğrulandıktan sonra açılır; rol her zaman öğrencidir.
        kullanici = Kullanici(eposta=eposta, rol=Rol.ogrenci)
        db.add(kullanici)

    kayit.kullanildi = True
    db.commit()

    response.set_cookie(
        CEREZ_ADI,
        jwt_uret(kullanici),
        max_age=int(OTURUM_SURESI.total_seconds()),
        httponly=True,
        samesite="lax",
        secure=not yapilandirma().gelistirme,
        path="/",
    )
    return {"ad_soyad": kullanici.ad_soyad, "rol": kullanici.rol.value, "profil_eksik": kullanici.profil_eksik}


@router.post("/cikis")
def cikis(response: Response, staj_oturum: str | None = Cookie(default=None),
          db: Session = Depends(db_oturumu)) -> dict:
    response.delete_cookie(CEREZ_ADI, path="/")
    # Öğrenci eksikle çıkarsa bütün eksikler tek mesajda hemen gider (güncel_ayarlar 10. bölüm).
    kullanici = _oturumdaki_kullanici(staj_oturum, db)
    if kullanici is not None and cikis_yapti(db, kullanici):
        db.commit()
        hemen_gonder()
    return {"mesaj": "Çıkış yapıldı."}


# --- Diğer uç noktaların kullandığı bağımlılıklar ----------------------------


def _oturumdaki_kullanici(staj_oturum: str | None, db: Session) -> Kullanici | None:
    if not staj_oturum:
        return None
    try:
        yuk = jwt.decode(staj_oturum, yapilandirma().jwt_gizli_anahtar, algorithms=[JWT_ALGORITMA])
    except jwt.PyJWTError:
        return None
    return db.get(Kullanici, int(yuk["sub"]))


# Son işlem zamanı en çok bu sıklıkla yazılır (her istekte yazmamak için)
SON_ISLEM_YAZMA_ARALIGI = timedelta(seconds=60)


def gecerli_kullanici(
    staj_oturum: str | None = Cookie(default=None),
    db: Session = Depends(db_oturumu),
) -> Kullanici:
    kullanici = _oturumdaki_kullanici(staj_oturum, db)
    if kullanici is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Giriş yapın.")
    # Öğrenci ekrandayken eksik mesajı gitmez; "çıktı mı" bu zamana bakılarak anlaşılır.
    simdi = saat.simdi()
    if kullanici.son_islem is None or simdi - kullanici.son_islem > SON_ISLEM_YAZMA_ARALIGI:
        kullanici.son_islem = simdi
        db.commit()
    return kullanici


def istege_bagli_kullanici(
    staj_oturum: str | None = Cookie(default=None),
    db: Session = Depends(db_oturumu),
) -> Kullanici | None:
    """Girişsiz de açılan uçlar için: oturum geçerliyse kullanıcı, değilse None."""
    try:
        return gecerli_kullanici(staj_oturum, db)
    except HTTPException:
        return None


def rol_gerekli(*roller: Rol):
    """Uç noktayı yalnızca verilen rollere açar. Rol JWT'den değil veritabanından okunur."""

    def kontrol(kullanici: Kullanici = Depends(gecerli_kullanici)) -> Kullanici:
        if kullanici.rol not in roller:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Bu sayfaya erişim yetkiniz yok.")
        return kullanici

    return kontrol
