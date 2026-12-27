"""Yüklenen belgelerin saklandığı yer. DEPOLAMA ortam değişkeniyle seçilir:

- yerel (varsayılan, Docker): VERI_KLASORU altındaki dosyalar.
- blob (Vercel): Vercel Blob'un ÖZEL deposu. Deponun adresi tek başına erişim vermez; dosya yalnızca arka uç
  üzerinden, yetkisi denetlenen kullanıcıya akıtılır. Kimlik bilgisi Vercel'de depo projeye bağlanınca
  kendiliğinden gelir (OIDC + BLOB_STORE_ID), dışarıda BLOB_READ_WRITE_TOKEN okunur.

Dosyalar her iki yerde de aynı adla (ör. "belgeler/3fa1….pdf") anılır; veritabanındaki dosya_adi değişmez.
"""

from __future__ import annotations

from collections.abc import Iterator
from datetime import datetime
from pathlib import Path
from typing import Protocol

from app.yapilandirma import yapilandirma

PARCA = 256 * 1024


class DosyaYok(Exception):
    """İstenen ad depoda yok (ya da depo kökünün dışını gösteriyor)."""


class Depo(Protocol):
    def yaz(self, ad: str, icerik: bytes, mime: str | None = None) -> None: ...
    def oku(self, ad: str) -> bytes: ...
    def akis(self, ad: str) -> Iterator[bytes]: ...
    def sil(self, ad: str) -> None: ...


def _ad_denetle(ad: str) -> str:
    """Göreli ve kökün içinde kalan bir ad olmalı (../ ya da / ile başlayan ad reddedilir)."""
    parcalar = ad.replace("\\", "/").split("/")
    if not ad or ad.startswith("/") or any(p in ("", ".", "..") for p in parcalar):
        raise DosyaYok(ad)
    return "/".join(parcalar)


class YerelDepo:
    def __init__(self, kok: str | Path):
        self.kok = Path(kok)

    def yol(self, ad: str) -> Path:
        yol = (self.kok / _ad_denetle(ad)).resolve()
        if self.kok.resolve() not in yol.parents:
            raise DosyaYok(ad)
        return yol

    def yaz(self, ad: str, icerik: bytes, mime: str | None = None) -> None:
        yol = self.yol(ad)
        yol.parent.mkdir(parents=True, exist_ok=True)
        yol.write_bytes(icerik)

    def oku(self, ad: str) -> bytes:
        try:
            return self.yol(ad).read_bytes()
        except FileNotFoundError:
            raise DosyaYok(ad) from None

    def akis(self, ad: str) -> Iterator[bytes]:
        yol = self.yol(ad)
        if not yol.is_file():
            raise DosyaYok(ad)

        def parcalar() -> Iterator[bytes]:
            with yol.open("rb") as f:
                while parca := f.read(PARCA):
                    yield parca

        return parcalar()

    def sil(self, ad: str) -> None:
        self.yol(ad).unlink(missing_ok=True)


class BlobDepo:
    """Vercel Blob (özel depo). istemci: vercel.blob.sync modülü; testlerde taklidi verilir."""

    ERISIM = "private"

    def __init__(self, istemci=None):
        if istemci is None:
            from vercel.blob import sync as istemci  # yalnızca DEPOLAMA=blob iken gerekir
        self.b = istemci

    def _yok_mu(self, hata: Exception) -> bool:
        return type(hata).__name__ in ("BlobNotFoundError",)

    def yaz(self, ad: str, icerik: bytes, mime: str | None = None) -> None:
        self.b.put_blob(_ad_denetle(ad), icerik, access=self.ERISIM, content_type=mime,
                        add_random_suffix=False, allow_overwrite=True)

    def oku(self, ad: str) -> bytes:
        try:
            return self.b.get_blob(_ad_denetle(ad), access=self.ERISIM).body
        except Exception as e:
            if self._yok_mu(e):
                raise DosyaYok(ad) from None
            raise

    def akis(self, ad: str) -> Iterator[bytes]:
        """Cevap gövdesi 4,5 MB sınırına takılmasın diye dosya parça parça akıtılır."""
        try:
            baglam = self.b.stream_blob(_ad_denetle(ad), access=self.ERISIM)
            indirme = baglam.__enter__()
        except Exception as e:
            if self._yok_mu(e):
                raise DosyaYok(ad) from None
            raise

        def parcalar() -> Iterator[bytes]:
            try:
                yield from indirme
            finally:
                baglam.__exit__(None, None, None)

        return parcalar()

    def sil(self, ad: str) -> None:
        try:
            self.b.delete_blob(_ad_denetle(ad))
        except Exception as e:
            if not self._yok_mu(e):
                raise

    def eskileri_sil(self, onek: str, once: datetime) -> int:
        """onek ile başlayan ve `once`den önce yüklenmiş dosyaları siler (yarım kalan yüklemeler)."""
        eskiler = [b.pathname for b in self.b.query_blobs(prefix=onek) if b.uploaded_at < once]
        for i in range(0, len(eskiler), 1000):
            self.b.delete_blob(eskiler[i:i + 1000])
        return len(eskiler)


_etkin: Depo | None = None


def depo() -> Depo:
    """Ayardaki depo. Testler `ayarla()` ile başka (taklit) depo verebilir. Yerel depo her çağrıda
    VERI_KLASORU'ndan kurulur (testler klasörü değiştirebilir)."""
    global _etkin
    if _etkin is not None:
        return _etkin
    ayar = yapilandirma()
    if ayar.blob:
        _etkin = BlobDepo()
        return _etkin
    return YerelDepo(ayar.veri_klasoru)


def ayarla(yeni: Depo | None) -> None:
    global _etkin
    _etkin = yeni
