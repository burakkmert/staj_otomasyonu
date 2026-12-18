"""Kaynak parçalarında arama (PostgreSQL metin araması).

1. Sorudaki anlamlı sözcüklerin başları terim olur (metin.terimler).
2. PostgreSQL, terimlerden en az biriyle başlayan sözcüğü içeren parçaları getirir
   (to_tsquery('simple', 'staj:* | başvu:*'), GIN dizini) ve ts_rank_cd ile sıralar.
3. Her parça için kapsama hesaplanır: terimlerin yüzde kaçı parçada geçiyor. Kapsaması
   arama eşiğinin altında kalan parça atılır. Kalanlar kapsama, sonra ts_rank_cd sırasıyla
   dizilir ve en çok SOHBET_PARCA_SAYISI kadarı modele gider.
Hiç parça kalmazsa modele gidilmez; soru hocaya düşer.
"""

from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.modeller import KaynakParcasi
from app.sohbet.metin import kapsama, terimler

ADAY_SAYISI = 50     # veritabanından gelen en çok aday; kaynak küçük olduğu için hepsine yeter


@dataclass
class Bulunan:
    parca: KaynakParcasi
    kapsama: float
    puan: float          # ts_rank_cd


def adaylar(db: Session, terim_listesi: list[str]) -> list[Bulunan]:
    """Terimlerden en az birini içeren parçalar, kapsamalarıyla (eşik uygulanmadan)."""
    if not terim_listesi:
        return []
    # Terimler yalnızca harf ve rakamdan oluşur (metin.sozcukler), sorguyu bozamaz.
    sorgu = func.to_tsquery("simple", " | ".join(f"{t}:*" for t in terim_listesi))
    puan = func.ts_rank_cd(KaynakParcasi.arama, sorgu)
    satirlar = db.execute(
        select(KaynakParcasi, puan)
        .where(KaynakParcasi.arama.op("@@")(sorgu))
        .order_by(puan.desc(), KaynakParcasi.id)
        .limit(ADAY_SAYISI)
    ).all()
    return [Bulunan(p, kapsama(terim_listesi, f"{p.bolum}\n{p.metin}"), float(r)) for p, r in satirlar]


def ara(db: Session, soru: str, esik: float, en_cok: int) -> list[Bulunan]:
    bulunan = [b for b in adaylar(db, terimler(soru)) if b.kapsama >= esik]
    bulunan.sort(key=lambda b: (-b.kapsama, -b.puan, b.parca.id))
    return bulunan[:en_cok]
