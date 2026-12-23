"""Microsoft (Entra ID, okul hesabı) ile giriş: OpenID Connect, yetkilendirme kodu akışı.

.env'de MS_GIRIS_KIRACI, MS_GIRIS_ISTEMCI_ID ve MS_GIRIS_ISTEMCI_SIRRI doluysa açılır; boşsa
/api/giris/secenekler "microsoft": false döner ve giriş ekranında düğme görünmez.

Akış:
1. /api/giris/microsoft: rastgele state ve nonce üretilir, kısa ömürlü httpOnly çereze yazılır,
   kullanıcı Microsoft'un giriş sayfasına yönlendirilir.
2. Microsoft /api/giris/microsoft/donus adresine kodla döner. State çerezle karşılaştırılır, kod
   token ucunda id_token'a çevrilir. id_token'ın imzası kiracının JWKS anahtarlarıyla, alıcısı
   (aud), yayıncısı (iss), süresi ve nonce'u doğrulanır.
3. Token'daki e-posta (email ya da preferred_username) e-postalı girişteki kurallarla eşleşir:
   kayıtlı kullanıcı girer; kayıtsız ama öğrenci alan adındaysa öğrenci hesabı açılır. Adres
   {numara}@ogr... biçimindeyse numara hesaba yazılır. Oturum çerezi kodlu girişle aynıdır.
"""

import logging
import secrets
from urllib.parse import urlencode

import httpx
import jwt
from fastapi import APIRouter, Cookie, Depends, HTTPException
from fastapi.responses import RedirectResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.giris import OGRENCI_NO_DUZENI, alan_adi_izinli, ogrenci_alan_adi_mi, oturum_ac
from app.modeller import Kullanici, Rol
from app.veritabani import db_oturumu
from app.yapilandirma import yapilandirma

log = logging.getLogger("uvicorn.error")

router = APIRouter(prefix="/api/giris", tags=["giriş"])

DURUM_CEREZI = "staj_ms_durum"
DURUM_SURESI_SN = 600
ZAMAN_ASIMI_SN = 15


def acik_mi() -> bool:
    y = yapilandirma()
    return bool(y.ms_giris_kiraci and y.ms_giris_istemci_id and y.ms_giris_istemci_sirri.get_secret_value())


def _taban() -> str:
    return f"https://login.microsoftonline.com/{yapilandirma().ms_giris_kiraci}"


def donus_adresi() -> str:
    y = yapilandirma()
    return y.ms_giris_donus_adresi or f"{y.site_adresi.rstrip('/')}/api/giris/microsoft/donus"


def yetki_adresi(durum: str, nonce: str) -> str:
    sorgu = {
        "client_id": yapilandirma().ms_giris_istemci_id,
        "response_type": "code",
        "redirect_uri": donus_adresi(),
        "response_mode": "query",
        "scope": "openid email profile",
        "state": durum,
        "nonce": nonce,
    }
    return f"{_taban()}/oauth2/v2.0/authorize?{urlencode(sorgu)}"


def kodu_token_yap(kod: str) -> str:
    """Yetkilendirme kodunu id_token'a çevirir (Microsoft'un token ucu)."""
    y = yapilandirma()
    cevap = httpx.post(f"{_taban()}/oauth2/v2.0/token", timeout=ZAMAN_ASIMI_SN, data={
        "client_id": y.ms_giris_istemci_id,
        "client_secret": y.ms_giris_istemci_sirri.get_secret_value(),
        "grant_type": "authorization_code",
        "code": kod,
        "redirect_uri": donus_adresi(),
        "scope": "openid email profile",
    })
    cevap.raise_for_status()
    return cevap.json()["id_token"]


def id_token_dogrula(id_token: str, nonce: str) -> dict:
    """İmza (kiracının JWKS anahtarları), alıcı, süre ve nonce doğrulanır; içerik döner."""
    y = yapilandirma()
    anahtar = jwt.PyJWKClient(f"{_taban()}/discovery/v2.0/keys").get_signing_key_from_jwt(id_token)
    icerik = jwt.decode(id_token, anahtar.key, algorithms=["RS256"], audience=y.ms_giris_istemci_id)
    # Yayıncı kiracıya ait olmalı (çok kiracılı "common" değil)
    if not str(icerik.get("iss", "")).startswith("https://login.microsoftonline.com/"):
        raise jwt.InvalidIssuerError("Yayıncı Microsoft değil.")
    if icerik.get("nonce") != nonce:
        raise jwt.InvalidTokenError("nonce uyuşmuyor.")
    return icerik


def _hata_adresi(kod: str) -> RedirectResponse:
    yanit = RedirectResponse(f"/giris?hata={kod}", status_code=303)
    yanit.delete_cookie(DURUM_CEREZI, path="/api/giris")
    return yanit


@router.get("/secenekler")
def secenekler() -> dict:
    return {"microsoft": acik_mi()}


@router.get("/microsoft")
def microsoft_baslat() -> RedirectResponse:
    if not acik_mi():
        raise HTTPException(404, "Microsoft ile giriş açık değil.")
    durum, nonce = secrets.token_urlsafe(24), secrets.token_urlsafe(24)
    yanit = RedirectResponse(yetki_adresi(durum, nonce), status_code=303)
    yanit.set_cookie(DURUM_CEREZI, f"{durum}.{nonce}", max_age=DURUM_SURESI_SN, httponly=True, samesite="lax",
                     secure=not yapilandirma().gelistirme, path="/api/giris")
    return yanit


@router.get("/microsoft/donus")
def microsoft_donus(code: str = "", state: str = "", error: str = "",
                    staj_ms_durum: str | None = Cookie(default=None),
                    db: Session = Depends(db_oturumu)) -> RedirectResponse:
    if not acik_mi():
        raise HTTPException(404, "Microsoft ile giriş açık değil.")
    if error or not code:
        return _hata_adresi("microsoft_iptal")
    durum, _, nonce = (staj_ms_durum or "").partition(".")
    if not durum or not secrets.compare_digest(durum, state):
        return _hata_adresi("microsoft_durum")
    try:
        icerik = id_token_dogrula(kodu_token_yap(code), nonce)
    except (httpx.HTTPError, jwt.PyJWTError, KeyError, ValueError) as e:
        log.warning("Microsoft girişi doğrulanamadı: %s", type(e).__name__)
        return _hata_adresi("microsoft_dogrulama")

    eposta = str(icerik.get("email") or icerik.get("preferred_username") or "").strip().lower()
    if not alan_adi_izinli(eposta):
        return _hata_adresi("microsoft_alan_adi")
    kullanici = db.scalar(select(Kullanici).where(Kullanici.eposta == eposta))
    if kullanici is None:
        if not ogrenci_alan_adi_mi(eposta):
            return _hata_adresi("microsoft_kayitsiz")
        ad = eposta.split("@", 1)[0]
        kullanici = Kullanici(eposta=eposta, rol=Rol.ogrenci,
                              ogrenci_no=ad if OGRENCI_NO_DUZENI.fullmatch(ad) else None)
        db.add(kullanici)
    db.commit()
    hedef = "/basvurum" if kullanici.rol == Rol.ogrenci else "/hoca/basvurular"
    yanit = RedirectResponse(hedef, status_code=303)
    yanit.delete_cookie(DURUM_CEREZI, path="/api/giris")
    oturum_ac(yanit, kullanici)
    return yanit
