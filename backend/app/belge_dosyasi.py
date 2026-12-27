"""Yüklenen dosyaların türünü anlamak ve saklamak (veri/ klasörü ya da Vercel Blob; app.depolama).

Tür, dosya adına ya da uzantısına göre değil, içeriğin ilk baytlarına (imzasına) bakılarak
anlaşılır. Adı .pdf olan bir program dosyası böylece reddedilir. Dosya rastgele bir adla
saklanır; öğrencinin verdiği ad yalnızca ekranda gösterilir.
"""

import hashlib
import secrets
from collections.abc import Iterator
from pathlib import Path

from app import depolama
from app.yapilandirma import yapilandirma

# (içeriğin başı, MIME türü, saklanacak uzantı)
IMZALAR = [
    (b"%PDF-", "application/pdf", ".pdf"),
    (b"\xff\xd8\xff", "image/jpeg", ".jpg"),
    (b"\x89PNG\r\n\x1a\n", "image/png", ".png"),
]

BELGE_KLASORU = "belgeler"


class DosyaHatasi(Exception):
    def __init__(self, durum_kodu: int, mesaj: str):
        self.durum_kodu = durum_kodu
        super().__init__(mesaj)


def tur_bul(icerik: bytes) -> tuple[str, str]:
    """İçeriğe bakarak (MIME türü, uzantı) döndürür; PDF, JPG ya da PNG değilse hata verir."""
    for imza, mime, uzanti in IMZALAR:
        if icerik.startswith(imza):
            return mime, uzanti
    raise DosyaHatasi(415, "Yalnızca PDF, JPG ya da PNG yükleyebilirsiniz. Dosyanın içeriği bunlardan biri değil.")


def boyutu_denetle(icerik: bytes, en_cok_mb: float) -> None:
    if not icerik:
        raise DosyaHatasi(422, "Dosya boş.")
    if len(icerik) > en_cok_mb * 1024 * 1024:
        raise DosyaHatasi(413, f"Dosya en çok {en_cok_mb:g} MB olabilir.")


def ozet(icerik: bytes) -> str:
    return hashlib.sha256(icerik).hexdigest()


def kok() -> Path:
    return Path(yapilandirma().veri_klasoru)


def _depo() -> depolama.Depo:
    """Ayardaki depo; yerel depoda kök her seferinde kok()'ten okunur (testler geçici klasör verir)."""
    d = depolama.depo()
    return depolama.YerelDepo(kok()) if isinstance(d, depolama.YerelDepo) else d


def yeni_ad(uzanti: str) -> str:
    return f"{BELGE_KLASORU}/{secrets.token_hex(16)}{uzanti}"


def kaydet(icerik: bytes, uzanti: str, mime: str | None = None) -> str:
    """Dosyayı belgeler/ altına rastgele adla yazar, adını (veri/'ye göre yolunu) döndürür."""
    ad = yeni_ad(uzanti)
    _depo().yaz(ad, icerik, mime)
    return ad


def oku(dosya_adi: str) -> bytes:
    try:
        return _depo().oku(dosya_adi)
    except depolama.DosyaYok:
        raise DosyaHatasi(404, "Belge bulunamadı.") from None


def akis(dosya_adi: str) -> Iterator[bytes]:
    try:
        return _depo().akis(dosya_adi)
    except depolama.DosyaYok:
        raise DosyaHatasi(404, "Belge bulunamadı.") from None


def ozgun_ad_temizle(ad: str | None) -> str | None:
    """Ekranda göstermek için: yol parçalarını at, uzunluğu sınırla."""
    if not ad:
        return None
    ad = ad.replace("\\", "/").rsplit("/", 1)[-1].strip()
    return ad[:200] or None
