"""Sistemde doldurulan formların iş kuralları.

- Taslak: öğrencinin yazdığı alanlar kaydedilir; öğrenci sonra devam eder.
- Basılacak bilgiler: taslak + hesap (ad, numara, e-posta) + başvuru (tarihler, gün sayısı, cumartesi)
  + EK-2'de EK-1'den gelenler; kâğıda basıldıkları biçimde (31.12.2027, Evet/Hayır).
- İndirme: biçim hatası varsa indirilemez. Bilgiler önceki indirmeyle aynıysa aynı sürüm, değiştiyse
  yeni sürüm verilir (indirilen_formlar). PDF'in içine görünmez kimlik yazılır.
- Bilgi değişince: önceden indirilmiş form artık güncel değildir; öğrenci formu yeniden indirip
  imzalatmalıdır. Daha önce yüklenen belge geçersiz sayılır (58. madde), EK-3 onayı sıfırlanır.
- Yükleme: PDF'te kimlik varsa başvuru, form ve sürüm tutmalı; tutmuyorsa yükleme reddedilir.
  Kimlik yoksa (taranmış belge) belge güncel sürüme bağlanır, içeriği doğrulamada karşılaştırılır.
"""

import hashlib
import json
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import ayarlar, saat
from app.formlar import sablon
from app.formlar.tanim import BIRLESIK, EK1, FORM_ADLARI, HESAP, OGRENCI, SISTEM, alanlar, denetle, ogrenci_alanlari
from app.modeller import Basvuru, FormTaslagi, IndirilenForm, Kullanici, StajTuru

BOLUM = "Bilgisayar"
EK2_EK1DEN = {"tc_kimlik_no": "tc_kimlik_no", "dogum_tarihi": "dogum_tarihi", "telefon": "telefon",
              "firma_adi": "isyeri_adi", "calisan_sayisi": "calisan_sayisi"}
# EK-2'de öğrenci yazmadıysa EK-1'deki değer önerilir
EK2_ONERILEN = {"firma_telefon": "isyeri_telefon", "firma_faks": "faks"}


def _hata(kod: int, mesaj: str, ayrinti: dict | None = None):
    from app.basvuru_islemleri import IsKuraliHatasi

    return IsKuraliHatasi(kod, mesaj, ayrinti)


def ek1_turu(basvuru: Basvuru) -> str:
    """Başvurunun kabul formu: yaz stajında EK-1, dönem içinde EK-1A."""
    return "EK-1A" if basvuru.staj_turu == StajTuru.donem_ici.value else "EK-1"


def form_turu(basvuru: Basvuru, belge_turu: str) -> str:
    """Yüklenen belgenin türünden (EK-1, EK-2) formun türü."""
    return ek1_turu(basvuru) if belge_turu == "EK-1" else belge_turu


def belge_turu(form: str) -> str:
    return "EK-1" if form in ("EK-1", "EK-1A") else form


def taslak(db: Session, basvuru: Basvuru, tur: str) -> FormTaslagi | None:
    return db.scalar(select(FormTaslagi).where(FormTaslagi.basvuru_id == basvuru.id, FormTaslagi.tur == tur))


def form_var_mi(db: Session, basvuru: Basvuru) -> bool:
    """Başvuruda sistemde doldurulmuş form var mı (yeni akış)?"""
    return db.scalar(select(FormTaslagi.id).where(FormTaslagi.basvuru_id == basvuru.id).limit(1)) is not None


def ucretli(db: Session, basvuru: Basvuru) -> bool:
    t = taslak(db, basvuru, ek1_turu(basvuru))
    return bool(t and (t.degerler or {}).get("ucret_aliyor_mu") == "E")


def istenen_formlar(db: Session, basvuru: Basvuru) -> list[str]:
    """Doldurulacak formlar: EK-1 (EK-1A); ücret "Evet" ve EK-2 şartı açıksa EK-2."""
    turler = [ek1_turu(basvuru)]
    if ucretli(db, basvuru) and ayarlar.acik_mi(db, basvuru.donem_id, "ek2"):
        turler.append("EK-2")
    return turler


# --- bilgiler -----------------------------------------------------------------------


def _staj_adi(basvuru: Basvuru, gun_sayisi: int) -> str:
    ad = "Dönem içi stajı" if basvuru.staj_turu == StajTuru.donem_ici.value else "Yaz stajı"
    return f"{ad} {basvuru.kacinci_staj}, {gun_sayisi} iş günü"


def ham_degerler(db: Session, basvuru: Basvuru, tur: str) -> dict:
    """Formun bütün bilgileri, ham hâliyle (tarihler ISO, E/H): girilen + hesap + başvuru."""
    ogrenci: Kullanici = basvuru.ogrenci
    t = taslak(db, basvuru, tur)
    girilen = dict((t.degerler if t else None) or {})
    gun_sayisi = ayarlar.deger(db, basvuru.donem_id, "staj_suresi_is_gunu")
    sistem = {
        "ad_soyad": ogrenci.ad_soyad or "", "ogrenci_no": ogrenci.ogrenci_no or "", "eposta": ogrenci.eposta,
        "bolum": BOLUM, "staj_baslama": basvuru.baslangic.isoformat(), "staj_bitis": basvuru.bitis.isoformat(),
        "cumartesi": "E" if basvuru.cumartesi else "H", "staj_turu_gun_sayisi": _staj_adi(basvuru, gun_sayisi),
        "gun_sayisi": str(gun_sayisi),
    }
    degerler: dict = {}
    ek1 = ham_degerler(db, basvuru, ek1_turu(basvuru)) if tur == "EK-2" else {}
    for a in alanlar(tur):
        if a.kim == OGRENCI:
            deger = girilen.get(a.anahtar, "")
            if not deger and tur == "EK-2" and a.anahtar in EK2_ONERILEN and a.anahtar not in girilen:
                deger = ek1.get(EK2_ONERILEN[a.anahtar], "")
            if not deger and a.anahtar == "telefon" and "telefon" not in girilen:
                deger = ogrenci.telefon or ""
        elif a.kim == EK1:
            deger = ek1.get(EK2_EK1DEN[a.anahtar], "")
        else:
            deger = sistem.get(a.anahtar, "")
        degerler[a.anahtar] = deger
    return degerler


def _kagitta_tarih(iso: str) -> str:
    try:
        return date.fromisoformat(iso).strftime("%d.%m.%Y")
    except ValueError:
        return iso


def _tutar(deger: str) -> str:
    from app.okuma_denemesi.karsilastirma import tutar_coz

    tutar = tutar_coz(deger)
    if tutar is None:
        return deger
    return f"{tutar:,.2f} TL".replace(",", "_").replace(".", ",").replace("_", ".")


def _iban(deger: str) -> str:
    sade = deger.replace(" ", "").upper()
    return " ".join(sade[i:i + 4] for i in range(0, len(sade), 4))


def basilacak(tur: str, ham: dict) -> dict:
    """Kâğıda basılacak biçim: tarihler gün.ay.yıl, E/H "Evet"/"Hayır", mühendis sayısı ve alanı tek
    hücrede, ücret "17.002,50 TL", IBAN dörderli. Boş alan boş kalır."""
    cikti: dict = {}
    for a in alanlar(tur):
        deger = str(ham.get(a.anahtar) or "").strip()
        if deger and a.tur == "tarih":
            deger = _kagitta_tarih(deger)
        elif deger and a.tur == "eh":
            deger = {"E": "Evet", "H": "Hayır"}.get(deger, deger)
        elif deger and a.tur == "tutar":
            deger = _tutar(deger)
        elif deger and a.tur == "iban":
            deger = _iban(deger)
        cikti[a.anahtar] = deger
    for hedef, (sayi, alan) in BIRLESIK.items():
        if sayi in cikti:
            s, al = cikti.pop(sayi), cikti.pop(alan)
            cikti[hedef] = f"{s} ({al})" if s and al else (s or al)
    return cikti


def ozet(degerler: dict) -> str:
    return hashlib.sha256(json.dumps(degerler, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def hatalar(db: Session, basvuru: Basvuru, tur: str, ham: dict | None = None) -> dict[str, str]:
    ham = ham if ham is not None else ham_degerler(db, basvuru, tur)
    return denetle(tur, ham, bugun=saat.bugun(), kacinci_staj=basvuru.kacinci_staj)


# --- sürümler ---------------------------------------------------------------------------


def son_indirilen(db: Session, basvuru_id: int, tur: str) -> IndirilenForm | None:
    return db.scalar(select(IndirilenForm).where(IndirilenForm.basvuru_id == basvuru_id, IndirilenForm.tur == tur)
                     .order_by(IndirilenForm.surum.desc()).limit(1))


def gecerli_surum(db: Session, basvuru: Basvuru, tur: str) -> IndirilenForm | None:
    """Bugünkü bilgilerle aynı olan son indirilen sürüm. Bilgiler indirmeden sonra değiştiyse None."""
    son = son_indirilen(db, basvuru.id, tur)
    if son is None:
        return None
    return son if son.ozet == ozet(basilacak(tur, ham_degerler(db, basvuru, tur))) else None


def surum_degerleri(db: Session, basvuru_id: int, tur: str, surum: int) -> dict | None:
    kayit = db.scalar(select(IndirilenForm).where(
        IndirilenForm.basvuru_id == basvuru_id, IndirilenForm.tur == tur, IndirilenForm.surum == surum))
    return dict(kayit.degerler) if kayit else None


def onceki_surumler(db: Session, basvuru_id: int, tur: str, surum: int) -> list[tuple[int, dict]]:
    """Bu sürümden önce indirilmiş sürümler (eski bilgilerle doldurulmuş formu tanımak için)."""
    return [(k.surum, dict(k.degerler)) for k in db.scalars(select(IndirilenForm).where(
        IndirilenForm.basvuru_id == basvuru_id, IndirilenForm.tur == tur, IndirilenForm.surum < surum,
    ).order_by(IndirilenForm.surum.desc()))]


def dosya_adi(basvuru: Basvuru, tur: str) -> str:
    return f"{basvuru.ogrenci.ogrenci_no or basvuru.id}_{tur}.pdf"


# --- kaydetme ve indirme -------------------------------------------------------------------


def _degistirilebilir(basvuru: Basvuru) -> None:
    from app.basvuru_islemleri import _degistirilebilir_mi

    _degistirilebilir_mi(basvuru)


def _turu_denetle(db: Session, basvuru: Basvuru, tur: str) -> None:
    if tur not in (ek1_turu(basvuru), "EK-2"):
        raise _hata(404, f"Bu başvuruda {tur} formu yok.")
    if tur == "EK-2" and not ayarlar.acik_mi(db, basvuru.donem_id, "ek2"):
        raise _hata(409, "Bu dönemde EK-2 istenmiyor.")


def bilgiler_degisince(db: Session, basvuru: Basvuru, kullanici_id: int | None, neden: str) -> list[str]:
    """Bir bilgi değişti (form, staj günleri ya da hesap). Daha önce indirilmiş ama artık güncel olmayan
    formların listesini döndürür; varsa EK-3 onayı sıfırlanır ve işlem kaydına yazılır."""
    from app.basvuru_islemleri import islem_yaz, onay_sifirla

    eskiyen = [tur for tur in (ek1_turu(basvuru), "EK-2")
               if son_indirilen(db, basvuru.id, tur) is not None and gecerli_surum(db, basvuru, tur) is None]
    if eskiyen:
        islem_yaz(db, "form_eskidi", kullanici_id=kullanici_id, basvuru_id=basvuru.id,
                  neden=f"{neden} Yeniden indirilmesi gereken: {', '.join(eskiyen)}.")
        onay_sifirla(db, basvuru, kullanici_id, neden)
    return eskiyen


def kaydet(db: Session, basvuru: Basvuru, ogrenci: Kullanici, tur: str, gelen: dict) -> list[str]:
    """Öğrencinin yazdığı alanları taslağa kaydeder (hatalı alan da kaydedilir, indirme kapalı kalır).
    Kilitli alanlar yok sayılır. Döner: yeniden indirilmesi gereken formlar."""
    from app.basvuru_islemleri import islem_yaz, yeniden_kontrol

    _degistirilebilir(basvuru)
    _turu_denetle(db, basvuru, tur)
    yazilabilir = ogrenci_alanlari(tur)
    t = taslak(db, basvuru, tur)
    if t is None:
        t = FormTaslagi(basvuru_id=basvuru.id, tur=tur, degerler={}, guncelleme=saat.simdi())
        db.add(t)
    yeni = dict(t.degerler or {})
    degisen = []
    for anahtar, deger in (gelen or {}).items():
        if anahtar not in yazilabilir:
            continue
        deger = ("" if deger is None else str(deger)).strip()[:300]
        if anahtar in ("tc_kimlik_no", "iban", "vergi_no", "sgk_no"):
            deger = deger.replace(" ", "").upper()
        if yeni.get(anahtar, None) != deger:
            degisen.append(anahtar)
        yeni[anahtar] = deger
    t.degerler, t.guncelleme = yeni, saat.simdi()
    db.flush()
    eskiyen = []
    if degisen:
        islem_yaz(db, "form_kaydedildi", kullanici_id=ogrenci.id, basvuru_id=basvuru.id, yeni=tur,
                  ayrinti={"alanlar": degisen})
        eskiyen = bilgiler_degisince(db, basvuru, ogrenci.id, f"{tur} bilgileri değişti.")
        yeniden_kontrol(db, basvuru, ogrenci.id, f"{tur} bilgileri kaydedildi.")
    return eskiyen


def indir(db: Session, basvuru: Basvuru, kullanici: Kullanici, tur: str) -> tuple[bytes, str]:
    """Formu doldurur ve PDF olarak verir. Hatalı alan varsa indirilemez."""
    from app.basvuru_islemleri import islem_yaz

    _turu_denetle(db, basvuru, tur)
    if taslak(db, basvuru, tur) is None:
        raise _hata(409, f"Önce {tur} formunu doldurun.")
    ham = ham_degerler(db, basvuru, tur)
    sorunlar = hatalar(db, basvuru, tur, ham)
    if sorunlar:
        raise _hata(409, f"{tur} formunda düzeltilmesi gereken alanlar var; form indirilemez.", {"hatalar": sorunlar})
    degerler = basilacak(tur, ham)
    o = ozet(degerler)
    son = son_indirilen(db, basvuru.id, tur)
    if son is not None and son.ozet == o:
        kayit = son
    else:
        kayit = IndirilenForm(basvuru_id=basvuru.id, tur=tur, surum=(son.surum + 1) if son else 1,
                              degerler=degerler, ozet=o, indiren_id=kullanici.id, zaman=saat.simdi())
        db.add(kayit)
        db.flush()
    kimlik = sablon.Kimlik(basvuru.id, tur, kayit.surum, o)
    try:
        pdf = sablon.pdf_uret(tur, degerler, kimlik, f"{tur} {FORM_ADLARI[tur]}")
    except sablon.SablonHatasi as e:
        raise _hata(503, f"Form şu an hazırlanamadı ({e}). Biraz sonra yeniden deneyin.") from None
    islem_yaz(db, "form_indirildi", kullanici_id=kullanici.id, basvuru_id=basvuru.id, yeni=f"{tur} sürüm {kayit.surum}")
    return pdf, dosya_adi(basvuru, tur)


def yuklemeyi_eslestir(db: Session, basvuru: Basvuru, belge_turu_: str, icerik: bytes) -> tuple[int, str]:
    """Yüklenen belgeyi bir form sürümüne bağlar: (sürüm, "eslesti" ya da "yok").

    Başka başvurunun, başka formun ya da eski bilgilerin PDF'i (görünmez kimlikten anlaşılır)
    anlaşılır bir mesajla reddedilir. Kimlik yoksa (taranmış belge) içerik okumada karşılaştırılır."""
    tur = form_turu(basvuru, belge_turu_)
    guncel = gecerli_surum(db, basvuru, tur)
    if guncel is None:
        if son_indirilen(db, basvuru.id, tur) is not None:
            raise _hata(409, f"{tur} formundaki bilgiler, formu indirdikten sonra değişti. Formu yeniden indirip "
                             "imzalatman ve kaşeletmen gerekiyor.", {"kod": "yeniden_indir"})
        raise _hata(409, f"Önce {tur} formunu sistemde doldurup indirin; imzalatıp kaşelettikten sonra yükleyin.",
                    {"kod": "once_indir"})
    kimlik = sablon.kimlik_oku(icerik)
    if kimlik is None:
        return guncel.surum, "yok"
    if kimlik.basvuru_id != basvuru.id:
        raise _hata(422, "Yüklediğiniz form başka bir başvuruya ait. Kendi başvurunuzun formunu indirip yükleyin.",
                    {"kod": "baska_basvuru"})
    if kimlik.tur != tur:
        raise _hata(422, f"Yüklediğiniz dosya {kimlik.tur} formu; buraya {tur} yüklemelisiniz.", {"kod": "baska_form"})
    if kimlik.surum != guncel.surum:
        raise _hata(422, f"Yüklediğiniz {tur} eski bilgilerle indirilmiş (sürüm {kimlik.surum}). Bilgileriniz değişti; "
                         "güncel formu indirip imzalatmanız gerekiyor.", {"kod": "eski_surum"})
    return guncel.surum, "eslesti"


# --- ekran ---------------------------------------------------------------------------------


def ekran(db: Session, basvuru: Basvuru, tur: str) -> dict:
    """Form ekranının bilgileri: alanlar (bölüm sırasıyla), değerler, hatalar, indirme durumu."""
    ham = ham_degerler(db, basvuru, tur)
    sorunlar = hatalar(db, basvuru, tur, ham)
    son = son_indirilen(db, basvuru.id, tur)
    guncel = gecerli_surum(db, basvuru, tur)
    return {
        "tur": tur,
        "ad": FORM_ADLARI[tur],
        "kaydedildi": taslak(db, basvuru, tur) is not None,
        "alanlar": [{
            "anahtar": a.anahtar, "etiket": a.etiket, "bolum": a.bolum, "tur": a.tur,
            "kilitli": a.kim != OGRENCI,
            "kaynak": {HESAP: "Hesabından gelir", SISTEM: "Sistem hesaplar", EK1: "EK-1'den gelir"}.get(a.kim),
            "zorunlu": a.zorunlu, "not": a.not_, "kase_istisnasi": a.kase_istisnasi,
            "deger": ham.get(a.anahtar, ""),
        } for a in alanlar(tur)],
        "hatalar": sorunlar,
        "indirilebilir": not sorunlar and taslak(db, basvuru, tur) is not None,
        "son_surum": son.surum if son else None,
        "guncel_surum": guncel.surum if guncel else None,
        "yeniden_indirilmeli": son is not None and guncel is None,
        "dosya_adi": dosya_adi(basvuru, tur),
    }
