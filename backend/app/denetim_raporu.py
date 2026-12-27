"""EK-1 denetim raporu: hocanın denetim kurallarındaki (docs/denetim_kurallari.html) her madde için
sistemin kararı ve gerekçesi.

Karar: "doğru", "yanlış", "hocaya kaldı" (sistem karar veremedi; 18 Aralık kararı) ya da
"değerlendirilemedi" (EK-1 okunmadı ya da maddenin kontrolleri kapalı).

EK-1A (dönem içi stajı, 23 Aralık 2026): maddeler EK-1A'nın alanlarına uyarlanır (esleme). Alanlar EK-1
ile aynıdır, ek olarak haftanın staj günleri vardır; yaza özgü kontroller (19 bütünleme, 20 güz dersleri)
yerine haftalık gün kontrolleri (21, 22) sayılır, cumartesi maddesine işaretli günler de bakar.

ESLEME, 55 kontrolü hocanın maddelerine bağlayan tek tablodur. Bir kontrol birden çok maddeye
bakıyorsa (ör. 4: zorunlu alanlar boş değil), yalnızca o maddenin alanlarındaki bulgu sayılır.
Kararlar son kontrol sonuçlarından (kontrol_sonuclari) okunur; rapor kontrol çalıştırmaz.

Formlar sistemde doldurulunca (hoca_kararlari 12. bölüm) biçim maddeleri öğrencinin girdiği bilgiye
bakar (kontroller girilen bilgiyle çalışır); imza, kaşe ve başlık kutusu belgeden okunur. Bir alanın
belgede girilenle tutmaması (56) ya da elle değiştirilmesi (57) o alanın maddesine bulgu olarak
yazılır; belgenin güncel form olmaması (58) belge türü maddesine (0) yazılır.
"""

from __future__ import annotations

import io
from dataclasses import dataclass

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.basvuru_islemleri import DURUM_METINLERI, durum_hesapla, gecerli_belgeler
from app.kontrol_listesi import donem_maddeleri
from app.kontroller import etiket
from app import demo
from app.modeller import Basvuru, Donem, KontrolSonucuKaydi, Kullanici
from app.sifreleme import gizle

DOGRU, YANLIS, HOCAYA, DEGERLENDIRILEMEDI = "doğru", "yanlış", "hocaya kaldı", "değerlendirilemedi"


@dataclass(frozen=True)
class HocaMaddesi:
    no: int
    baslik: str
    yontem: str                              # Kuralla karar / Modelle karar / Model ve PDF incelemesi
    # (kontrol no, bakılan EK-1 alanları; None: kontrolün bütün bulguları bu maddeye aittir)
    kontroller: tuple[tuple[int, frozenset[str] | None], ...]
    alanlar: tuple[str, ...] = ()            # gerekçede okunan değeri gösterilen alanlar


def _k(no: int, *alanlar: str) -> tuple[int, frozenset[str] | None]:
    return (no, frozenset(alanlar) if alanlar else None)


KURAL, MODEL, MODEL_PDF = "Kuralla karar", "Modelle karar", "Model ve PDF incelemesi"

# Hocanın maddesi -> sistemin kontrolleri (madde 23 iptal, 24 maddeye 0 ile birleşti)
ESLEME: tuple[HocaMaddesi, ...] = (
    HocaMaddesi(0, "Belge türü", MODEL, (_k(2), _k(1, "dokuman_no")), ("dokuman_no",)),
    HocaMaddesi(1, "Öğrenci numarası", KURAL, (_k(44), _k(6, "ogrenci_no"), _k(4, "ogrenci_no")), ("ogrenci_no",)),
    HocaMaddesi(2, "Ad soyad", KURAL, (_k(45), _k(6, "ad_soyad"), _k(4, "ad_soyad")), ("ad_soyad",)),
    HocaMaddesi(3, "TC kimlik numarası", KURAL, (_k(5), _k(46), _k(4, "tc_kimlik_no")), ("tc_kimlik_no", "uyruk")),
    HocaMaddesi(4, "E-posta ve telefon", KURAL,
                (_k(8, "eposta", "telefon"), _k(47), _k(4, "eposta", "telefon")), ("eposta", "telefon")),
    HocaMaddesi(5, "Firma adı", KURAL, (_k(4, "isyeri_adi"),), ("isyeri_adi",)),
    HocaMaddesi(6, "Faaliyet alanı", KURAL, (_k(4, "faaliyet_alani"),), ("faaliyet_alani",)),
    HocaMaddesi(7, "Firma telefonu", KURAL,
                (_k(48, "isyeri_telefon"), _k(8, "isyeri_telefon"), _k(4, "isyeri_telefon")), ("isyeri_telefon",)),
    HocaMaddesi(8, "Firma e-postası", KURAL,
                (_k(49, "isyeri_eposta"), _k(8, "isyeri_eposta"), _k(4, "isyeri_eposta")), ("isyeri_eposta",)),
    HocaMaddesi(9, "Çalışan sayısı", MODEL, (_k(50), _k(4, "calisan_sayisi")), ("calisan_sayisi",)),
    HocaMaddesi(10, "Mühendis sayısı", MODEL, (_k(51), _k(11), _k(4, "muhendis_sayisi_alani")),
                ("muhendis_sayisi_alani",)),
    HocaMaddesi(11, "Yurt dışı stajı", KURAL, (_k(52, "yurt_disi"), _k(4, "yurt_disi")), ("yurt_disi",)),
    HocaMaddesi(12, "Staj tarihleri", KURAL, (_k(14), _k(4, "staj_baslama", "staj_bitis")),
                ("staj_baslama", "staj_bitis")),
    HocaMaddesi(13, "Cumartesi", KURAL, (_k(52, "cumartesi"), _k(4, "cumartesi")), ("cumartesi",)),
    HocaMaddesi(14, "Ücret", KURAL, (_k(52, "ucret_aliyor_mu"), _k(26), _k(4, "ucret_aliyor_mu")),
                ("ucret_aliyor_mu",)),
    HocaMaddesi(15, "Yetkili ad soyad", KURAL, (_k(53, "yetkili_ad"), _k(4, "yetkili_ad")), ("yetkili_ad",)),
    HocaMaddesi(16, "Görev unvanı", KURAL, (_k(53, "yetkili_unvan"), _k(4, "yetkili_unvan")), ("yetkili_unvan",)),
    HocaMaddesi(17, "Yetkili e-postası", KURAL,
                (_k(49, "yetkili_eposta"), _k(8, "yetkili_eposta"), _k(4, "yetkili_eposta")), ("yetkili_eposta",)),
    HocaMaddesi(18, "Yetkili telefonu", KURAL,
                (_k(48, "yetkili_telefon"), _k(8, "yetkili_telefon"), _k(4, "yetkili_telefon")), ("yetkili_telefon",)),
    HocaMaddesi(19, "Kaşe", MODEL_PDF, (_k(24, "isyeri_kasesi"),)),
    HocaMaddesi(20, "Yetkili imzası", MODEL_PDF, (_k(24, "isyeri_imzasi"),)),
    HocaMaddesi(21, "Onay tarihi ve teslim", KURAL, (_k(54), _k(25, "ogrenci_onay_tarihi")), ("ogrenci_onay_tarihi",)),
    HocaMaddesi(22, "Öğrenci imzası", MODEL_PDF, (_k(25, "ogrenci_imzasi"),)),
    HocaMaddesi(25, "Form başlık kutusu", MODEL,
                (_k(1, "revizyon_no", "revizyon_tarihi", "ilk_yayin_tarihi", "sayfa_no"),),
                ("dokuman_no", "ilk_yayin_tarihi", "revizyon_tarihi", "revizyon_no", "sayfa_no")),
    HocaMaddesi(26, "Staj tarihlerinin uygunluğu", KURAL, (_k(55), _k(16), _k(17), _k(19), _k(20)),
                ("staj_turu_gun_sayisi",)),
)

# EK-1A'ya uyarlanan maddeler: (madde no) -> (kontroller, gerekçede gösterilen alanlar)
EK1A_UYARLAMASI: dict[int, tuple[tuple[tuple[int, frozenset[str] | None], ...], tuple[str, ...]]] = {
    13: ((_k(52, "cumartesi"), _k(4, "cumartesi"), _k(22)), ("cumartesi", "staj_gunleri")),
    26: ((_k(55), _k(16), _k(17), _k(21), _k(22)), ("staj_turu_gun_sayisi", "staj_gunleri")),
}

FORM_BELGELERI = {"EK-1", "EK-1A"}
_YANLIS_SONUCLAR = {"ogrenci_duzeltmeli", "durur"}


# Belgeden okunan alanlar: belgede girilen bilgiyle karşılaştırılmaz (56, 57 bakmaz)
OKUNAN_ALANLAR = {"dokuman_no", "ilk_yayin_tarihi", "revizyon_tarihi", "revizyon_no", "sayfa_no",
                  "ogrenci_onay_tarihi"}


def _dogrulama_ekle(m: HocaMaddesi) -> HocaMaddesi:
    """Belgenin girilen bilgilerle doğrulanması: alanlı maddelere 56 ve 57, belge türüne 58."""
    if m.no == 0:
        return HocaMaddesi(m.no, m.baslik, m.yontem, (*m.kontroller, _k(58)), m.alanlar)
    alanlar = tuple(a for a in m.alanlar if a not in OKUNAN_ALANLAR)
    if not alanlar:
        return m
    return HocaMaddesi(m.no, m.baslik, m.yontem, (*m.kontroller, _k(56, *alanlar), _k(57, *alanlar)), m.alanlar)


def esleme(staj_turu: str = "yaz") -> tuple[HocaMaddesi, ...]:
    """Staj türüne göre maddeler: yaz stajı EK-1, dönem içi EK-1A."""
    maddeler = ESLEME if staj_turu != "donem_ici" else tuple(
        HocaMaddesi(m.no, m.baslik, m.yontem, *EK1A_UYARLAMASI[m.no]) if m.no in EK1A_UYARLAMASI else m
        for m in ESLEME
    )
    return tuple(_dogrulama_ekle(m) for m in maddeler)


def form_adi(staj_turu: str) -> str:
    return "EK-1A" if staj_turu == "donem_ici" else "EK-1"


def _bulgu_bu_maddenin_mi(sonuc: KontrolSonucuKaydi, alanlar: frozenset[str] | None) -> bool:
    if alanlar is None:
        return True
    return any(a.get("belge") in FORM_BELGELERI and a.get("alan") in alanlar for a in sonuc.alanlar or [])


def _okunan_metni(ek1, alanlar: tuple[str, ...]) -> str:
    if ek1 is None or not alanlar:
        return ""
    parcalar = []
    for a in alanlar:
        alan = ek1.alanlar.get(a)
        if alan is None:
            continue
        deger = gizle(a, alan.deger)
        metin = f"{etiket(a)}: {deger if deger not in (None, '') else 'boş'}"
        if ek1.dogrulama and alan.uyum is not None:
            # Sistemde girilen bilgi; belgede başka yazıyorsa ya da elle değiştirilmişse yanında
            if alan.uyum == "farkli":
                metin += f" (belgede: {gizle(a, alan.belgede) or 'boş'})"
            elif alan.uyum == "belirsiz":
                metin += " (belgede net okunamadı)"
            if alan.itiraz:
                metin += " (öğrenci: yanlış okunmuş)"
            if alan.elle == "evet":
                metin += " (elle değiştirilmiş)"
        elif alan.duzeltildi:
            metin += f" (öğrenci düzeltti; okunan: {gizle(a, alan.okunan) or 'boş'})"
        parcalar.append(metin)
    return "; ".join(parcalar)


def basvuru_raporu(db: Session, basvuru: Basvuru) -> list[dict]:
    sonuclar = {s.madde_no: s for s in db.scalars(
        select(KontrolSonucuKaydi).where(KontrolSonucuKaydi.basvuru_id == basvuru.id))}
    ek1 = None
    if FORM_BELGELERI & set(gecerli_belgeler(basvuru)):
        ek1 = durum_hesapla(db, basvuru).ek1
    okundu = ek1 is not None and ek1.kullanilabilir
    form = form_adi(basvuru.staj_turu)
    rapor = []
    for m in esleme(basvuru.staj_turu):
        calisan = [(no, alanlar) for no, alanlar in m.kontroller if no in sonuclar]
        bulgular = [sonuclar[no] for no, alanlar in calisan
                    if sonuclar[no].sonuc != "gecti" and _bulgu_bu_maddenin_mi(sonuclar[no], alanlar)]
        okunan = _okunan_metni(ek1, m.alanlar) if okundu else ""
        if not okundu:
            karar, gerekce = DEGERLENDIRILEMEDI, f"{form} okunmadı ya da okunamadı."
        elif any(b.sonuc in _YANLIS_SONUCLAR for b in bulgular):
            karar = YANLIS
            gerekce = " ".join(b.mesaj for b in bulgular if b.sonuc in _YANLIS_SONUCLAR and b.mesaj)
        elif bulgular:
            karar, gerekce = HOCAYA, " ".join(b.mesaj for b in bulgular if b.mesaj)
        elif calisan:
            karar = DOGRU
            gerekce = "Kural sağlandı (kontrol " + ", ".join(str(no) for no, _ in calisan) + " geçti)."
        else:
            karar, gerekce = DEGERLENDIRILEMEDI, "Bu maddenin kontrolleri çalışmadı ya da kapalı."
        if okunan:
            gerekce = f"{gerekce} {'Girilen' if ek1.dogrulama else 'Okunan'}: {okunan}."
        rapor.append({
            "no": m.no, "baslik": m.baslik, "yontem": m.yontem, "karar": karar, "gerekce": gerekce,
            "kontroller": [no for no, _ in m.kontroller],
        })
    return rapor


def esleme_tablosu(db: Session, donem_id: int) -> list[dict]:
    maddeler = donem_maddeleri(db, donem_id)
    donem = db.get(Donem, donem_id)
    staj_turu = donem.staj_turu.value if donem else "yaz"
    return [{
        "no": m.no, "baslik": m.baslik, "yontem": m.yontem,
        "kontroller": [{"no": no, "aciklama": maddeler[no].aciklama if no in maddeler else "",
                        "alanlar": sorted(etiket(a) for a in alanlar) if alanlar else []}
                       for no, alanlar in m.kontroller],
    } for m in esleme(staj_turu)]


def donem_excel(db: Session, donem: Donem, isteyen: Kullanici | None = None) -> bytes:
    """Üç sayfa: Kararlar (başvuru başına bir satır), Gerekçeler (madde başına bir satır), Eşleme."""
    basvurular = db.scalars(select(Basvuru).where(Basvuru.donem_id == donem.id)).all()
    basvurular = [b for b in basvurular if demo.ayni_dunya(isteyen, b.ogrenci)]     # demo kayıtları ayrı
    basvurular = sorted(basvurular, key=lambda b: (b.ogrenci.ogrenci_no or "", b.id))
    kitap = Workbook()
    kalin = Font(bold=True)

    kararlar = kitap.active
    kararlar.title = "Kararlar"
    kararlar.append(["Başvuru", "Öğrenci no", "Ad soyad", "Durum"]
                    + [f"{m.no}. {m.baslik}" for m in esleme(donem.staj_turu.value)])
    gerekceler = kitap.create_sheet("Gerekçeler")
    gerekceler.append(["Başvuru", "Öğrenci no", "Ad soyad", "Madde", "Madde adı", "Karar yöntemi", "Karar",
                       "Gerekçe", "Sistemin kontrolleri"])
    for b in basvurular:
        rapor = basvuru_raporu(db, b)
        kimlik = [b.id, b.ogrenci.ogrenci_no, b.ogrenci.ad_soyad]
        kararlar.append(kimlik + [DURUM_METINLERI[b.durum]] + [r["karar"] for r in rapor])
        for r in rapor:
            gerekceler.append(kimlik + [r["no"], r["baslik"], r["yontem"], r["karar"], r["gerekce"],
                                        ", ".join(str(n) for n in r["kontroller"])])

    esleme_sayfasi = kitap.create_sheet("Eşleme")
    esleme_sayfasi.append(["Hocanın maddesi", "Madde adı", "Karar yöntemi", "Sistemin kontrolü", "Kontrol", "Bakılan alanlar"])
    for m in esleme_tablosu(db, donem.id):
        for k in m["kontroller"]:
            esleme_sayfasi.append([m["no"], m["baslik"], m["yontem"], k["no"], k["aciklama"], ", ".join(k["alanlar"])])

    for sayfa in kitap.worksheets:
        for hucre in sayfa[1]:
            hucre.font = kalin
            hucre.alignment = Alignment(wrap_text=True, vertical="top")
        sayfa.freeze_panes = "A2"
    gerekceler.column_dimensions["H"].width = 80
    esleme_sayfasi.column_dimensions["E"].width = 60
    cikti = io.BytesIO()
    kitap.save(cikti)
    return cikti.getvalue()
