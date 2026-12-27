"""Kodla giriş (güncel_ayarlar 4. bölüm, Giriş ayarları ve Hesap açma).

Öğrenci öğrenci numarasıyla (12 hane) hesap açar ve girer. Kodun nereye gideceğini seçer:
- Okul e-postası (varsayılan): {numara}@ogr.balikesir.edu.tr (numarası kayıtlıysa kayıtlı e-postası). Her zaman
  kabul edilir; giriş yapınca hesap "okul e-postası doğrulandı" diye işaretlenir.
- Kişisel e-posta (okulun e-posta filtresi kodu tutabiliyor): her alan adından olabilir. Numaraya ilk kez kişisel
  e-postayla girilince o adres numaraya bağlanır; sonra yalnızca o adres kabul edilir. Başkan panelden sıfırlar.
  Öğrenci önce yalnız kişisel e-postasını yazar: adres bir numaraya bağlıysa kod o hesaba gider; bağlı değilse
  cevapta "numara_gerekli" döner, öğrenci numarasını da yazıp yeniden ister (bağlama kuralları aynı).
  .env'de (KISISEL_EPOSTA_GIRISI) ya da panelde kapatılabilir; kapalıyken yalnızca okul e-postası.
Komisyon, danışman ve büro e-postayla girer: alan adı IZINLI_ALAN_ADLARI'nda olmalı ya da hesap sunucuda komutla
(app.hesap_ekle) o adresle açılmış olmalı. Personel hesabına kişisel e-posta da eklenebilir (app.personel_eposta);
kurum ya da kişisel adres yazılınca hesap bulunur ve kod yazılan adrese gider.

Akış:
1. Kullanıcı numarasını ya da e-postasını yazar. Kod şu durumlarda üretilir:
   - numarayla (okul ya da kişisel e-posta seçilerek),
   - e-postayla: kullanıcı kayıtlıysa ya da kayıtlı değil ama öğrenci alan adından geliyorsa (hesabı 2. adımda
     açılacak).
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
import math
import re
import secrets
from dataclasses import dataclass
from datetime import timedelta

import jwt
from fastapi import APIRouter, Cookie, Depends, HTTPException, Response, status
from pydantic import BaseModel
from sqlalchemy import func, or_, select, update
from sqlalchemy.orm import Session

from app import demo, saat
from app.bildirim.gonderim import giris_kodu_gonder
from app.bildirim.kurallar import cikis_yapti
from app.bildirim.zamanlayici import hemen_gonder
from app.modeller import GirisKodu, Kullanici, Rol, SistemAyari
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
OGRENCI_NO_DUZENI = re.compile(r"\d{12}")
EPOSTA_DUZENI = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")

# Kodun gideceği yer (öğrenci numarasıyla girişte)
OKUL, KISISEL = "okul", "kisisel"
KISISEL_AYAR = "kisisel_eposta_girisi"
BASKA_ADRES = "Bu numara başka bir e-postayla kayıtlı; okul e-postanızı kullanın ya da komisyona yazın."
ADRES_BASKA_HESAPTA = "Bu e-posta adresi başka bir hesapta kayıtlı; okul e-postanızı kullanın ya da komisyona yazın."
KISISEL_KAPALI = "Kişisel e-postayla giriş şu anda kapalı; okul e-postanızı kullanın."
NUMARA_GEREKLI = "Bu e-posta henüz bir numaraya bağlı değil. Öğrenci numaranızı yazın."
DEMO_OKUL = "Deneme hesabında kişisel e-posta kullanılmaz; \"Okul e-postam\" seçeneğiyle girin."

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
    """E-postayla girişte hesap: hesap e-postası bu olan ya da kişisel e-postası bu olan personel (büyük/küçük harf
    duyarsız). Öğrencinin bağlı kişisel e-postası burada bulunmaz (öğrenci sekmesinden girer)."""
    adres = eposta.lower()
    return db.scalar(select(Kullanici).where(or_(
        func.lower(Kullanici.eposta) == adres,
        (func.lower(Kullanici.kisisel_eposta) == adres) & (Kullanici.rol != Rol.ogrenci),
    )).order_by(Kullanici.id).limit(1))


def _rastgele_kod() -> str:
    """Rastgele 6 haneli kod. Deneme modundaki sabit kod rastgele de üretilmez: başka hesapta hiç geçmez."""
    while True:
        kod = f"{secrets.randbelow(10**KOD_HANE):0{KOD_HANE}d}"
        if kod != demo.giris_kodu():
            return kod


def numara_adresi(numara: str) -> str:
    return f"{numara}@{yapilandirma().ogrenci_numara_alan_adi}"


def numara_hesabi(db: Session, numara: str) -> Kullanici | None:
    """Numaranın öğrenci hesabı: numarası yazılı ya da hesap e-postası numaranın okul adresi olan."""
    return db.scalar(select(Kullanici).where(
        Kullanici.rol == Rol.ogrenci,
        or_(Kullanici.ogrenci_no == numara, Kullanici.eposta == numara_adresi(numara)),
    ).order_by(Kullanici.id).limit(1))


def kisisel_giris_durumu(db: Session) -> dict:
    """Kişisel e-postayla öğrenci girişi: .env (sunucu) ve panel ikisi de açıksa açıktır. Panelde kayıt yoksa açık."""
    sunucuda = yapilandirma().kisisel_eposta_girisi
    kayit = db.get(SistemAyari, KISISEL_AYAR)
    panelde = True if kayit is None else kayit.acik
    return {"sunucuda_acik": sunucuda, "panelde_acik": panelde, "acik": sunucuda and panelde}


def kisisel_giris_acik(db: Session) -> bool:
    return kisisel_giris_durumu(db)["acik"]


def _numara(metin: str | None) -> str | None:
    """Öğrenci numarası verildiyse 12 hane olmalı; değilse 400."""
    numara = (metin or "").strip().replace(" ", "")
    if not numara:
        return None
    if not OGRENCI_NO_DUZENI.fullmatch(numara):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Öğrenci numarası 12 haneli olmalı.")
    return numara


@dataclass
class Hedef:
    """Kodun gideceği adres; numarayla girişte numara ve kişisel e-posta mı seçildiği.
    numara_gerekli: yalnız kişisel e-posta yazıldı ve adres hiçbir numaraya bağlı değil (kod üretilmez)."""
    eposta: str
    numara: str | None = None
    kisisel: bool = False
    numara_gerekli: bool = False


def _eposta_sahibi(db: Session, adres: str) -> Kullanici | None:
    """Adresi hesap e-postası ya da bağlı kişisel e-postası olan hesap (büyük/küçük harf duyarsız)."""
    return db.scalar(select(Kullanici).where(
        or_(func.lower(Kullanici.eposta) == adres, func.lower(Kullanici.kisisel_eposta) == adres),
    ).order_by(Kullanici.id).limit(1))


def _hesabin_numarasi(kullanici: Kullanici) -> str | None:
    """Öğrenci hesabının numarası: yazılıysa o, değilse okul adresinden ({numara}@...)."""
    if kullanici.ogrenci_no:
        return kullanici.ogrenci_no
    ad, _, alan = kullanici.eposta.partition("@")
    if alan == yapilandirma().ogrenci_numara_alan_adi and OGRENCI_NO_DUZENI.fullmatch(ad):
        return ad
    return None


def _kisisel_adres(db: Session, metin: str, numara: str | None) -> str:
    """Kişisel e-posta seçilince ortak denetimler: ayar açık, adres geçerli ve okul adresi değil."""
    if not kisisel_giris_acik(db):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, KISISEL_KAPALI)
    adres = metin.strip().lower()
    if not EPOSTA_DUZENI.fullmatch(adres):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Geçerli bir kişisel e-posta adresi yazın.")
    if (numara is not None and adres == numara_adresi(numara)) or ogrenci_alan_adi_mi(adres):
        raise HTTPException(status.HTTP_400_BAD_REQUEST,
                            "Bu bir okul adresi; kişisel e-posta yerine \"Okul e-postam\" seçeneğini kullanın.")
    return adres


def _yalniz_kisisel(db: Session, istek: "KodIstegi") -> Hedef:
    """Numarasız kişisel e-posta: adres bir öğrenci numarasına bağlıysa o hesabın girişi, değilse numara istenir.
    Adres bir hocanın ya da başka bir hesabın e-postasıysa numarayla girişteki gibi 409."""
    adres = _kisisel_adres(db, istek.kisisel_eposta, None)
    sahibi = _eposta_sahibi(db, adres)
    if sahibi is None:
        return Hedef(adres, kisisel=True, numara_gerekli=True)
    numara = _hesabin_numarasi(sahibi) if sahibi.rol == Rol.ogrenci else None
    if numara is None or (sahibi.kisisel_eposta or "").lower() != adres:
        raise HTTPException(status.HTTP_409_CONFLICT, ADRES_BASKA_HESAPTA)
    return Hedef(adres, numara, kisisel=True)


def _hedef(db: Session, istek: "KodIstegi") -> Hedef:
    """Numarayla okul e-postası seçilince kod kayıtlı e-postaya (kayıtlı değilse {numara}@ogr.balikesir.edu.tr
    adresine; hesap kod doğrulanınca açılır) gider. Kişisel e-posta seçilince yazılan adrese; o numaraya başka bir
    kişisel adres bağlıysa ya da adres başka bir hesapta kayıtlıysa kod gönderilmez."""
    numara = _numara(istek.ogrenci_no)
    if numara is not None and istek.kanal == KISISEL and demo.demo_mu(numara_hesabi(db, numara)):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, DEMO_OKUL)
    if numara is None and istek.kanal == KISISEL:
        return _yalniz_kisisel(db, istek)
    if numara is None:
        return Hedef(istek.eposta.strip().lower())
    kayitli = numara_hesabi(db, numara)
    if istek.kanal != KISISEL:
        return Hedef(kayitli.eposta if kayitli else numara_adresi(numara), numara)

    adres = _kisisel_adres(db, istek.kisisel_eposta, numara)
    if kayitli is not None and kayitli.kisisel_eposta and kayitli.kisisel_eposta.lower() != adres:
        raise HTTPException(status.HTTP_409_CONFLICT, BASKA_ADRES)
    sahibi = _eposta_sahibi(db, adres)
    if sahibi is not None and sahibi is not kayitli:
        raise HTTPException(status.HTTP_409_CONFLICT, ADRES_BASKA_HESAPTA)
    return Hedef(adres, numara, kisisel=True)


def _gosterilen_adres(hedef: Hedef) -> str:
    """Ekranda gösterilen adres. Numarayla girişte kayıtlı adres numaradan türemiyorsa kısmen gizlenir;
    kişisel e-posta, kullanıcının kendi yazdığı adres olduğu için tam gösterilir."""
    if hedef.numara is None or hedef.kisisel or hedef.eposta == numara_adresi(hedef.numara):
        return hedef.eposta
    ad, alan = hedef.eposta.split("@", 1)
    return f"{ad[:2]}•••@{alan}"


def _kod_kosulu(hedef: Hedef):
    """Bu girişte kullanılabilecek kodlar: kişisel e-postayla istenen kod yalnızca o numaraya giriş açar."""
    if hedef.kisisel:
        return (GirisKodu.eposta == hedef.eposta, GirisKodu.ogrenci_no == hedef.numara)
    return (GirisKodu.eposta == hedef.eposta, GirisKodu.ogrenci_no.is_(None))


def oturum_ac(response: Response, kullanici: Kullanici) -> None:
    response.set_cookie(
        CEREZ_ADI,
        jwt_uret(kullanici),
        max_age=int(OTURUM_SURESI.total_seconds()),
        httponly=True,
        samesite="lax",
        secure=not yapilandirma().gelistirme,
        path="/",
    )


# --- Uç noktalar -------------------------------------------------------------


class KodIstegi(BaseModel):
    # Öğrenci ogrenci_no ile, diğerleri eposta ile ister. Öğrenci kodun nereye gideceğini seçer:
    # kanal "okul" (varsayılan) ya da "kisisel" (kisisel_eposta adresine).
    eposta: str = ""
    ogrenci_no: str = ""
    kanal: str = OKUL
    kisisel_eposta: str = ""


class KodGirisi(KodIstegi):
    # Yalnızca bu alanlar okunur; istekte "rol" gönderilse de dikkate alınmaz.
    kod: str


def _kod_cevabi(hedef: Hedef, tekrar_sn: int) -> dict:
    """Kod bekleme ekranının bilgileri: adres, kodun kaç dakika geçerli olduğu, tekrar gönderme süresi."""
    return {
        "mesaj": GENEL_MESAJ, "adres": _gosterilen_adres(hedef),
        "gecerlilik_dk": int(KOD_GECERLILIK.total_seconds() // 60), "tekrar_sn": tekrar_sn,
        "numara_gerekli": False,
    }


def _numara_gerekli_cevabi(hedef: Hedef) -> dict:
    """Yalnız kişisel e-posta yazıldı ve adres bağlı değil: aynı alanlar, kod üretilmedi, numara isteniyor."""
    return {**_kod_cevabi(hedef, 0), "mesaj": NUMARA_GEREKLI, "numara_gerekli": True}


def personel_mi(kullanici: Kullanici | None) -> bool:
    return kullanici is not None and kullanici.rol != Rol.ogrenci


@router.get("/secenekler")
def secenekler(db: Session = Depends(db_oturumu)) -> dict:
    """Giriş ekranının bilgileri: kişisel e-postayla öğrenci girişi açık mı, okul adresinin alan adı."""
    cevap = {"kisisel_eposta": kisisel_giris_acik(db), "okul_alan_adi": yapilandirma().ogrenci_numara_alan_adi}
    kod = demo.giris_kodu()
    if kod:                 # yalnız deneme modunda: giriş ekranındaki bilgi kutusu
        cevap["demo_kodu"] = kod
    return cevap


@router.post("/kod-iste")
def kod_iste(istek: KodIstegi, db: Session = Depends(db_oturumu)) -> dict:
    hedef = _hedef(db, istek)
    if hedef.numara_gerekli:
        return _numara_gerekli_cevabi(hedef)
    eposta, numara = hedef.eposta, hedef.numara
    # Deneme hesabı: kod sabittir, e-posta gitmez (yalnızca demo modu açıkken ve yalnızca bu beş adreste)
    deneme = not hedef.kisisel and demo.giris_hesabi_mi(eposta) and _kullanici_bul(db, eposta) is not None
    # E-postayla giriş (hocalar): alan adı izinli olmalı ya da hesap sunucuda o adresle açılmış olmalı.
    if (numara is None and not deneme and not alan_adi_izinli(eposta)
            and not personel_mi(_kullanici_bul(db, eposta))):
        raise HTTPException(status.HTTP_400_BAD_REQUEST,
                            "Okul e-posta adresinizle giriş yapın. Öğrenciyseniz öğrenci numaranızla girin.")

    bekleme = int(YENI_KOD_BEKLEME.total_seconds())
    if numara is None and _kullanici_bul(db, eposta) is None and not ogrenci_alan_adi_mi(eposta):
        # Kimin kayıtlı olduğu dışarıdan anlaşılmasın diye aynı mesaj döner.
        if yapilandirma().gelistirme:
            log.info("[GELİŞTİRME] %s kayıtlı değil, kod üretilmedi.", eposta)
        return _kod_cevabi(hedef, bekleme)

    simdi = saat.simdi()
    son_kod = db.scalar(
        select(GirisKodu)
        .where(*_kod_kosulu(hedef))
        .order_by(GirisKodu.olusturma.desc())
        .limit(1)
    )
    # Sunucuda üretilmiş (kod-uret), süresi dolmamış acil durum kodu varsa yenisi üretilmez ve e-posta gitmez:
    # kişi ekrandaki kutuya o kodu yazar.
    if (son_kod is not None and son_kod.kaynak == "komut" and not son_kod.kullanildi and not son_kod.iptal
            and simdi <= son_kod.son_gecerlilik):
        return _kod_cevabi(hedef, bekleme)
    # Kullanılmış koddan sonra beklenmez: kodu kullanan zaten giriş yapmıştır, posta yağdıramaz.
    if (not deneme and son_kod is not None and not son_kod.kullanildi
            and simdi - son_kod.olusturma < YENI_KOD_BEKLEME):
        kalan = max(1, math.ceil((YENI_KOD_BEKLEME - (simdi - son_kod.olusturma)).total_seconds()))
        # Ekran bunu kırmızı hata olarak değil, "Tekrar gönder (0:45)" geri sayımı olarak gösterir
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            {**_kod_cevabi(hedef, kalan), "mesaj": f"Yeni kod için {kalan} saniye bekleyin."},
        )

    # Yeni kod gelince eskiler geçersiz olur.
    db.execute(
        update(GirisKodu)
        .where(GirisKodu.eposta == eposta, GirisKodu.kullanildi.is_(False))
        .values(iptal=True)
    )
    kod = _rastgele_kod()
    if yapilandirma().gelistirme and yapilandirma().e2e_giris_kodu:
        kod = yapilandirma().e2e_giris_kodu   # yalnızca uçtan uca testlerde (e2e/)
    if deneme:
        kod = demo.giris_kodu()
    kayit = GirisKodu(
        eposta=eposta,
        ogrenci_no=numara if hedef.kisisel else None,
        kod_ozeti=kod_ozeti(kod),
        olusturma=simdi,
        son_gecerlilik=simdi + KOD_GECERLILIK,
    )
    db.add(kayit)
    db.commit()
    if deneme:
        return {**_kod_cevabi(hedef, bekleme), "demo_kodu": kod}   # ekran "e-posta gönderilmez" der

    if yapilandirma().gelistirme:
        log.warning("[GELİŞTİRME] %s için giriş kodu: %s", eposta, kod)
    # Kod e-postayla gider (geliştirmede Mailpit'e). Gönderilemezse de aynı mesaj döner.
    alici = numara_hesabi(db, numara) if hedef.kisisel else _kullanici_bul(db, eposta)
    giris_kodu_gonder(db, eposta, kod, kayit.id, alici, KOD_GECERLILIK)
    return _kod_cevabi(hedef, bekleme)


@router.post("/kod-gir")
def kod_gir(istek: KodGirisi, response: Response, db: Session = Depends(db_oturumu)) -> dict:
    hedef = _hedef(db, istek)
    eposta, numara = hedef.eposta, hedef.numara
    hata = HTTPException(status.HTTP_400_BAD_REQUEST, "Kod yanlış ya da süresi dolmuş. Yeni kod isteyin.")
    if hedef.numara_gerekli:
        raise hata

    kayit = db.scalar(
        select(GirisKodu)
        .where(
            *_kod_kosulu(hedef),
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

    kullanici = numara_hesabi(db, numara) if hedef.kisisel else _kullanici_bul(db, eposta)
    if kullanici is None:
        if numara is None and not ogrenci_alan_adi_mi(eposta):
            raise hata
        # Hesap ancak kod doğrulandıktan sonra açılır; rol her zaman öğrencidir. Numarayla açılan
        # hesabın numarası baştan yazılır (ilk girişte değiştirilemez). Kişisel e-postayla açılan hesabın
        # e-postası yine okul adresidir; kişisel adres ayrıca bağlanır.
        kullanici = Kullanici(eposta=numara_adresi(numara) if hedef.kisisel else eposta, rol=Rol.ogrenci,
                              ogrenci_no=numara, okul_dogrulandi=False)
        db.add(kullanici)
    if hedef.kisisel:
        kullanici.kisisel_eposta = eposta       # ilk kişisel girişte bağlanır (sonra hep aynı adres)
    elif kullanici.rol == Rol.ogrenci:
        kullanici.okul_dogrulandi = True

    kayit.kullanildi = True
    db.commit()

    oturum_ac(response, kullanici)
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
