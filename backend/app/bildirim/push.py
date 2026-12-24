"""Bu cihazda bildirim (web push, RFC 8030/8291/8292).

Tarayıcı bildirim servisine (Google, Mozilla, Apple) abone olur; abonelik (endpoint ve iki anahtar)
push_abonelikleri tablosuna yazılır. Bir mesaj gönderildiğinde kullanıcının bütün cihazlarına kısa bir
bildirim gider: yalnızca konu ve sayfa adresi; mesajın metni, belge içeriği ve kişisel bilgi gitmez.
İçerik tarayıcının anahtarıyla şifrelenir (aes128gcm), istek VAPID imzasıyla gider.

Açık olması için .env'de BILDIRIM_PUSH=webpush ve VAPID anahtarları gerekir; anahtar çifti
`python -m app.bildirim.push` ile üretilir. Testler sahte göndericiyi kullanır (BILDIRIM_PUSH=sahte).
Servis 404 ya da 410 derse abonelik silinir (tarayıcı izni kaldırmış ya da uygulama silinmiş).
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import logging
import os
import struct
import time
from dataclasses import dataclass
from urllib.parse import urlsplit

import httpx
import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.asymmetric import ec
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.modeller import Kullanici, PushAboneligi
from app.yapilandirma import Yapilandirma, yapilandirma

log = logging.getLogger("uvicorn.error")

KAPALI, WEBPUSH, SAHTE = "kapali", "webpush", "sahte"
KAYIT_BOYU = 4096
TTL_SN = 24 * 3600

# Sahte gönderici: testler bakar. (endpoint, yük)
GIDENLER: list[tuple[str, dict]] = []
# Testlerde "artık yok" (410) diyen endpoint'ler
OLU_ADRESLER: set[str] = set()


def b64_coz(metin: str) -> bytes:
    return base64.urlsafe_b64decode(metin + "=" * (-len(metin) % 4))


def b64_yaz(veri: bytes) -> str:
    return base64.urlsafe_b64encode(veri).rstrip(b"=").decode()


def _hkdf(tuz: bytes, ikm: bytes, bilgi: bytes, uzunluk: int) -> bytes:
    prk = hmac.new(tuz, ikm, hashlib.sha256).digest()
    return hmac.new(prk, bilgi + b"\x01", hashlib.sha256).digest()[:uzunluk]


def _genel_bayt(anahtar: ec.EllipticCurvePublicKey) -> bytes:
    return anahtar.public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)


def sifrele(yuk: bytes, p256dh: str, auth: str, *, tuz: bytes | None = None,
            gecici: ec.EllipticCurvePrivateKey | None = None) -> bytes:
    """RFC 8291 (aes128gcm): tek kayıtlık şifreli gövde. tuz ve gecici anahtar testler içindir."""
    ua_genel = b64_coz(p256dh)
    auth_sirri = b64_coz(auth)
    gecici = gecici or ec.generate_private_key(ec.SECP256R1())
    as_genel = _genel_bayt(gecici.public_key())
    tarayici = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), ua_genel)
    ortak = gecici.exchange(ec.ECDH(), tarayici)
    ikm = _hkdf(auth_sirri, ortak, b"WebPush: info\x00" + ua_genel + as_genel, 32)
    tuz = tuz or os.urandom(16)
    cek = _hkdf(tuz, ikm, b"Content-Encoding: aes128gcm\x00", 16)
    nonce = _hkdf(tuz, ikm, b"Content-Encoding: nonce\x00", 12)
    sifreli = AESGCM(cek).encrypt(nonce, yuk + b"\x02", None)
    return tuz + struct.pack("!L", KAYIT_BOYU) + bytes([len(as_genel)]) + as_genel + sifreli


def _ozel_anahtar(gizli: str) -> ec.EllipticCurvePrivateKey:
    return ec.derive_private_key(int.from_bytes(b64_coz(gizli), "big"), ec.SECP256R1())


def vapid_basligi(endpoint: str, gizli: str, genel: str, iletisim: str, simdi: float | None = None) -> str:
    """RFC 8292: endpoint'in kökü için 12 saat geçerli ES256 imzalı jeton."""
    parca = urlsplit(endpoint)
    talepler = {"aud": f"{parca.scheme}://{parca.netloc}", "exp": int((simdi or time.time()) + 12 * 3600),
                "sub": iletisim}
    jeton = jwt.encode(talepler, _ozel_anahtar(gizli), algorithm="ES256")
    return f"vapid t={jeton}, k={genel}"


def anahtar_cifti_uret() -> tuple[str, str]:
    """(genel, gizli) base64url. Genel anahtar tarayıcıya gider; gizli anahtar .env'de kalır."""
    ozel = ec.generate_private_key(ec.SECP256R1())
    gizli = ozel.private_numbers().private_value.to_bytes(32, "big")
    return b64_yaz(_genel_bayt(ozel.public_key())), b64_yaz(gizli)


def kip(ayar: Yapilandirma | None = None) -> str:
    """Kullanılan kip: kapali, webpush ya da sahte. Anahtar yoksa webpush kapalı sayılır."""
    ayar = ayar or yapilandirma()
    secim = ayar.bildirim_push.strip().lower()
    if secim not in (KAPALI, WEBPUSH, SAHTE):
        raise ValueError(f"Bilinmeyen BILDIRIM_PUSH: {secim} (kapali, webpush ya da sahte olmalı)")
    if secim == WEBPUSH and not (ayar.vapid_genel_anahtar.strip() and ayar.vapid_gizli_anahtar.get_secret_value().strip()):
        return KAPALI
    return secim


def genel_anahtar(ayar: Yapilandirma | None = None) -> str | None:
    ayar = ayar or yapilandirma()
    k = kip(ayar)
    if k == KAPALI:
        return None
    return ayar.vapid_genel_anahtar.strip() if k == WEBPUSH else b64_yaz(b"\x04" + b"\x00" * 64)


@dataclass(frozen=True)
class PushMesaji:
    baslik: str
    adres: str = "/"
    metin: str = "Ayrıntılar için sisteme giriş yapın."
    etiket: str | None = None

    def yuk(self) -> dict:
        return {"baslik": self.baslik[:120], "metin": self.metin[:200], "adres": self.adres, "etiket": self.etiket}


class AdresYok(Exception):
    """Abonelik artık geçersiz (404/410)."""


def _gonder_bir(abone: PushAboneligi, bildirim: PushMesaji, ayar: Yapilandirma, istemci: httpx.Client | None) -> None:
    yuk = bildirim.yuk()
    if kip(ayar) == SAHTE:
        if abone.endpoint in OLU_ADRESLER:
            raise AdresYok()
        GIDENLER.append((abone.endpoint, yuk))
        return
    govde = sifrele(json.dumps(yuk, ensure_ascii=False).encode(), abone.p256dh, abone.auth)
    basliklar = {
        "Content-Encoding": "aes128gcm", "Content-Type": "application/octet-stream", "TTL": str(TTL_SN),
        "Urgency": "normal",
        "Authorization": vapid_basligi(abone.endpoint, ayar.vapid_gizli_anahtar.get_secret_value().strip(),
                                       ayar.vapid_genel_anahtar.strip(), ayar.vapid_iletisim_adresi),
    }
    kendi = istemci is None
    istemci = istemci or httpx.Client(timeout=10)
    try:
        cevap = istemci.post(abone.endpoint, content=govde, headers=basliklar)
    finally:
        if kendi:
            istemci.close()
    if cevap.status_code in (404, 410):
        raise AdresYok()
    if cevap.status_code >= 400:
        raise httpx.HTTPStatusError(f"Push servisi {cevap.status_code} döndü", request=cevap.request, response=cevap)


def gonder(db: Session, kullanici: Kullanici, bildirim: PushMesaji, ayar: Yapilandirma | None = None,
           istemci: httpx.Client | None = None) -> int:
    """Kullanıcının bütün cihazlarına gönderir; ulaşılan cihaz sayısını döndürür. Hata mesajı durdurmaz."""
    ayar = ayar or yapilandirma()
    if kip(ayar) == KAPALI:
        return 0
    sayi = 0
    for abone in db.scalars(select(PushAboneligi).where(PushAboneligi.kullanici_id == kullanici.id)).all():
        try:
            _gonder_bir(abone, bildirim, ayar, istemci)
            sayi += 1
        except AdresYok:
            db.delete(abone)
        except (httpx.HTTPError, ValueError) as e:
            log.warning("Push gönderilemedi (abonelik %s): %s", abone.id, type(e).__name__)
    db.flush()
    return sayi


def abone_ol(db: Session, kullanici: Kullanici, endpoint: str, p256dh: str, auth: str) -> PushAboneligi:
    """Aynı endpoint başka hesaba bağlıysa (aynı cihazda başka kullanıcı) bu hesaba taşınır."""
    if not endpoint.startswith("https://"):
        raise ValueError("Geçersiz abonelik adresi.")
    try:
        if len(b64_coz(p256dh)) != 65 or len(b64_coz(auth)) != 16:
            raise ValueError
    except (ValueError, TypeError):
        raise ValueError("Geçersiz abonelik anahtarı.") from None
    abone = db.scalar(select(PushAboneligi).where(PushAboneligi.endpoint == endpoint))
    if abone is None:
        abone = PushAboneligi(endpoint=endpoint)
        db.add(abone)
    abone.kullanici_id, abone.p256dh, abone.auth = kullanici.id, p256dh, auth
    db.flush()
    return abone


def abonelik_kaldir(db: Session, kullanici: Kullanici, endpoint: str) -> None:
    db.execute(delete(PushAboneligi).where(PushAboneligi.kullanici_id == kullanici.id,
                                           PushAboneligi.endpoint == endpoint))


def abonelik_sayisi(db: Session, kullanici: Kullanici) -> int:
    return len(db.scalars(select(PushAboneligi.id).where(PushAboneligi.kullanici_id == kullanici.id)).all())


def sifirla() -> None:
    GIDENLER.clear()
    OLU_ADRESLER.clear()


if __name__ == "__main__":
    genel, gizli = anahtar_cifti_uret()
    print("Aşağıdaki iki satırı .env dosyasına ekleyin; gizli anahtarı kimseyle paylaşmayın.")
    print(f"VAPID_GENEL_ANAHTAR={genel}")
    print(f"VAPID_GIZLI_ANAHTAR={gizli}")
