"""Her belge türünde okunacak alanlar ve işaretler (imza, kaşe).

Bu liste okuma sağlayıcısına gönderilir. Açıklamalar formdaki etiketleri anlatır;
hiçbir zaman beklenen değeri içermez.
"""

import json
from dataclasses import dataclass, replace
from datetime import date
from functools import lru_cache


@dataclass(frozen=True)
class Alan:
    anahtar: str
    aciklama: str
    # Karşılaştırmada biçim farkını tanımak için: metin, tarih, telefon, iban, tutar, bolum, gunler.
    # İşaretlerde "kase": kaşe de aranır, kaşede okunan metin ayrıca istenir.
    tur: str = "metin"
    # İşaretlerde: ıslak mı, resim olarak yapıştırılmış mı diye ayrıca incelenir (EK-1 madde 19, 20, 22).
    incelenir: bool = False


@dataclass(frozen=True)
class BelgeTanimi:
    belge: str
    baslik: str
    alanlar: tuple[Alan, ...]
    isaretler: tuple[Alan, ...]
    # Modelin karar verdiği sorular ("Modelle karar"): evet / hayir / emin_degil
    degerlendirmeler: tuple[Alan, ...] = ()
    # Bölümlere basılan kaşeler: kaşe var mı, üzerinde telefon ve e-posta yazıyor mu (kaşe istisnası)
    kase_bolumleri: tuple[Alan, ...] = ()
    # EK-1 başlık kutusunun geçerli sürümleri (dönem ayarı "form_surumleri"); sağlayıcıya yalnızca
    # baslik_kutusu_gecerli sorusunun metninde gider. (doküman no, ilk yayın, sayfa, ((rev no, rev tarihi), ...))
    gecerli_surumler: tuple = ()
    # Doğrulama (formlar sistemde doldurulur): sistemde girilen değerler ((anahtar, değer), ...).
    # Doluysa model bu alanları okumaz, belgede yazanla girilen değer aynı mı diye bakar
    # (app.okuma.sema). Başlık kutusu ve öğrencinin elle yazdığı onay tarihi yine okunur.
    beklenen: tuple = ()

    @property
    def dogrulama(self) -> bool:
        return bool(self.beklenen)

    @property
    def okunan_alanlar(self) -> tuple["Alan", ...]:
        if not self.beklenen:
            return self.alanlar
        return tuple(a for a in self.alanlar if a.anahtar in OKUNAN_ALANLAR)

    @property
    def dogrulanan_alanlar(self) -> tuple["Alan", ...]:
        if not self.beklenen:
            return ()
        return tuple(a for a in self.alanlar if a.anahtar not in OKUNAN_ALANLAR)


# Doğrulamada da okunan alanlar: başlık kutusu (formun sürümü) ve öğrencinin elle yazdığı onay tarihi
OKUNAN_ALANLAR = frozenset({"dokuman_no", "ilk_yayin_tarihi", "revizyon_tarihi", "revizyon_no", "sayfa_no",
                            "ogrenci_onay_tarihi"})
# Doğrulamada modelin yine karar verdiği soru; diğer değerlendirmeleri girilen bilgilerden kod verir
DOGRULAMADA_SORULAN = frozenset({"baslik_kutusu_gecerli"})

# Başlık kutusunun beş alanı
_UST_BILGI = (
    Alan("dokuman_no", "Sağ üstteki tabloda 'Doküman No' değeri"),
    Alan("ilk_yayin_tarihi", "Sağ üstteki tabloda 'İlk Yayın Tarihi' değeri", "tarih"),
    Alan("revizyon_tarihi", "Sağ üstteki tabloda 'Revizyon Tarihi' değeri", "tarih"),
    Alan("revizyon_no", "Sağ üstteki tabloda 'Revizyon No' değeri"),
    Alan("sayfa_no", "Sağ üstteki tabloda 'Sayfa No' değeri"),
)

EK1 = BelgeTanimi(
    belge="EK-1",
    baslik="Zorunlu Staj Kabul Formu (Yaz stajı)",
    alanlar=_UST_BILGI + (
        # ÖĞRENCİNİN
        Alan("tc_kimlik_no", "'T.C. Kimlik No / Uyruğu' satırındaki kimlik numarası; uyruk yazısı hariç"),
        Alan("uyruk", "'T.C. Kimlik No / Uyruğu' satırında numaranın yanına yazılan uyruk (ör. 'T.C.', 'Türk', 'Suriye'); yazılmamışsa boş"),
        Alan("ad_soyad", "Öğrencinin 'Adı Soyadı'"),
        Alan("dogum_tarihi", "Öğrencinin 'Doğum Tarihi (Gün-Ay-Yıl)'", "tarih"),
        Alan("ogrenci_no", "'Öğrenci Numarası'"),
        Alan("onceki_stajlar", "'Daha Önce kabul edilen Staj Gün Sayıları ve Türleri' kutusu"),
        Alan("eposta", "'E-Posta Adresi / Telefon No' satırındaki e-posta adresi"),
        Alan("telefon", "'E-Posta Adresi / Telefon No' satırındaki telefon numarası", "telefon"),
        Alan("bolum", "Formun giriş metninde öğrencinin öğrenim gördüğü bölümün adı (ör. '... Mühendisliği Bölümünde' ifadesindeki ilk kelime)", "bolum"),
        # STAJ YAPILAN YERİN
        Alan("isyeri_adi", "'Staj Yapılan Yerin' bölümünde 'Adı'; alana kaşe basılmışsa kaşedeki firma adı"),
        Alan("faaliyet_alani", "'Faaliyet Alanı'; elle, bilgisayarla ya da kaşeyle yazılmış olabilir"),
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
        Alan("yetkili_ad", "'İşveren veya Yetkilinin' bölümünde 'Adı Soyadı'; isim kaşesinde de yazabilir, unvanlarıyla birlikte"),
        Alan("yetkili_unvan", "Yetkilinin 'Görev Unvanı'; isim kaşesinde de yazabilir"),
        Alan("yetkili_eposta", "Yetkilinin 'E-Posta adresi'"),
        Alan("yetkili_telefon", "Yetkilinin 'Telefon No'", "telefon"),
        # ÖĞRENCİNİN ONAYI
        Alan("ogrenci_onay_tarihi", "'Öğrencinin Onayı' bölümündeki 'Tarih'", "tarih"),
    ),
    isaretler=(
        Alan("isyeri_imzasi", "'İmza / Kaşe' kutusunda işyeri yetkilisinin imzası; kaşenin üzerinde ya da yanında olabilir",
             incelenir=True),
        Alan("isyeri_kasesi", "'İmza / Kaşe' kutusunda kaşe (basılı damga); firma kaşesi de kişinin adını ve "
             "unvanını taşıyan isim kaşesi de sayılır", "kase", incelenir=True),
        Alan("ogrenci_imzasi", "'Öğrencinin Onayı' bölümünde öğrencinin imzası", incelenir=True),
        Alan("komisyon_onayi", "'Bölüm Staj Komisyon Yetkilisi Onayı' bölümünde imza"),
    ),
    degerlendirmeler=(
        # baslik_kutusu_gecerli: metni dönemin form sürümlerinden kurulur (belge_tanimi)

        Alan("calisan_sayisi_gecerli",
             "'Çalışan Sayısı' alanındaki değer sıfırdan büyük bir sayı mı? Rakamla ya da yazıyla "
             "('elli') yazılmış olabilir. Alan boşsa ya da bir sayı belirtmiyorsa 'hayir'."),
        Alan("muhendis_sayisi_ve_alani_gecerli",
             "'Mühendis Sayısı (Alan belirtilmesi)' alanında sıfırdan büyük bir sayı ve mühendislerin alanı "
             "(bilgisayar, elektrik, elektronik, makine vb.) yazılmış mı? Yalnızca sayı yazılmışsa 'hayir'."),
    ),
    kase_bolumleri=(
        Alan("firma_bolumu", "'Staj Yapılan Yerin' bölümündeki alanların üzerine ya da yanına basılmış kaşe"),
        Alan("yetkili_bolumu", "'İşveren veya Yetkilinin' bölümüne ya da 'İmza / Kaşe' kutusuna basılmış kaşe"),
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
        Alan("iban", "'Firma Banka İban No'; hücrede yalnızca baskılı 'TR' duruyorsa boş", "iban"),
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



def _gun(iso: str | None) -> str:
    return date.fromisoformat(iso).strftime("%d.%m.%Y") if iso else "boş"


def _baslik_kutusu_sorusu(dokuman_no: str, ilk_yayin: str | None, sayfa: str, surumler: tuple) -> Alan:
    adlar = ["İlk sürüm", "Güncel sürüm"] if len(surumler) == 2 else [f"{i}. sürüm" for i in range(1, len(surumler) + 1)]
    tarifler = " ".join(
        f"{ad}: Doküman No {dokuman_no}, İlk Yayın Tarihi {_gun(ilk_yayin)}, Revizyon Tarihi {_gun(rev_tarih)}, "
        f"Revizyon No {rev_no}, Sayfa No {sayfa}."
        for ad, (rev_no, rev_tarih) in zip(adlar, surumler)
    )
    sayi = {1: "tek", 2: "iki", 3: "üç"}.get(len(surumler), str(len(surumler)))
    sayi_basta = {"iki": "İki", "üç": "Üç"}.get(sayi, sayi)
    tarihsiz = next((no for no, tarih in surumler if not tarih), None)
    ornek = (f" (ör. Revizyon No {tarihsiz} ama Revizyon Tarihi dolu)" if tarihsiz is not None
             else " (ör. bir sürümün Revizyon No'su ile başka sürümün Revizyon Tarihi)")
    karisma = (f"{sayi_basta} sürümün değerleri karışmışsa{ornek} ya da " if len(surumler) > 1 else "")
    return Alan(
        "baslik_kutusu_gecerli",
        f"Sağ üstteki başlık kutusunun beş alanı formun {sayi} geçerli sürümünden birinin değerlerini "
        f"eksiksiz taşıyor mu? {tarifler} {karisma}"
        f"{'bir' if karisma else 'Bir'} alan farklıysa, elle yazılmışsa ya da değiştirilmişse 'hayir'.",
    )


@lru_cache(maxsize=32)
def _ek1_tanimi(anahtar: str) -> BelgeTanimi:
    ek1 = json.loads(anahtar)
    surumler = tuple((s["revizyon_no"], s.get("revizyon_tarihi")) for s in ek1.get("gecerli_surumler") or [
        {"revizyon_no": ek1["revizyon_no"], "revizyon_tarihi": ek1.get("revizyon_tarihi")}])
    soru = _baslik_kutusu_sorusu(ek1["dokuman_no"], ek1.get("ilk_yayin_tarihi"), ek1.get("sayfa_no", "1/1"), surumler)
    return replace(
        _EK1_TABAN,
        degerlendirmeler=(soru,) + _EK1_TABAN.degerlendirmeler,
        gecerli_surumler=(ek1["dokuman_no"], ek1.get("ilk_yayin_tarihi"), ek1.get("sayfa_no", "1/1"), surumler),
    )


def belge_tanimi(tur: str, form_surumleri: dict | None = None) -> BelgeTanimi:
    """Belge türünün tanımı. EK-1'in başlık kutusu sorusu dönemin form sürümlerinden kurulur;
    aynı sürümler için hep aynı nesne döner (önbellek anahtarı da değişmez)."""
    if tur == "EK-1":
        from app.ayarlar import VARSAYILAN_FORM_SURUMLERI

        ek1 = (form_surumleri or {}).get("EK-1") or VARSAYILAN_FORM_SURUMLERI["EK-1"]
        return _ek1_tanimi(json.dumps(ek1, sort_keys=True))
    return okunan_tanim(tur)


_EK1_TABAN = EK1
EK1 = belge_tanimi("EK-1")

# Dönem içi formu: EK-1'in alanları ve haftanın staj günleri. Dönem içi başvuru henüz açık değil;
# bu tanımı şimdilik yalnızca okuma denemesi kullanır. Başlık kutusu sorusu EK-1'e özeldir.
EK1A = replace(
    _EK1_TABAN,
    belge="EK-1A",
    baslik="Zorunlu Staj Kabul Formu (Dönem İçi)",
    alanlar=_EK1_TABAN.alanlar + (
        Alan("staj_gunleri", "'Dönem içinde yapılacak staj günlerini işaretleyiniz' tablosunda altı işaretlenmiş "
             "günlerin adları, soldan sağa, virgülle ayrılmış; hiçbiri işaretli değilse boş", "gunler"),
    ),
)

BELGELER: dict[str, BelgeTanimi] = {b.belge: b for b in (EK1, EK1A, EK2)}


_NOT = "satırında işaretlenen not: A, B, C ya da D; hiçbiri işaretli değilse boş, birden çok işaretliyse okunamadi"

# Sicil fişi: işyeri doldurur, komisyon başkanı yükler; öğrenci görmez. Doküman numarası yoktur.
SICIL = BelgeTanimi(
    belge="SICIL",
    baslik="Staj Sicil Fişi",
    alanlar=(
        Alan("ad_soyad", "Öğrencinin 'Adı-Soyadı'"),
        Alan("ogrenci_no", "'Öğrenci No'"),
        Alan("isletme_adi", "'İşletme Adı'"),
        Alan("staj_baslama", "'Staj Tarihleri' satırındaki başlangıç tarihi", "tarih"),
        Alan("staj_bitis", "'Staj Tarihleri' satırındaki bitiş tarihi", "tarih"),
        Alan("not_devam", f"'Devam Durumu' {_NOT}"),
        Alan("not_sorumluluk", f"'Sorumluluk Duygusu' {_NOT}"),
        Alan("not_vaktinde", f"'İşi Vaktinde ve Tam Yapma' {_NOT}"),
        Alan("not_grup", f"'Grup Çalışmasına Yatkınlık' {_NOT}"),
        Alan("not_gelistirme", f"'Kendisini Geliştirme İsteği' {_NOT}"),
        Alan("amir_ad", "Amirin 'Adı-Soyadı'"),
        Alan("amir_unvan", "Amirin 'Ünvanı'"),
    ),
    isaretler=(
        Alan("amir_imzasi", "Amirin imzası"),
        Alan("amir_kasesi", "Amirin 'Kaşe ve İmza' yerinde firma kaşesi", "kase"),
        Alan("fotograf", "Öğrencinin fotoğrafı (fotoğraf yerine yapıştırılmış resim)"),
        Alan("ogrenci_isleri_muhru", "Fotoğrafın üzerinde ya da yanında öğrenci işleri mührü (basılı damga)"),
    ),
)
SICIL_NOTLARI = ("not_devam", "not_sorumluluk", "not_vaktinde", "not_grup", "not_gelistirme")


def okunan_tanim(tur: str) -> BelgeTanimi:
    """Okunmuş bir belgenin tanımı (başvuru belgeleri ve sicil fişi)."""
    return SICIL if tur == "SICIL" else BELGELER[tur]


def dogrulama_tanimi(tanim: BelgeTanimi, beklenen: dict) -> BelgeTanimi:
    """Belgeyi sistemde girilen değerlerle doğrulamak için tanım. beklenen: kâğıda basılan bilgiler."""
    degerler = tuple((a.anahtar, str(beklenen.get(a.anahtar) or "")) for a in tanim.alanlar
                     if a.anahtar not in OKUNAN_ALANLAR)
    return replace(tanim, beklenen=degerler,
                   degerlendirmeler=tuple(d for d in tanim.degerlendirmeler if d.anahtar in DOGRULAMADA_SORULAN))


def incelenen_isaretler(tanim: BelgeTanimi) -> list[str]:
    """Islak mı, yapıştırılmış mı diye incelenen imza ve kaşeler."""
    return [a.anahtar for a in tanim.isaretler if a.incelenir]


def kaseler(tanim: BelgeTanimi) -> list[str]:
    """Kaşe aranan işaretlerin anahtarları; bunlarda kaşede okunan metin de istenir."""
    return [a.anahtar for a in tanim.isaretler if a.tur == "kase"]
