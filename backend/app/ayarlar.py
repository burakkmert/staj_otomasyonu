"""Döneme bağlı ayarlar.

Kod sayıları kendi içine yazmaz, buradan okur. Komisyon başkanı bir ayarı değiştirince
(4. aşamada panelden) yalnızca o dönemin ayarı değişir ve değişiklik ayar_gecmisi'ne yazılır.
"""

from copy import deepcopy
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modeller import Ayar, AyarGecmisi, Donem

# Güncel form sürümleri (güncel_ayarlar 4. bölüm); 1 ve 2 numaralı kontroller ve EK-1 okuması buna bakar
VARSAYILAN_FORM_SURUMLERI: dict = {
    # EK-1'de iki sürüm geçerli (hocanın 25. kuralı); okuma ve 1. kontrol buradan okur
    "EK-1": {"dokuman_no": "KDYS.FR.0296", "revizyon_no": "01", "revizyon_tarihi": "2026-07-08",
             "ilk_yayin_tarihi": "2025-03-19", "sayfa_no": "1/1",
             "gecerli_surumler": [{"revizyon_no": "00", "revizyon_tarihi": None},
                                  {"revizyon_no": "01", "revizyon_tarihi": "2026-07-08"}]},
    "EK-1A": {"dokuman_no": "KDYS.FR.0297", "revizyon_no": "01", "revizyon_tarihi": "2026-07-08"},
    "EK-2": {"dokuman_no": "KDYS.FR.0298", "revizyon_no": "02", "revizyon_tarihi": "2026-07-08"},
}

# Ayarların bugünkü değerleri (docs/güncel_ayarlar.md 2, 3, 5, 10, 11 ve 12. bölüm).
# (ad, değer, açık mı)
VARSAYILAN_AYARLAR: list[tuple[str, Any, bool]] = [
    # Süre ve gün sayımı
    ("zorunlu_staj_sayisi", 2, True),
    ("staj_suresi_is_gunu", 20, True),
    ("donem_ici_haftalik_en_az_gun", 3, True),
    # Başvuru dönemi: tarihler dönemin kendisinde (açılış, kapanış); sistem ilan edilen son günden
    # sonra bu kadar gün daha açık kalır (2027: 15 Temmuz ilan, 17 Temmuz 00:00'da kapanır)
    ("basvuru_ek_sure_gun", 1, True),
    ("donem_ici_basvuru_son_gun", 10, True),
    # Belge okuma: alanların bu yüzdesinden fazlası okunamadı ya da emin değilse belge okunamadı sayılır
    ("belge_okunamadi_esik_yuzde", 20, True),
    # Belge yükleme: en büyük dosya (MB)
    ("en_buyuk_dosya_mb", 10, True),
    ("defter_en_buyuk_mb", 50, True),           # staj defteri (yalnızca PDF)
    # EK-1 yükleme tarihi staj başlangıcından en az bu kadar gün önce olmalı (54. kontrol); değilse
    # geç başvuru: gönderilebilir, öğrenci uyarılır, komisyona işaretli düşer
    ("teslim_en_az_gun_once", 10, True),
    # Güncel form sürümleri (4. bölüm)
    ("form_surumleri", VARSAYILAN_FORM_SURUMLERI, True),
    # EK-2
    ("net_asgari_ucret", None, True),           # girilmedi; 31. kontrol hocaya düşer
    ("ucret_alt_sinir_yuzde", 30, True),
    # Bildirim
    ("hatirlatma_araligi_gun", 2, True),
    ("en_cok_hatirlatma", 3, True),
    # Öğrenciye takvim hatırlatmaları (10. bölüm; 19 Aralık 2026 kararı: günler panelden değişir)
    ("hatirlatma_onay_gun_kala", 10, True),     # onay gelmediyse komisyona yaz
    ("hatirlatma_dilekce_gun_kala", 7, True),   # tarih değişikliği ya da vazgeçme dilekçesi
    ("dilekce_en_az_gun", 5, True),             # dilekçe en az bu kadar gün önce verilir
    ("hatirlatma_sgk_gun_kala", 3, True),       # SGK kaydını e-Devlet'ten kontrol et
    ("hatirlatma_teslim_gun_once", 10, True),   # defter ve sicil fişi: son teslimden önce ikinci hatırlatma
    # Staj sonu
    # Defter ve sicil fişi: yaz stajında güz yarıyılı başlangıcından, dönem içinde bitişten bu kadar gün
    ("teslim_suresi_gun", 30, True),
    ("vlog_en_az_dakika", 10, True),
    # Sicil fişi not ortalaması (A=4, B=3, C=2, D=1) bunun altındaysa komisyona "geçme sınırının
    # altında" uyarısı çıkar. Sicil fişinde sınır yazmıyor; 7. aşamada varsayılan "Orta" seçildi.
    ("sicil_gecme_ortalama", 2, True),
    # Tek tuşla açılıp kapananlar
    ("staj_defteri", None, True),
    ("vlog", None, True),
    ("sicil_fisi", None, True),
    ("ek2", None, True),
    ("banka_dekontu", None, True),
    ("ek3_onay_kutusu", None, True),
    ("telegram_bildirimi", None, True),
]


class AyarBulunamadi(KeyError):
    pass


def _ayar(db: Session, donem_id: int, ad: str) -> Ayar:
    ayar = db.scalar(select(Ayar).where(Ayar.donem_id == donem_id, Ayar.ad == ad))
    if ayar is None:
        raise AyarBulunamadi(f"{ad} ayarı {donem_id} numaralı dönemde yok.")
    return ayar


def varsayilanlari_yaz(db: Session, donem: Donem) -> None:
    """Dönemde henüz olmayan ayarları bugünkü değerleriyle ekler; var olanlara dokunmaz."""
    mevcut = set(db.scalars(select(Ayar.ad).where(Ayar.donem_id == donem.id)))
    for ad, deger, acik in VARSAYILAN_AYARLAR:
        if ad not in mevcut:
            db.add(Ayar(donem_id=donem.id, ad=ad, deger=deepcopy(deger), acik=acik))
    db.flush()


def deger(db: Session, donem_id: int, ad: str) -> Any:
    return _ayar(db, donem_id, ad).deger


def acik_mi(db: Session, donem_id: int, ad: str) -> bool:
    return _ayar(db, donem_id, ad).acik


def degistir(
    db: Session,
    donem_id: int,
    ad: str,
    *,
    degistiren_id: int | None,
    yeni_deger: Any = ...,
    yeni_acik: bool | None = None,
) -> Ayar:
    """Ayarı değiştirir ve geçmişe yazar. Yalnızca verilen alan değişir."""
    ayar = _ayar(db, donem_id, ad)
    gecmis = AyarGecmisi(
        ayar_id=ayar.id,
        eski_deger=ayar.deger,
        eski_acik=ayar.acik,
        degistiren_id=degistiren_id,
    )
    if yeni_deger is not ...:
        ayar.deger = yeni_deger
    if yeni_acik is not None:
        ayar.acik = yeni_acik
    gecmis.yeni_deger = ayar.deger
    gecmis.yeni_acik = ayar.acik
    db.add(gecmis)
    db.flush()
    return ayar
