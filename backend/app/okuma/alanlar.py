"""Her belge türünde okunacak alanlar ve işaretler (imza, kaşe).

Bu liste okuma sağlayıcısına gönderilir. Açıklamalar formdaki etiketleri anlatır;
hiçbir zaman beklenen değeri içermez.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Alan:
    anahtar: str
    aciklama: str
    # Karşılaştırmada biçim farkını tanımak için: metin, tarih, telefon, iban, tutar, bolum.
    # İşaretlerde "kase": kaşe de aranır, kaşede okunan metin ayrıca istenir.
    tur: str = "metin"


@dataclass(frozen=True)
class BelgeTanimi:
    belge: str
    baslik: str
    alanlar: tuple[Alan, ...]
    isaretler: tuple[Alan, ...]


_UST_BILGI = (
    Alan("dokuman_no", "Sağ üstteki tabloda 'Doküman No' değeri"),
    Alan("revizyon_no", "Sağ üstteki tabloda 'Revizyon No' değeri"),
    Alan("revizyon_tarihi", "Sağ üstteki tabloda 'Revizyon Tarihi' değeri", "tarih"),
)

EK1 = BelgeTanimi(
    belge="EK-1",
    baslik="Zorunlu Staj Kabul Formu (Yaz stajı)",
    alanlar=_UST_BILGI + (
        # ÖĞRENCİNİN
        Alan("tc_kimlik_no", "'T.C. Kimlik No / Uyruğu' satırındaki kimlik numarası; uyruk yazısı hariç"),
        Alan("ad_soyad", "Öğrencinin 'Adı Soyadı'"),
        Alan("dogum_tarihi", "Öğrencinin 'Doğum Tarihi (Gün-Ay-Yıl)'", "tarih"),
        Alan("ogrenci_no", "'Öğrenci Numarası'"),
        Alan("onceki_stajlar", "'Daha Önce kabul edilen Staj Gün Sayıları ve Türleri' kutusu"),
        Alan("eposta", "'E-Posta Adresi / Telefon No' satırındaki e-posta adresi"),
        Alan("telefon", "'E-Posta Adresi / Telefon No' satırındaki telefon numarası", "telefon"),
        Alan("bolum", "Formun giriş metninde öğrencinin öğrenim gördüğü bölümün adı (ör. '... Mühendisliği Bölümünde' ifadesindeki ilk kelime)", "bolum"),
        # STAJ YAPILAN YERİN
        Alan("isyeri_adi", "'Staj Yapılan Yerin' bölümünde 'Adı'"),
        Alan("faaliyet_alani", "'Faaliyet Alanı'"),
        Alan("isyeri_telefon", "Staj yapılan yerin 'Telefon No'", "telefon"),
        Alan("faks", "'Faks No'", "telefon"),
        Alan("isyeri_eposta", "Staj yapılan yerin 'E-Posta Adresi'"),
        Alan("calisan_sayisi", "'Çalışan Sayısı'"),
        Alan("muhendis_sayisi_alani", "'Mühendis Sayısı (Alan belirtilmesi)'; yazıldığı gibi"),
        Alan("yurt_disi", "'Yurtdışı Stajımı? (E/H)' cevabı"),
        Alan("staj_baslama", "'Staj Başlama Tarihi'", "tarih"),
        Alan("staj_bitis", "'Staj Bitiş Tarihi'", "tarih"),
        Alan("staj_turu_gun_sayisi", "'Yapacağı Staj Türü ve Gün Sayısı'; yazıldığı gibi"),
        Alan("cumartesi", "'Cumartesi günü Çalışılıyor mu? (E/H)' cevabı"),
        Alan("ucret_aliyor_mu", "'Ücret Alıyor mu? (E/H)' cevabı"),
        # İŞVEREN VEYA YETKİLİNİN
        Alan("yetkili_ad", "'İşveren veya Yetkilinin' bölümünde 'Adı Soyadı'"),
        Alan("yetkili_unvan", "Yetkilinin 'Görev Unvanı'"),
        Alan("yetkili_eposta", "Yetkilinin 'E-Posta adresi'"),
        Alan("yetkili_telefon", "Yetkilinin 'Telefon No'", "telefon"),
        # ÖĞRENCİNİN ONAYI
        Alan("ogrenci_onay_tarihi", "'Öğrencinin Onayı' bölümündeki 'Tarih'", "tarih"),
    ),
    isaretler=(
        Alan("isyeri_imzasi", "'İmza / Kaşe' kutusunda işyeri yetkilisinin imzası"),
        Alan("isyeri_kasesi", "'İmza / Kaşe' kutusunda işyerinin kaşesi (basılı damga)", "kase"),
        Alan("ogrenci_imzasi", "'Öğrencinin Onayı' bölümünde öğrencinin imzası"),
        Alan("komisyon_onayi", "'Bölüm Staj Komisyon Yetkilisi Onayı' bölümünde imza"),
    ),
)

EK2 = BelgeTanimi(
    belge="EK-2",
    baslik="Staj Ücretlerine İşsizlik Fonu Katkısı Öğrenci ve İşveren Bilgi Formu",
    alanlar=_UST_BILGI + (
        # ÖĞRENCİYE AİT BİLGİLER
        Alan("ad_soyad", "Öğrenci bilgilerinde 'Adı Soyadı'"),
        Alan("tc_kimlik_no", "'T.C. Kimlik No'"),
        Alan("dogum_tarihi", "'Doğum Tarihi (Gün-Ay-Yıl)'", "tarih"),
        Alan("ogrenci_no", "'Öğrenci No'"),
        Alan("bolum", "'Bölüm'", "bolum"),
        Alan("telefon", "'Telefon ve E-posta' satırındaki telefon numarası", "telefon"),
        Alan("eposta", "'Telefon ve E-posta' satırındaki e-posta adresi"),
        # İŞLETME VE ZORUNLU STAJA AİT BİLGİLER
        Alan("vergi_no", "'İşletme/Firma Vergi No'"),
        Alan("sgk_no", "'İşletme/Firma SGK No'"),
        Alan("vergi_dairesi", "'Vergi Dairesi'"),
        Alan("firma_adi", "'İşletme/Firma Adı'"),
        Alan("calisan_sayisi", "'Firmada Çalışan Personel Sayısı'"),
        Alan("firma_telefon", "'Firma Telefon / Fax' satırındaki telefon", "telefon"),
        Alan("firma_faks", "'Firma Telefon / Fax' satırındaki faks", "telefon"),
        Alan("firma_adresi", "'Firma Adres'"),
        Alan("banka_sube", "'Firma Banka/Şubesi Adı'"),
        Alan("iban", "'Firma Banka İban No'", "iban"),
        Alan("ucret", "'Stajyere Ödenecek Ücret'", "tutar"),
        Alan("staj_baslama", "'Staj Başlama Bitiş Tarihi' satırındaki başlangıç tarihi", "tarih"),
        Alan("staj_bitis", "'Staj Başlama Bitiş Tarihi' satırındaki bitiş tarihi", "tarih"),
        Alan("gun_sayisi", "'Toplam Staj Gün Sayısı'"),
    ),
    isaretler=(
        Alan("ucret_talebi_ogrenci_imzasi", "'Staj karşılığında firmadan ücret talep etmekteyim' satırında öğrencinin imzası"),
        Alan("katki_talebi_firma_imza_kase", "'... hak talep etmekteyiz' satırında firma kaşesi ve yetkili imzası", "kase"),
        Alan("alt_ogrenci_imzasi", "Sayfanın altında 'Stajyer Öğrenci Adı Soyadı İmza' kutusunda imza"),
        Alan("alt_firma_imza_kase", "Sayfanın altında 'Firma Kaşe İmza Tarih' kutusunda kaşe ve imza", "kase"),
    ),
)

BELGELER: dict[str, BelgeTanimi] = {b.belge: b for b in (EK1, EK2)}


def kaseler(tanim: BelgeTanimi) -> list[str]:
    """Kaşe aranan işaretlerin anahtarları; bunlarda kaşede okunan metin de istenir."""
    return [a.anahtar for a in tanim.isaretler if a.tur == "kase"]
