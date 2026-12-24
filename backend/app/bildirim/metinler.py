"""Bütün mesaj metinleri (19 Aralık 2026'da kullanıcı onayladı; 24 Aralık'ta resmî "siz" diline çevrildi).

Kural: mesajda öğrencinin adı ve öğrencinin ekranda gördüğü sorun yazısı olur; o yazı okunan değer
içeriyorsa yerine aşağıdaki değersiz sorun yazısı (SORUN_YAZILARI) gelir. TC kimlik no, IBAN, telefon ve belgeden okunan değerler hiçbir mesajda olmaz. Hocanın
düzeltme ve ret gerekçesi, hocanın kendi yazdığı metin olduğu için mesaja girer.
Metin Telegram'da ve e-postada aynıdır; e-postada ayrıca konu var.
"""

from datetime import date, timedelta

from app.tarih import AY_ADLARI
from app.yapilandirma import yapilandirma

MADDE = "•"
BOLUM_ADI = "Balıkesir Üniversitesi Bilgisayar Mühendisliği Bölümü"
KISA_BOLUM_ADI = "Balıkesir Üniversitesi Bilgisayar Mühendisliği"      # giriş kodu e-postası
ISTEMEDIYSENIZ = "Bu isteği siz yapmadıysanız bu e-postayı dikkate almayın."
EKSIK_BASLIGI = "Başvurunuzda şunlar henüz tamam değil:"

# Sayının okunuşunun son sözcüğüne göre ekler: (yönelme, bulunma). "2027'ye", "2027'de"
_BIRLER = {1: ("e", "de"), 2: ("ye", "de"), 3: ("e", "te"), 4: ("e", "te"), 5: ("e", "te"),
           6: ("ya", "da"), 7: ("ye", "de"), 8: ("e", "de"), 9: ("a", "da")}
_ONLAR = {1: ("a", "da"), 2: ("ye", "de"), 3: ("a", "da"), 4: ("a", "ta"), 5: ("ye", "de"),
          6: ("a", "ta"), 7: ("e", "te"), 8: ("e", "de"), 9: ("a", "da")}
_YUZ_BIN = ("e", "de")          # "yüz", "bin" ile biten sayılar


def _ekler(sayi: int) -> tuple[str, str]:
    if sayi % 10:
        return _BIRLER[sayi % 10]
    if sayi % 100:
        return _ONLAR[(sayi // 10) % 10]
    return _YUZ_BIN


def tarih_yaz(gun: date) -> str:
    """5 Temmuz 2027"""
    return f"{gun.day} {AY_ADLARI[gun.month - 1]} {gun.year}"


def tarihe(gun: date) -> str:
    """2 Ekim 2027'ye"""
    return f"{tarih_yaz(gun)}'{_ekler(gun.year)[0]}"


def tarihte(gun: date) -> str:
    """5 Temmuz 2027'de"""
    return f"{tarih_yaz(gun)}'{_ekler(gun.year)[1]}"


def aralik_yaz(baslangic: date, bitis: date) -> str:
    """5 Temmuz – 2 Ağustos 2027 (yıl aynıysa bir kez yazılır)"""
    if baslangic.year == bitis.year:
        return f"{baslangic.day} {AY_ADLARI[baslangic.month - 1]} – {tarih_yaz(bitis)}"
    return f"{tarih_yaz(baslangic)} – {tarih_yaz(bitis)}"


def _selam(ad: str | None) -> str:
    return f"Sayın {ad}," if ad else "Merhaba,"


def adres(yol: str = "/basvurum") -> str:
    return yapilandirma().site_adresi.rstrip("/") + yol


def _liste(satirlar: list[str]) -> str:
    return "\n".join(f"{MADDE} {s}" for s in satirlar)


def _sure_metni(sure: timedelta) -> str:
    dakika = int(sure.total_seconds() // 60)
    if dakika and dakika % 60 == 0:
        return f"{dakika // 60} saat"
    return f"{dakika} dakika"


# --- giriş -----------------------------------------------------------------------


def giris_kodu(kod: str, gecerlilik: timedelta) -> tuple[str, str]:
    # Sade, elle yazılmış gibi: bağlantı, büyük harfli uyarı ve gereksiz noktalama yok (kimlik avı
    # e-postalarından ayırt edilsin, okulun posta sunucusu iletiyi atmasın diye).
    return ("Staj sistemi giriş kodunuz",
            f"Giriş kodunuz: {kod}\n\n"
            f"Kod {_sure_metni(gecerlilik)} geçerlidir ve bir kez kullanılır. Bu kodu siz istemediyseniz "
            f"bu e-postayı dikkate almayın.\n\n"
            f"{KISA_BOLUM_ADI}")


# --- değersiz sorun yazıları ---------------------------------------------------------
# Ekrandaki yazı belgeden okunan bir değer içeriyorsa mesajda bunlar kullanılır: kuralı değil, sorunu
# söyler. Anahtar kontrol numarasıdır; {alanlar} yerine sorunlu alanların adları (değerleri değil) gelir.
# Kontrol listesindeki her maddenin burada bir yazısı olmalı (test_eksik_satirlari denetler).
SORUN_YAZILARI: dict[int, str] = {
    1: "Formun sürümü geçerli değil ya da başlık kutusu değiştirilmiş.",
    2: "Yüklediğiniz form staj türüne uygun değil.",
    3: "Yüklediğiniz belge okunamadı.",
    4: "EK-1'de boş alanlar var: {alanlar}.",
    5: "EK-1'deki T.C. kimlik numarası geçerli değil.",
    6: "EK-1'deki ad soyad ya da öğrenci numarası hesabınızdakiyle uyuşmuyor.",
    7: "EK-1'deki doğum tarihi geçerli değil.",
    8: "EK-1'de telefon ya da e-posta biçimi yanlış: {alanlar}.",
    9: "EK-1'de önceki staj bilginiz yazılmamış.",
    10: "EK-1'deki işyerinin faaliyet alanı uygun görünmüyor.",
    11: "EK-1'e göre işyerinde mühendis yok.",
    12: "EK-1'deki mühendisin alanı uygun görünmüyor.",
    13: "EK-1'deki yurt dışı sorusunun cevabı anlaşılmıyor.",
    14: "EK-1'deki staj tarihleri ya da cumartesi cevabı, seçtiğiniz staj günleriyle uyuşmuyor.",
    15: "Stajınızın başlangıç günü uygun değil.",
    16: "EK-1'deki gün sayısı yanlış ya da yazılmamış.",
    17: "EK-1'deki bitiş tarihi, başlama tarihi ve gün sayısıyla uyuşmuyor.",
    18: "Başvuru dönemi şu anda açık değil.",
    19: "Stajınız, bahar bütünlemesi bitmeden başlıyor.",
    20: "Stajınız, güz dersleri başladıktan sonra bitiyor.",
    21: "EK-1A'da haftalık staj günleri yetersiz.",
    22: "EK-1A'da işaretli günler, tarihler ve cumartesi cevabı birbiriyle uyuşmuyor.",
    23: "Bu staj, diğer stajınızla aynı tarihlere denk geliyor.",
    24: "EK-1'de işyeri imzası ya da kaşesi eksik ya da ıslak değil.",
    25: "EK-1'de sizin imzanız ya da onay tarihiniz eksik ya da imzanız ıslak değil.",
    26: "EK-1'de ücret sorusu cevaplanmamış.",
    27: "EK-2 ücret formu yüklenmedi.",
    28: "EK-2'de boş alanlar var: {alanlar}.",
    29: "EK-2'de imza ya da kaşe eksik.",
    30: "EK-2'deki bazı bilgiler EK-1 ile uyuşmuyor: {alanlar}.",
    31: "EK-2'deki ücret alt sınırın altında ya da anlaşılamadı.",
    32: "EK-2'de geçerli olmayan bilgi var: {alanlar}.",
    33: "EK-3'teki onay kutusu işaretlenmedi.",
    34: "Sicil fişindeki bilgiler EK-1 ile uyuşmuyor.",
    35: "Sicil fişinde değerlendirme notları eksik.",
    36: "Sicil fişinde amirin adı, unvanı, kaşesi ya da imzası eksik.",
    37: "Sicil fişinde fotoğraf ya da öğrenci işleri mührü eksik.",
    38: "Staj defterinde bazı staj günlerinin sayfası eksik.",
    39: "Staj defterinin bazı sayfalarında işyeri imzası ya da kaşesi eksik.",
    40: "Defterin son sayfasında vlog bağlantısı ya da karekod eksik.",
    41: "Vlog çok kısa ya da bazı staj günlerinden bölüm içermiyor.",
    42: "Banka dekontu yüklenmedi.",
    43: "Staj defteri ya da sicil fişi süresinde teslim edilmedi.",
    44: "EK-1'deki öğrenci numarası geçerli değil.",
    45: "EK-1'deki ad soyad eksik ya da hatalı yazılmış.",
    46: "EK-1'de uyruğunuz yazılmamış.",
    47: "EK-1'deki telefonunuz geçerli bir cep telefonu numarası değil.",
    48: "EK-1'de firma ya da yetkili telefonu eksik ya da yanlış yazılmış: {alanlar}.",
    49: "EK-1'de firma ya da yetkili e-postası eksik ya da yanlış yazılmış: {alanlar}.",
    50: "EK-1'deki çalışan sayısı geçerli değil.",
    51: "EK-1'de mühendis sayısı ya da mühendislerin alanı eksik ya da geçerli değil.",
    52: "EK-1'de bazı evet-hayır sorularının cevabı anlaşılmıyor: {alanlar}.",
    53: "EK-1'deki yetkili adı hatalı yazılmış.",
    54: "EK-1'deki onay tarihi geçerli değil ya da form staj başlangıcından yeterince önce yüklenmemiş.",
    55: "EK-1'deki \"Yapacağı Staj Türü ve Gün Sayısı\" alanında gün sayısı yanlış ya da yazılmamış.",
    56: "Yüklediğiniz formda yazanlar sistemde girdiğiniz bilgilerle tutmuyor: {alanlar}.",
    57: "Yüklediğiniz formda elle değiştirilmiş ya da üstü çizilmiş alan var: {alanlar}.",
    58: "Yüklediğiniz form güncel değil ya da bu başvuruya ait değil; formu yeniden indirip imzalatmanız gerekiyor.",
}


def degersiz_sorun(no: int, alanlar: list[str]) -> str:
    """alanlar: sorunlu alanların ekrandaki adları."""
    yazi = SORUN_YAZILARI[no]
    if not alanlar:
        return yazi.replace(": {alanlar}", "")
    return yazi.format(alanlar=", ".join(alanlar))


# --- eksikler ---------------------------------------------------------------------


def eksik(ad: str | None, satirlar: list[str], hatirlatma_no: int = 0, en_cok: int = 3) -> tuple[str, str]:
    """hatirlatma_no 0: ilk mesaj (öğrenci eksikle çıktı); 1..en_cok: hatırlatma."""
    konu = "Staj başvurunuzda eksik var"
    if hatirlatma_no:
        konu = f"Hatırlatma ({hatirlatma_no}/{en_cok}): {konu}"
    return konu, (f"{_selam(ad)}\n\n{EKSIK_BASLIGI}\n{_liste(satirlar)}\n\n"
                  f"Eksikleri tamamlayıp başvurunuzu gönderiniz: {adres()}")


STAJ_SONU_BASLIGI = "Staj sonu belgelerinde şunlar henüz tamam değil:"


def staj_sonu_eksik(ad: str | None, satirlar: list[str], hatirlatma_no: int = 0, en_cok: int = 3) -> tuple[str, str]:
    """Yüklenen defterde sorun var. Eksik mesajıyla aynı düzen: ilk mesaj, sonra hatırlatmalar."""
    konu = "Staj sonu belgelerinde eksik var"
    if hatirlatma_no:
        konu = f"Hatırlatma ({hatirlatma_no}/{en_cok}): {konu}"
    return konu, (f"{_selam(ad)}\n\n{STAJ_SONU_BASLIGI}\n{_liste(satirlar)}\n\n"
                  f"Eksikleri \"Staj sonu\" sayfasından tamamlayınız: {adres()}")


def panel_staj_sonu(ad: str | None, satirlar: list[str]) -> tuple[str, str]:
    return ("Staj sonu için yeni bir şart var",
            f"{_selam(ad)}\n\nKomisyon staj şartlarını değiştirdi ve stajınız \"Belgeler bekleniyor\" durumuna döndü."
            f"\n\n{STAJ_SONU_BASLIGI}\n{_liste(satirlar)}\n\nEksikleri \"Staj sonu\" sayfasından tamamlayınız: {adres()}")


def panel_eksik(ad: str | None, satirlar: list[str]) -> tuple[str, str]:
    return ("Staj başvurunuzda yeni bir şart var",
            f"{_selam(ad)}\n\nKomisyon staj şartlarını değiştirdi ve başvurunuz \"Eksik var\" durumuna döndü.\n\n"
            f"{EKSIK_BASLIGI}\n{_liste(satirlar)}\n\nEksikleri tamamlayıp başvurunuzu gönderiniz: {adres()}")


# --- hocanın kararı ----------------------------------------------------------------


def karar_onay(ad: str | None, donem_adi: str, baslangic: date, bitis: date) -> tuple[str, str]:
    return ("Staj başvurunuz onaylandı",
            f"{_selam(ad)}\n\n{donem_adi} başvurunuzu ({aralik_yaz(baslangic, bitis)}) staj komisyonu onayladı. "
            f"Sıradaki adım: SGK girişiniz staj bürosu tarafından yapılacaktır. Islak imzalı EK-1'in aslını "
            f"komisyona elden teslim ediniz.\n\n{adres()}")


def defter_duzeltme(ad: str | None, notu: str) -> tuple[str, str]:
    return ("Staj defterinizde düzeltme istendi",
            f"{_selam(ad)}\n\nStaj komisyonu staj defterinizde düzeltme istedi. Komisyonun notu: \"{notu}\"\n\n"
            f"Düzeltilmiş defteri yeniden yükleyiniz: {adres('/basvurum/staj-sonu')}")


def staj_basarili(ad: str | None, kabul_gun: int, notu: str | None) -> tuple[str, str]:
    ek = f" Komisyonun notu: \"{notu}\"" if notu else ""
    return ("Stajınız başarıyla tamamlandı",
            f"{_selam(ad)}\n\nStaj komisyonu stajınızı değerlendirdi ve {kabul_gun} iş günü olarak kabul etti.{ek} "
            f"Sonuç danışmanınıza iletildi; OBS'ye danışmanınız işleyecektir.\n\n{adres('/basvurum/staj-sonu')}")


def staj_basarisiz(ad: str | None, notu: str) -> tuple[str, str]:
    return ("Stajınız kabul edilmedi",
            f"{_selam(ad)}\n\nStaj komisyonu stajınızı değerlendirdi ve kabul etmedi. Komisyonun notu: \"{notu}\"\n\n"
            f"{adres('/basvurum/staj-sonu')}")


def karar_duzeltme(ad: str | None, notu: str) -> tuple[str, str]:
    return ("Staj başvurunuzda düzeltme istendi",
            f"{_selam(ad)}\n\nStaj komisyonu başvurunuzda düzeltme istedi. Komisyonun notu: \"{notu}\"\n\n"
            f"Düzeltip yeniden gönderiniz: {adres()}")


def karar_ret(ad: str | None, notu: str) -> tuple[str, str]:
    return ("Staj başvurunuz reddedildi",
            f"{_selam(ad)}\n\nStaj komisyonu başvurunuzu reddetti. Komisyonun notu: \"{notu}\"\n\n"
            f"Sorunuz varsa komisyona yazınız: {yapilandirma().komisyon_eposta}")


# --- takvim hatırlatmaları ------------------------------------------------------------


def hatirlatma_onay(ad: str | None, baslangic: date) -> tuple[str, str]:
    return ("Staj başvurunuz henüz onaylanmadı",
            f"{_selam(ad)}\n\nStajınız {tarihte(baslangic)} başlıyor ancak başvurunuz henüz onaylanmadı. "
            f"Komisyona yazınız: {yapilandirma().komisyon_eposta}")


def hatirlatma_dilekce(ad: str | None, baslangic: date, en_az_gun: int) -> tuple[str, str]:
    return ("Staj tarihiniz değişirse dilekçe veriniz",
            f"{_selam(ad)}\n\nStaj tarihleriniz değişirse ya da stajdan vazgeçerseniz bunu en az {en_az_gun} gün önce "
            f"dilekçeyle fakülteye bildirmeniz gerekir. Stajınız {tarihte(baslangic)} başlıyor.")


def hatirlatma_sgk(ad: str | None, baslangic: date) -> tuple[str, str]:
    return ("SGK kaydınızı kontrol ediniz",
            f"{_selam(ad)}\n\nStajınız {tarihte(baslangic)} başlıyor. "
            f"SGK kaydınızın yapıldığını e-Devlet'ten kontrol ediniz.")


def _birlestir(parcalar: list[str]) -> str:
    if len(parcalar) == 1:
        return parcalar[0]
    return ", ".join(parcalar[:-1]) + " ve " + parcalar[-1]


def hatirlatma_teslim(ad: str | None, bitis: date, son_teslim: date, defter: bool, vlog: bool, sicil: bool,
                      dekont: bool = False, kalan_gun: int | None = None) -> tuple[str, str] | None:
    """Bitiş günü (kalan_gun None) ve son teslimden önce (kalan_gun dolu) gider. Yalnızca
    öğrencinin henüz teslim etmedikleri yazılır; hepsi geldiyse ya da kapalıysa mesaj yok (None). Sicil fişini öğrenci kapalı zarfla elden verir."""
    parcalar = [p for p, acik in (("staj defterinizi", defter), ("vlog bağlantınızı", vlog), ("sicil fişinizi", sicil),
                                   ("banka dekontunuzu", dekont))
                if acik]
    if not parcalar:
        return None
    ilk = f"Teslime {kalan_gun} gün kaldı." if kalan_gun is not None else f"Stajınız bugün, {tarihte(bitis)} bitiyor."
    metin = f"{_selam(ad)}\n\n{ilk} {_birlestir(parcalar).capitalize()} {tarihe(son_teslim)} kadar teslim ediniz."
    if sicil:
        metin += " Sicil fişinizi kapalı zarfla komisyona elden teslim ediniz."
    konu = "Staj belgelerinizi teslim ediniz" if kalan_gun is None else f"Teslime {kalan_gun} gün kaldı"
    return konu, metin + f"\n\n{adres()}"


# --- Büro ve deneme -------------------------------------------------------------------------------------


def sgk_listesi(ad: str | None, son_gun: date, ogrenciler: list[tuple[str, str, date]]) -> tuple[str, str]:
    """Staj bürosuna: SGK listesinin son günü yaklaşan, SGK girişi işaretlenmemiş öğrenciler.
    Yalnızca ad soyad, öğrenci numarası ve başlangıç günü yazılır (T.C. kimlik no yazılmaz)."""
    satirlar = "\n".join(f"- {o_ad} ({no}), staj başlangıcı {tarih_yaz(bas)}" for o_ad, no, bas in ogrenciler)
    metin = (f"{_selam(ad)}\n\nAşağıdaki {len(ogrenciler)} öğrencinin SGK listesi için son gün "
             f"{tarih_yaz(son_gun)}. SGK girişlerini yaptıktan sonra sistemde işaretleyiniz.\n\n{satirlar}\n\n"
             f"{adres('/hoca/toplu-islem')}")
    return f"SGK listesi son günü: {tarih_yaz(son_gun)}", metin


def deneme_epostasi(ad: str | None) -> tuple[str, str]:
    """Yönetim panelindeki "Test e-postası gönder" düğmesi ve app.eposta_deneme. Giriş kodu e-postasıyla
    aynı biçimde: sade, bağlantısız."""
    return ("Staj Yönetim Sistemi deneme e-postası",
            f"{_selam(ad)}\n\n"
            "Bu e-posta, Staj Yönetim Sistemi'nin e-posta ayarlarını denemek için gönderildi. "
            "Bu e-postayı aldıysanız ayarlar çalışıyor.\n\n"
            f"{ISTEMEDIYSENIZ}\n\n"
            f"{BOLUM_ADI}")


# --- Soru-cevap (hoca_kararlari 10. bölüm) ---------------------------------------------------------------

SORU_NEDENLERI = {
    "yz_cevabi": "Yapay zekâ kaynaklardan bir cevap verdi ve öğrenciye gösterdi. Cevabı onaylayınız ya da değiştiriniz.",
    "emin_degil": "Yapay zekâ kaynaklarda kesin bir cevap bulamadı; soru cevabınızı bekliyor.",
    "gecersiz_kaynak": "Yapay zekâ cevabının kaynağını gösteremedi; soru cevabınızı bekliyor.",
    "servis_hatasi": "Yapay zekâ şu an cevap veremedi; soru cevabınızı bekliyor.",
    "ogrenci_iletti": "Öğrenci gösterilen cevaptan tatmin olmadı ve soruyu komisyona iletti.",
}


def soru_komisyona(ad: str | None, soru: str, neden: str, yz_cevabi: str | None) -> tuple[str, str]:
    """Komisyon üyesine giden bildirim. Soranın kimliği yazılmaz."""
    konu = "Yeni öğrenci sorusu" if neden != "ogrenci_iletti" else "Öğrenci soruyu komisyona iletti"
    metin = (f"{_selam(ad)}\n\n{SORU_NEDENLERI.get(neden, SORU_NEDENLERI['emin_degil'])}\n\n"
             f"Soru: {soru}\n")
    if yz_cevabi:
        metin += f"\nYapay zekâ cevabı: {yz_cevabi}\n"
    return konu, metin + f"\n{adres('/hoca/sorular')}"


def soru_cevaplandi(ad: str | None, soru: str, cevap: str) -> tuple[str, str]:
    """Soran öğrenciye giden bildirim: komisyon cevabı onayladı ya da yazdı."""
    return ("Sorunuz komisyon tarafından cevaplandı",
            f"{_selam(ad)}\n\nSorduğunuz soruyu staj komisyonu cevapladı.\n\nSoru: {soru}\n\nCevap: {cevap}\n\n"
            f"{adres('/soru-sor')}")
