"""Sistemde doldurulan formların alanları ve alan alan biçim denetimi.

Alanlar resmi formdaki bölüm sırasıyla durur (Öğrencinin / Staj yapılan yerin / İşveren veya
yetkilinin). İmza, kaşe, öğrencinin elle yazacağı onay tarihi ve komisyonun alanları yoktur.

Kim doldurur:
- "ogrenci": öğrenci yazar.
- "hesap": öğrencinin hesabından gelir, kilitlidir (ad soyad, numara, e-posta).
- "sistem": başvurudan ya da kurallardan gelir, kilitlidir (bölüm, tarihler, gün sayısı, cumartesi).
- "ek1": EK-2'de EK-1'den gelir, kilitlidir (EK-1'de değiştirilir).

Biçim kuralları docs/denetim_kurallari.html'deki tanımlardır (app.ek1_bicim, app.dogrulama); aynı
kurallar yüklenen belgenin kontrollerinde de (app.kontroller) çalışır.
"""

import re
from dataclasses import dataclass
from datetime import date

from app.dogrulama import iban_gecerli, sgk_no_gecerli, tc_gecerli, vergi_no_gecerli
from app.ek1_bicim import (
    ad_soyad_gecerli,
    cep_telefonu_mu,
    dahili_mi,
    eposta_gecerli,
    numaralar,
    ogrenci_no_sorunu,
    telefon_gecerli,
    yetkili_adi_gecerli,
)
from app.okuma_denemesi.karsilastirma import tutar_coz

OGRENCI, HESAP, SISTEM, EK1 = "ogrenci", "hesap", "sistem", "ek1"
EN_UZUN = 200
KASE_NOTU = "Kaşede yazıyorsa boş bırakabilirsiniz."
GUNLER = ["Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi"]


@dataclass(frozen=True)
class FormAlani:
    anahtar: str
    etiket: str
    bolum: str
    tur: str = "metin"          # metin, tarih, telefon, cep, eposta, eh, sayi, tc, iban, vergi, sgk, tutar, gunler
    kim: str = OGRENCI
    zorunlu: bool = True
    not_: str | None = None     # alanın yanında yazan açıklama
    kase_istisnasi: bool = False


_O, _Y, _I = "Öğrencinin", "Staj yapılan yerin", "İşveren veya yetkilinin"

_EK1_ALANLARI = (
    FormAlani("tc_kimlik_no", "T.C. kimlik no", _O, "tc"),
    FormAlani("uyruk", "Uyruğu", _O, zorunlu=False,
              not_="T.C. kimlik numaranız 99 ile başlıyorsa (yabancı uyruklu) yazın; değilse boş bırakın."),
    FormAlani("ad_soyad", "Adı soyadı", _O, kim=HESAP),
    FormAlani("dogum_tarihi", "Doğum tarihi", _O, "tarih"),
    FormAlani("ogrenci_no", "Öğrenci numarası", _O, kim=HESAP),
    FormAlani("onceki_stajlar", "Daha önce kabul edilen staj gün sayıları ve türleri", _O, zorunlu=False,
              not_="İkinci stajınızda zorunlu (ör. \"Yaz stajı 1, 20 iş günü\"); ilk stajınızda boş bırakın."),
    FormAlani("eposta", "E-posta adresi", _O, "eposta", kim=HESAP),
    FormAlani("telefon", "Telefon no", _O, "cep", not_="Cep telefonun (5 ile başlayan 10 hane)."),
    FormAlani("bolum", "Bölümü", _O, kim=SISTEM),
    FormAlani("isyeri_adi", "Adı", _Y),
    FormAlani("faaliyet_alani", "Faaliyet alanı", _Y),
    FormAlani("isyeri_telefon", "Telefon no", _Y, "telefon", zorunlu=False, not_=KASE_NOTU, kase_istisnasi=True),
    FormAlani("faks", "Faks no", _Y, "telefon", zorunlu=False, not_="Faks yoksa boş bırakın."),
    FormAlani("isyeri_eposta", "E-posta adresi", _Y, "eposta", zorunlu=False, not_=KASE_NOTU, kase_istisnasi=True),
    FormAlani("calisan_sayisi", "Çalışan sayısı", _Y, "sayi"),
    FormAlani("muhendis_sayisi", "Mühendis sayısı", _Y, "sayi"),
    FormAlani("muhendis_alani", "Mühendislerin alanı", _Y,
              not_="Ör. \"Bilgisayar\" ya da \"2 bilgisayar, 1 elektrik\"."),
    FormAlani("yurt_disi", "Yurt dışı stajı mı?", _Y, "eh"),
    FormAlani("staj_baslama", "Staj başlama tarihi", _Y, "tarih", kim=SISTEM),
    FormAlani("staj_bitis", "Staj bitiş tarihi", _Y, "tarih", kim=SISTEM),
    FormAlani("staj_turu_gun_sayisi", "Yapacağı staj türü ve gün sayısı", _Y, kim=SISTEM),
    FormAlani("cumartesi", "Cumartesi günü çalışılıyor mu?", _Y, "eh", kim=SISTEM),
    FormAlani("ucret_aliyor_mu", "Ücret alıyor mu?", _Y, "eh",
              not_="\"Evet\" ise EK-2'yi de doldurman gerekir."),
    FormAlani("yetkili_ad", "Adı soyadı", _I, not_="Unvanıyla yazabilirsiniz (ör. \"Dr. Ayşe Örnek\")."),
    FormAlani("yetkili_unvan", "Görev unvanı", _I),
    FormAlani("yetkili_eposta", "E-posta adresi", _I, "eposta", zorunlu=False, not_=KASE_NOTU, kase_istisnasi=True),
    FormAlani("yetkili_telefon", "Telefon no", _I, "telefon", zorunlu=False, not_=KASE_NOTU, kase_istisnasi=True),
)

_EK1A_ALANLARI = _EK1_ALANLARI + (
    FormAlani("staj_gunleri", "Dönem içinde staj yapılacak günler", "Staj günleri", "gunler"),
)

_OB, _IB = "Öğrenciye ait bilgiler", "İşletme ve zorunlu staja ait bilgiler"
_EK2_ALANLARI = (
    FormAlani("ad_soyad", "Adı soyadı", _OB, kim=HESAP),
    FormAlani("tc_kimlik_no", "T.C. kimlik no", _OB, "tc", kim=EK1),
    FormAlani("dogum_tarihi", "Doğum tarihi", _OB, "tarih", kim=EK1),
    FormAlani("ogrenci_no", "Öğrenci no", _OB, kim=HESAP),
    FormAlani("bolum", "Bölüm", _OB, kim=SISTEM),
    FormAlani("telefon", "Telefon", _OB, "cep", kim=EK1),
    FormAlani("eposta", "E-posta", _OB, "eposta", kim=HESAP),
    FormAlani("vergi_no", "İşletme/firma vergi no", _IB, "vergi"),
    FormAlani("sgk_no", "İşletme/firma SGK no", _IB, "sgk", not_="26 haneli işyeri sicil numarası."),
    FormAlani("vergi_dairesi", "Vergi dairesi", _IB),
    FormAlani("firma_adi", "İşletme/firma adı", _IB, kim=EK1),
    FormAlani("calisan_sayisi", "Firmada çalışan personel sayısı", _IB, "sayi", kim=EK1),
    FormAlani("firma_telefon", "Firma telefonu", _IB, "telefon"),
    FormAlani("firma_faks", "Firma faksı", _IB, "telefon", zorunlu=False, not_="Faks yoksa boş bırakın."),
    FormAlani("firma_adresi", "Firma adresi", _IB),
    FormAlani("banka_sube", "Firma banka/şubesi adı", _IB, zorunlu=False,
              not_="İşletme devlet katkısı istiyorsa zorunlu."),
    FormAlani("iban", "Firma banka IBAN no", _IB, "iban", zorunlu=False,
              not_="İşletme devlet katkısı istiyorsa zorunlu. TR ile başlayan 26 karakter."),
    FormAlani("ucret", "Stajyere ödenecek ücret (TL)", _IB, "tutar", not_="Aylık net tutar, rakamla."),
    FormAlani("staj_baslama", "Staj başlama tarihi", _IB, "tarih", kim=SISTEM),
    FormAlani("staj_bitis", "Staj bitiş tarihi", _IB, "tarih", kim=SISTEM),
    FormAlani("gun_sayisi", "Toplam staj gün sayısı", _IB, kim=SISTEM),
)

FORMLAR: dict[str, tuple[FormAlani, ...]] = {"EK-1": _EK1_ALANLARI, "EK-1A": _EK1A_ALANLARI, "EK-2": _EK2_ALANLARI}
FORM_ADLARI = {"EK-1": "Zorunlu Staj Kabul Formu (Yaz stajı)", "EK-1A": "Zorunlu Staj Kabul Formu (Dönem içi)",
               "EK-2": "Staj Ücretlerine İşsizlik Fonu Katkısı Öğrenci ve İşveren Bilgi Formu"}
# Formda tek hücrede yazan bilgi: "3 (Bilgisayar)"
BIRLESIK = {"muhendis_sayisi_alani": ("muhendis_sayisi", "muhendis_alani")}


def alanlar(tur: str) -> tuple[FormAlani, ...]:
    return FORMLAR[tur]


def ogrenci_alanlari(tur: str) -> set[str]:
    return {a.anahtar for a in FORMLAR[tur] if a.kim == OGRENCI}


# --- biçim denetimi ----------------------------------------------------------------


def _tarih(deger: str) -> date | None:
    try:
        return date.fromisoformat(deger)
    except ValueError:
        return None


def _bicim_sorunu(a: FormAlani, deger: str, tum: dict, bugun: date) -> str | None:
    """Dolu bir alanın biçim sorunu (yoksa None). Mesajlar öğrenciye gösterilir."""
    if len(deger) > EN_UZUN:
        return f"En çok {EN_UZUN} karakter yazabilirsiniz."
    if a.tur == "tc":
        return None if tc_gecerli(deger) else "Geçerli bir T.C. kimlik numarası değil (11 hane, son iki hane tutmalı)."
    if a.tur == "tarih":
        gun = _tarih(deger)
        if gun is None:
            return "Geçerli bir tarih seçin."
        if a.anahtar == "dogum_tarihi" and not date(1900, 1, 1) < gun < bugun:
            return "Doğum tarihi bugünden önce olmalı."
        return None
    if a.tur == "cep":
        return None if cep_telefonu_mu(deger) else "Cep telefonu 5 ile başlayan 10 hane olmalı (ör. 0532 000 00 00)."
    if a.tur == "telefon":
        if any(telefon_gecerli(n) for n in numaralar(deger)):
            return None
        firma = (tum.get("isyeri_telefon") or "").strip()
        if a.anahtar == "yetkili_telefon" and dahili_mi(deger) and firma and telefon_gecerli(firma):
            return None
        return ("Telefon 10 hane olmalı (ör. 0266 000 00 00) ya da 444 ile başlamalı; dahili numara "
                "yalnızca yetkilide ve firma telefonu yazılıysa olur.")
    if a.tur == "eposta":
        return None if eposta_gecerli(deger) else "Geçerli bir e-posta adresi değil (ör. ad@firma.com.tr)."
    if a.tur == "eh":
        return None if deger in ("E", "H") else "Evet ya da Hayır seçin."
    if a.tur == "sayi":
        if a.anahtar == "muhendis_sayisi" and re.fullmatch(r"0+", deger):
            return "İşyerinde mühendis yok. Staj yapılacak yerde en az bir bilgisayar ya da yazılım mühendisi bulunmalı."
        return None if re.fullmatch(r"\d{1,6}", deger) and int(deger) > 0 else "Sıfırdan büyük bir sayı yazın."
    if a.tur == "vergi":
        return None if vergi_no_gecerli(deger) else "Geçerli bir vergi numarası değil (10 hane)."
    if a.tur == "sgk":
        return None if sgk_no_gecerli(deger) else "SGK işyeri sicil numarası 26 hane olmalı."
    if a.tur == "iban":
        return None if iban_gecerli(deger) else "Geçerli bir IBAN değil (TR ile başlayan 26 karakter)."
    if a.tur == "tutar":
        tutar = tutar_coz(deger)
        return None if tutar is not None and tutar > 0 else "Ücreti rakamla yaz (ör. 17002,50)."
    if a.tur == "gunler":
        gunler = [g.strip() for g in deger.split(",") if g.strip()]
        if any(g not in GUNLER for g in gunler):
            return "Günleri listeden seçin."
        return None if len(gunler) >= 3 else "Haftada en az 3 gün seçmelisiniz."
    # metin
    if a.anahtar == "ad_soyad" and not ad_soyad_gecerli(deger):
        return "Hesabınızdaki ad soyad biçime uymuyor (yalnızca harf, en az iki sözcük). Komisyona başvurun."
    if a.anahtar == "ogrenci_no":
        sorun = ogrenci_no_sorunu(deger, bugun.year)
        return f"Hesabınızdaki öğrenci numarası {sorun}. Komisyona başvurun." if sorun else None
    if a.anahtar == "yetkili_ad" and not yetkili_adi_gecerli(deger):
        return "Yalnızca harf yazın; en az ad ve soyad (unvan ve \"H.\" gibi baş harf olabilir)."
    if a.anahtar == "muhendis_alani" and not re.search(r"[^\W\d_]{3}", deger):
        return "Mühendislerin alanını yaz (ör. Bilgisayar)."
    return None


def denetle(tur: str, degerler: dict, *, bugun: date, kacinci_staj: int = 1) -> dict[str, str]:
    """Bütün alanları denetler: {alan: sorun}. Boş sözlük: form indirilebilir.

    degerler: basılacak bütün bilgiler (girilen + hesap + sistem), ISO tarihli ham hâli."""
    hatalar: dict[str, str] = {}
    for a in FORMLAR[tur]:
        deger = str(degerler.get(a.anahtar) or "").strip()
        if not deger:
            gerekli = a.zorunlu
            if a.anahtar == "onceki_stajlar" and kacinci_staj >= 2:
                gerekli = True
            if a.anahtar == "uyruk" and str(degerler.get("tc_kimlik_no") or "").strip().startswith("99"):
                gerekli = True
            if gerekli:
                hatalar[a.anahtar] = ("Bu bilgi hesabınızda yok. Komisyona başvurun." if a.kim == HESAP
                                      else "EK-1'de doldurun." if a.kim == EK1 else "Bu alanı doldurun.")
            continue
        sorun = _bicim_sorunu(a, deger, degerler, bugun)
        if sorun:
            hatalar[a.anahtar] = ("EK-1'deki bilgi: " + sorun) if a.kim == EK1 else sorun
    return hatalar
