"""Kontrol listesi (docs/güncel_ayarlar.md 13. bölüm).

Her dönem bu listenin kendi kopyasını alır (kontrol_maddeleri tablosu); komisyon başkanı
maddeleri panelden açıp kapatır, sorun olunca ne olacağını seçer (4. aşama). Sabit iki madde
(15 ve 19) kapatılamaz.

"Sorun olursa":
- mesaj: öğrenci düzeltmeli, bildirim gider
- soru: öğrenci düzeltmeli, ekranda sorulur
- hocaya_duser: gönderimi engellemez, başvuru hocaya işaretli gider
- durur: başvuru gönderilemez
"""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import ayarlar
from app.modeller import Donem, KontrolMaddesi

MESAJ, SORU, HOCAYA, DURUR = "mesaj", "soru", "hocaya_duser", "durur"

# Tek tuşla kapanan şart ve onunla duran kontroller (güncel_ayarlar 12. bölüm: "vlog kapatılınca
# 40 ve 41 numaralı kontroller durur"; diğer şartlar da kendi belgesinin kontrollerini durdurur).
SART_MADDELERI: dict[str, tuple[int, ...]] = {
    "ek2": (27, 28, 29, 30, 31, 32),
    "ek3_onay_kutusu": (33,),
    "sicil_fisi": (34, 35, 36, 37),
    "staj_defteri": (38, 39),
    "vlog": (40, 41),
    "banka_dekontu": (42,),
}


def sart_ile_duranlar(db: Session, donem_id: int) -> dict[int, str]:
    """Kapalı bir şart yüzünden duran kontroller: {madde no: şartın adı}."""
    return {no: ad for ad, nolar in SART_MADDELERI.items() if not ayarlar.acik_mi(db, donem_id, ad)
            for no in nolar}

# (no, belge, açıklama, kararı veren, sorun olursa, sabit)
KONTROL_LISTESI: list[tuple[int, str, str, str, str, bool]] = [
    (1, "EK-1, EK-1A, EK-2", "Geçerli form sürümü kullanılmış, başlık kutusu değiştirilmemiş (EK-1'de iki sürüm geçerli)",
     "Yapay zeka okur, kod karar verir", MESAJ, False),
    (2, "EK-1, EK-1A", "Staj türüne uygun form yüklenmiş", "Kod", MESAJ, False),
    (3, "Hepsi", "Belge okunuyor; kesik ya da bulanık değil", "Kod, yapay zekanın cevabıyla", MESAJ, False),
    (4, "EK-1, EK-1A", "Zorunlu alanlarda boşluk yok", "Yapay zeka", MESAJ, False),
    (5, "EK-1, EK-1A", "TC kimlik numarası geçerli", "Kod", MESAJ, False),
    (6, "EK-1, EK-1A", "Ad soyad ve öğrenci no, öğrencinin hesabıyla aynı", "Kod", MESAJ, False),
    (7, "EK-1, EK-1A", "Doğum tarihi geçerli", "Kod", MESAJ, False),
    (8, "EK-1, EK-1A", "Telefon ve e-posta biçimi doğru", "Kod", MESAJ, False),
    (9, "EK-1, EK-1A", "İkinci stajda önceki staj bilgisi yazılmış", "Kod", SORU, False),
    (10, "EK-1, EK-1A", "İşyeri yazılım ya da donanım alanında çalışıyor", "Hoca", HOCAYA, False),
    (11, "EK-1, EK-1A", "İşyerinde en az bir mühendis var", "Kod", DURUR, False),
    (12, "EK-1, EK-1A", "Mühendisin alanı bilgisayar ya da yazılım", "Hoca", HOCAYA, False),
    (13, "EK-1, EK-1A", "Yurt dışı stajı olup olmadığı", "Kod", HOCAYA, False),
    (14, "EK-1, EK-1A", "Başlama ve bitiş tarihi geçerli, sırası doğru", "Kod", MESAJ, False),
    (15, "EK-1, EK-1A", "Staj iş günü başlıyor; pazartesi dışında başlıyorsa sebep yazılmış, karar komisyonda",
     "Kod", DURUR, True),
    (16, "EK-1, EK-1A", "Gün sayısı 20 iş günü", "Kod", MESAJ, False),
    (17, "EK-1, EK-1A", "Bitiş tarihi; gün sayısı, cumartesi ve resmi tatillerle tutuyor", "Kod", MESAJ, False),
    (18, "EK-1, EK-1A", "Başvuru, başvuru döneminde yapılmış (yaz: 1 Haziran - 15 Temmuz; dönem içi: ayın 10'una "
                        "kadar)", "Kod", DURUR, False),
    (19, "EK-1", "Yaz stajı bahar bütünlemesi bittikten sonra başlıyor", "Kod", DURUR, True),
    (20, "EK-1", "Yaz stajı güz dersleri başlamadan bitiyor", "Kod", MESAJ, False),
    (21, "EK-1A", "Haftada en az 3 gün işaretlenmiş", "Kod", MESAJ, False),
    (22, "EK-1A", "İşaretli günler, tarihler ve cumartesi cevabı birbirini tutuyor", "Kod", MESAJ, False),
    (23, "EK-1, EK-1A", "İki staj aynı tarihlere denk gelmiyor", "Kod", DURUR, False),
    (24, "EK-1, EK-1A", "İşyeri imzası ve kaşesi var, ıslak, resim olarak yapıştırılmamış",
     "Yapay zeka ve PDF incelemesi", MESAJ, False),
    (25, "EK-1, EK-1A", "Öğrencinin imzası ve tarihi var; imza ıslak, resim olarak yapıştırılmamış",
     "Yapay zeka ve PDF incelemesi", MESAJ, False),
    (26, "EK-1, EK-1A", "Ücret sorusu cevaplanmış", "Yapay zeka", SORU, False),
    (27, "EK-2", "Ücret alan öğrenci EK-2 yüklemiş", "Kod", MESAJ, False),
    (28, "EK-2", "Zorunlu alanlarda boşluk yok", "Yapay zeka", MESAJ, False),
    (29, "EK-2", "İmza ve kaşeler tamam", "Yapay zeka", MESAJ, False),
    (30, "EK-2", "Kimlik, tarih, gün sayısı ve firma bilgisi EK-1 ile aynı", "Kod", MESAJ, False),
    (31, "EK-2", "Ücret, net asgari ücretin %30'undan az değil", "Kod", HOCAYA, False),
    (32, "EK-2", "IBAN ve vergi numarası geçerli", "Kod", MESAJ, False),
    (33, "EK-3", "Öğrenci bilgileri okuyup onay kutusunu işaretlemiş", "Kod", DURUR, False),
    (34, "Sicil fişi", "Kimlik, işyeri ve tarihler EK-1 ile aynı", "Kod", HOCAYA, False),
    (35, "Sicil fişi", "Beş değerlendirme notu da verilmiş", "Yapay zeka", HOCAYA, False),
    (36, "Sicil fişi", "Amirin adı, unvanı, kaşesi ve imzası var", "Yapay zeka", HOCAYA, False),
    (37, "Sicil fişi", "Fotoğraf ve öğrenci işleri mührü var", "Yapay zeka", HOCAYA, False),
    (38, "Staj defteri", "Her staj günü için en az bir sayfa var", "Kod", MESAJ, False),
    (39, "Staj defteri", "Her sayfada işyeri imzası ve kaşesi var", "Yapay zeka", MESAJ, False),
    (40, "Vlog", "Defterin son sayfasında bağlantı ve karekod var", "Yapay zeka", MESAJ, False),
    (41, "Vlog", "En az 10 dakika; ilk, orta ve son günden bölümler var", "Hoca", HOCAYA, False),
    (42, "Banka dekontu", "EK-2 veren öğrenci banka dekontunu yüklemiş", "Kod", MESAJ, False),
    (43, "Genel", "Defter ve sicil fişi süresinde (30 gün) teslim edilmiş", "Kod", HOCAYA, False),
    # EK-1 denetim kuralları (docs/denetim_kurallari.html), 18 Aralık 2026; 23 Aralık 2026'dan beri
    # EK-1A'ya da uygulanır (EK-1A'nın alanları EK-1 ile aynı, ek olarak haftanın staj günleri)
    (44, "EK-1, EK-1A", "Öğrenci no 12 hane, YYYY13709NNN, yıl 2015 ile bu yıl arası", "Kod", MESAJ, False),
    (45, "EK-1, EK-1A", "Ad soyad yalnızca harf ve boşluk, en az iki sözcük, her sözcük en az iki harf", "Kod", MESAJ, False),
    (46, "EK-1, EK-1A", "TC 99 ile başlıyorsa uyruk yazılmış", "Kod", MESAJ, False),
    (47, "EK-1, EK-1A", "Öğrenci telefonu cep telefonu (5 ile başlayan 10 hane)", "Kod", MESAJ, False),
    (48, "EK-1, EK-1A", "Firma ve yetkili telefonu biçime uyuyor; kısa ve dahili numara yanlış, yetkilide firma "
                 "numarası yazılıysa dahili kabul; kaşe istisnası", "Kod", MESAJ, False),
    (49, "EK-1, EK-1A", "Firma ve yetkili e-postası biçime uyuyor; kaşe istisnası", "Kod", MESAJ, False),
    (50, "EK-1, EK-1A", "Çalışan sayısı sıfırdan büyük (yazıyla da olabilir)", "Yapay zeka", MESAJ, False),
    (51, "EK-1, EK-1A", "Mühendis sayısı sıfırdan büyük ve alanı yazılmış", "Yapay zeka", MESAJ, False),
    (52, "EK-1, EK-1A", "Yurt dışı, cumartesi ve ücret alanları E, H, Evet ya da Hayır", "Kod", MESAJ, False),
    (53, "EK-1, EK-1A", "Yetkili adı harflerden oluşuyor (unvan ve noktalı baş harf kabul), görev unvanı dolu",
     "Kod", MESAJ, False),
    (54, "EK-1, EK-1A", "Onay tarihi yazılmış, yükleme tarihinden sonra değil; yükleme staj başlangıcından en az "
                 "10 gün önce, değilse geç başvuru uyarısı ve komisyona işaretli", "Kod", MESAJ, False),
    (55, "EK-1, EK-1A", "\"Yapacağı Staj Türü ve Gün Sayısı\" alanında 20 gün yazıyor", "Kod", MESAJ, False),
    # Formların sistemde doldurulması (hoca_kararlari 12. bölüm, 23 Aralık 2026 akşamı): yüklenen belge
    # öğrencinin sistemde girdiği bilgilerle doğrulanır
    (56, "EK-1, EK-1A, EK-2", "Belgede yazanlar sistemde girilen bilgilerle aynı; değilse öğrenci yeni belge "
                              "yükler ya da \"yanlış okunmuş\" der (komisyona işaretli)",
     "Yapay zeka karşılaştırır, kod karar verir", MESAJ, False),
    (57, "EK-1, EK-1A, EK-2", "Elle değiştirilmiş ya da üstü çizilmiş alan yok; varsa komisyona işaretli",
     "Yapay zeka", HOCAYA, False),
    (58, "EK-1, EK-1A, EK-2", "Yüklenen belge bu başvurunun bugünkü bilgilerle indirilmiş formu (başka başvurunun "
                              "ya da eski bilgilerin formu değil)", "Kod, yapay zekanın karşılaştırmasıyla",
     MESAJ, False),
]

# 18 Aralık 2026'da değişen maddeler (göç bunları var olan dönemlerde de günceller)
DEGISEN_MADDELER = (1, 20, 24, 25)
# 23 Aralık 2026 kararlarıyla değişen maddeler
DEGISEN_MADDELER_23_ARALIK = (15, 18, 43, 54)
# 23 Aralık 2026: EK-1 denetim kuralları EK-1A'ya da uygulanır (göç belge sütununu günceller)
EK1A_EKLENEN_MADDELER = tuple(range(44, 56))


def maddeleri_yaz(db: Session, donem: Donem) -> None:
    """Dönemde olmayan maddeleri ekler; var olanlara (başkanın değişikliklerine) dokunmaz."""
    mevcut = set(db.scalars(select(KontrolMaddesi.no).where(KontrolMaddesi.donem_id == donem.id)))
    for no, belge, aciklama, karar, sorun, sabit in KONTROL_LISTESI:
        if no not in mevcut:
            db.add(KontrolMaddesi(
                donem_id=donem.id, no=no, belge=belge, aciklama=aciklama,
                karar_veren=karar, sorun_olursa=sorun, sabit=sabit, acik=True,
            ))
    db.flush()


def donem_maddeleri(db: Session, donem_id: int) -> dict[int, KontrolMaddesi]:
    return {m.no: m for m in db.scalars(select(KontrolMaddesi).where(KontrolMaddesi.donem_id == donem_id))}
