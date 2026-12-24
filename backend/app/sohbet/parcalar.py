"""Soru-cevabın kaynak parçaları: güncel_ayarlar.md, komisyonun yüklediği belgeler (yönetmelik, yönerge,
el kitabı), açık duyurular ve komisyonun onayladığı cevaplar.

Parçalar kaynak_parcalari tablosunda durur; her parçanın bir arama sütunu vardır (tsvector).
- güncel_ayarlar.md "## " başlıklarına bölünür. Uzun bölüm, paragraf ya da tablo sınırından
  birkaç parçaya ayrılır; bölüm adı her parçada kalır. Dosyanın özeti saklanır, dosya değişince
  parçalar yeniden kurulur (her soruda bakılır, uygulamayı yeniden başlatmak gerekmez).
- Duyuru eklenince, düzenlenince ya da kapatılınca duyuru parçaları yeniden kurulur.
- Yüklenen belgenin metni çıkarılır (kaynak_belge.py) ve aynı yolla parçalanır.
- Komisyonun onayladığı her cevap (soru ve cevap) bir parça olur; "Listeden kaldır" denirse parça kalkar.

Kaynağa girmeyen bölümler yalnızca DISARIDA_KALAN_BOLUMLER listesindedir (19 Aralık 2026 kararı).
"""

import hashlib
import re
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.modeller import Duyuru, KaynakBelge, KaynakParcasi, SohbetSorusu, SoruDurumu
from app.sohbet.metin import arama_metni
from app.yapilandirma import yapilandirma

KAYNAK_AYARLAR = "ayarlar"
KAYNAK_BELGE = "belge"
KAYNAK_DUYURU = "duyuru"
KAYNAK_HOCA = "hoca_cevabi"

KAYNAK_ADLARI = {
    KAYNAK_AYARLAR: "Bölüm staj kuralları",
    KAYNAK_BELGE: "Yüklenen belge",
    KAYNAK_DUYURU: "Duyuru",
    KAYNAK_HOCA: "Komisyonun onaylı cevabı",
}

# Dosyanın başındaki not (ilk "## " başlığına kadar olan her şey) de kaynağa girmez.
DISARIDA_KALAN_BOLUMLER = (
    "12. Yapay zeka",
    "15. Yönetim paneli",
    "16. Kontrol listesi",
    "19. Açık kalanlar",
    "Kalkan eski kurallar (5. sürüm)",
)

# Bir parçanın en uzun hali (karakter). Daha uzun bölüm paragraf ya da tablo sınırından bölünür;
# tek bir paragraf ya da tablo bundan uzunsa bölünmez.
PARCA_EN_UZUN = 1500


@dataclass
class Bolum:
    baslik: str
    metin: str


def bolumlere_ayir(md: str) -> list[Bolum]:
    """'## ' başlıklarına göre bölümler. İlk başlıktan önceki not atılır."""
    bolumler: list[Bolum] = []
    baslik: str | None = None
    satirlar: list[str] = []
    for satir in md.splitlines():
        if satir.startswith("## "):
            if baslik is not None:
                bolumler.append(Bolum(baslik, "\n".join(satirlar).strip()))
            baslik, satirlar = satir[3:].strip(), []
        elif baslik is not None:
            satirlar.append(satir)
    if baslik is not None:
        bolumler.append(Bolum(baslik, "\n".join(satirlar).strip()))
    return bolumler


def bloklar(metin: str) -> list[str]:
    """Boş satırla ayrılmış paragraflar; tablo ve liste tek blok kalır."""
    return [b.strip() for b in re.split(r"\n\s*\n", metin) if b.strip()]


def bolumu_parcala(metin: str, en_uzun: int = PARCA_EN_UZUN) -> list[str]:
    parcalar: list[str] = []
    simdiki = ""
    for blok in bloklar(metin):
        if simdiki and len(simdiki) + 2 + len(blok) > en_uzun:
            parcalar.append(simdiki)
            simdiki = blok
        else:
            simdiki = f"{simdiki}\n\n{blok}" if simdiki else blok
    if simdiki:
        parcalar.append(simdiki)
    return parcalar


def ayar_parcalari(md: str) -> list[tuple[str, str]]:
    """(bölüm adı, metin) listesi; dışarıda kalan bölümler yok."""
    sonuc = []
    for bolum in bolumlere_ayir(md):
        if bolum.baslik in DISARIDA_KALAN_BOLUMLER:
            continue
        for parca in bolumu_parcala(bolum.metin):
            sonuc.append((bolum.baslik, parca))
    return sonuc


def _parca(kaynak: str, bolum: str, metin: str, sira: int, ref_id: int | None = None,
           ozet: str | None = None) -> KaynakParcasi:
    return KaynakParcasi(
        kaynak=kaynak, ref_id=ref_id, bolum=bolum, sira=sira, metin=metin, ozet=ozet,
        arama=func.to_tsvector("simple", arama_metni(f"{bolum}\n{metin}")),
    )


def kaynak_dosyasi() -> Path:
    return Path(yapilandirma().sohbet_kaynak_dosyasi)


def ayarlari_guncelle(db: Session) -> None:
    """güncel_ayarlar.md değiştiyse (ya da hiç yüklenmediyse) parçalarını yeniden kurar."""
    yol = kaynak_dosyasi()
    if not yol.is_file():
        raise FileNotFoundError(f"Chatbot kaynağı bulunamadı: {yol}")
    icerik = yol.read_text(encoding="utf-8")
    ozet = hashlib.sha256(icerik.encode("utf-8")).hexdigest()
    eski = db.scalar(select(KaynakParcasi.ozet).where(KaynakParcasi.kaynak == KAYNAK_AYARLAR).limit(1))
    if eski == ozet:
        return
    db.execute(delete(KaynakParcasi).where(KaynakParcasi.kaynak == KAYNAK_AYARLAR))
    for sira, (bolum, metin) in enumerate(ayar_parcalari(icerik)):
        db.add(_parca(KAYNAK_AYARLAR, bolum, metin, sira, ozet=ozet))
    db.flush()


def duyurulari_guncelle(db: Session) -> None:
    """Açık duyurular kaynak olur; kapatılan duyuru kaynaktan çıkar."""
    db.execute(delete(KaynakParcasi).where(KaynakParcasi.kaynak == KAYNAK_DUYURU))
    for duyuru in db.scalars(select(Duyuru).where(Duyuru.acik.is_(True)).order_by(Duyuru.id)):
        db.add(_parca(KAYNAK_DUYURU, duyuru.baslik, duyuru.metin, 0, ref_id=duyuru.id))
    db.flush()


def hoca_cevabini_guncelle(db: Session, soru: SohbetSorusu) -> None:
    """Onaylı ve listede olan cevap (soru ve cevabı) bir parça olur; değilse parça kalkar."""
    db.execute(delete(KaynakParcasi).where(
        KaynakParcasi.kaynak == KAYNAK_HOCA, KaynakParcasi.ref_id == soru.id))
    if soru.durum == SoruDurumu.komisyon_cevapladi.value and soru.kaynak_olsun and soru.hoca_cevabi:
        db.add(_parca(KAYNAK_HOCA, soru.soru, soru.hoca_cevabi, 0, ref_id=soru.id))
    db.flush()


def belge_parcalari(ad: str, metin: str) -> list[tuple[str, str]]:
    """Yüklenen belgenin metni: "## " başlıkları varsa onlara, yoksa paragraf sınırından bölünür.
    Bölüm adı ekranda "Belge adı, başlık" biçiminde görünür."""
    bolumler = bolumlere_ayir(metin)
    if not bolumler:
        bolumler = [Bolum("", metin)]
    sonuc = []
    for bolum in bolumler:
        baslik = f"{ad}, {bolum.baslik}" if bolum.baslik else ad
        for parca in bolumu_parcala(bolum.metin):
            sonuc.append((baslik, parca))
    return sonuc


def belgeyi_guncelle(db: Session, belge: KaynakBelge, metin: str | None) -> int:
    """Belgenin parçalarını yeniden kurar; metin None ise (belge silindi) yalnızca kaldırır."""
    db.execute(delete(KaynakParcasi).where(KaynakParcasi.kaynak == KAYNAK_BELGE, KaynakParcasi.ref_id == belge.id))
    adet = 0
    if metin:
        for sira, (bolum, parca) in enumerate(belge_parcalari(belge.ad, metin)):
            db.add(_parca(KAYNAK_BELGE, bolum, parca, sira, ref_id=belge.id))
            adet += 1
    db.flush()
    return adet
