# Arayüz: önce ve sonra

Görüntüler bu klasörde, git'e girmez (`.gitignore`: `/docs/arayuz/*.png`). Her ekran için dört görüntü
vardır: `masaustu` (1440 px) ve `telefon` (390 px), `acik` ve `koyu` tema. Dosya adı
`<oncesi|sonrasi>-<ekran>-<boyut>-<tema>.png` biçimindedir. Yeniden üretmek için `docs/durum.md`
"Nasıl bakılır" bölümüne bakın.

Örnek tasarım: koyu turkuaz sol menü, beyaz kartlar, gri zemin, resmi "siz" dili, gereksiz süs yok.

## Genel (her ekranda)
- **Önce:** üstte yatay menü, sayfaya göre değişen kart ve düğme biçimleri, "sen" dili, renkler sayfalara dağınık.
- **Sonra:** solda koyu turkuaz menü (simge + yazı, seçili sayfa açık zeminli ve solunda çizgi), altta kişi
  kartı ve "Çıkış yap"; üstte ekmek kırıntısı ve tema düğmesi. Telefonda menü ☰ ile açılan çekmece.
  Bütün sayfalar aynı bileşenleri kullanır (`frontend/src/bilesenler/`), renkler yalnızca `tema.css`'te.
  Boş, yükleniyor ve hata durumları her listede aynı görünür.

## 01 Giriş (`01-giris`)
- **Önce:** uygulama çerçevesi içinde tek kart.
- **Sonra:** örnekteki gibi ikiye bölünmüş ekran: solda koyu panelde sistem tanıtımı ve üç madde, sağda
  "Oturum açın" formu. Fotoğraf yok. "Öğrenci" / "Akademik / İdari personel" seçimi; öğrenci yalnızca
  numarasını yazar, adres kendiliğinden tamamlanır. Telefonda yalnızca form görünür.

## 02 Portal (`02-portal`)
- **Sonra:** başlık "Staj Yönetim Sistemi", dönem kartında tarih aralığı ve durum etiketi, duyuru yoksa boş
  durum çizimi, boş formlar sağ sütunda indirme simgeli düğmelerle.

## 03, 05, 08, 09, 13 Öğrenci ana sayfası
- **Önce:** durum metni ve bağlantılar alt alta; neyin sırada olduğu tek bakışta görünmüyordu.
- **Sonra:** en üstte büyük "Sıradaki işiniz" kartı (tek iş, tek büyük düğme, son güne kalan gün), altında
  7 adımlık başvuru çubuğu, sonra "Staj bilgileri" ve "Belgeler ve onaylar" kartları. Sorun varsa kart
  sakin sarı ya da kırmızı olur; kutlama animasyonu yok.

## 04 Staj günleri
- **Sonra:** "Adım 1 / 7", solda seçim kartı (başlangıç günleri büyük düğmeler), sağda stajın son günü ve
  takvim; tatil sarı, iş günleri numaralı.

## 06, 11b Formlar
- **Önce:** bütün alanlar tek uzun sayfada.
- **Sonra:** form bölüm bölüm: solda bölüm listesi (her bölümün durumu: Tamam / N alan düzeltilecek),
  sağda tek bölüm, ilerleme çubuğu, Önceki/Sonraki. Hata alanın hemen altında simgeyle. "Taslak
  kaydedildi" bildirimi. Altta "Formları indir" kartı (EK-1/EK-2) ve "Sonra ne yapacağım?" dört adımı.
  Telefonda bölüm listesi yatay kaydırılır.

## 07, 10 Belgeler
- **Sonra:** sürükle-bırak yükleme alanı, yükleme ilerleme çubuğu, "Belgeniz kontrol ediliyor" iskeleti;
  tutmayan bilgiler "Sistemde / Belgede" yan yana.

## 11 EK-3
- **Sonra:** iki tablo (telefonda kartlar), okunamayan satırlar sakin sarı ve solunda çizgi; onay ve gönderme
  ayrı kartta, gönder düğmesi onaydan sonra açılır.

## 12 Sonuç
- **Sonra:** "Başvurunuz gönderildi" kartı, adım çubuğu, geri çekme kartı; geri çekme onay penceresi açar.

## 14, 20 Başvurular (komisyon, danışman)
- **Önce:** iki tablo alt alta, özet yok.
- **Sonra:** üstte üç sayı kartı (bekleyen, dikkat isteyen, bugün gelen), arama ve dönem süzgeci, alt
  çizgili durum sekmeleri; "Dikkat isteyenler" tablosunda satırlar solda sarı çizgili, düğme dolu renkli.

## 15 İnceleme
- **Önce:** bütün bölümler tek sütunda alt alta, karar düğmeleri sayfanın ortasında.
- **Sonra:** solda belge önizlemesi, sağda sekmeler (Kontroller, Bilgiler, Denetim raporu, Geçmiş). Karar
  çubuğu altta yapışık: "İncelemeye aldım", "Düzeltme iste", "Reddet", "Onayla". Düzeltme ve ret gerekçesi
  onay penceresinde yazılır; sonuç tostla bildirilir. (Görüntülerde PDF önizlemesi boş görünür: başsız
  tarayıcı PDF göstermez.)

## 16, 19 Toplu işlem, staj bürosu
- **Sonra:** numaralı adım kartı (EK-3 Excel indir), onaylanan başvurular tablosu; liste boşsa boş durum.

## 17 Yönetim paneli
- **Sonra:** bölümlü kartlar: şartlar anahtarlarla, başvuru dönemi, sayılar, kontroller, takvim ve form
  sürümleri, duyurular, son değişiklikler. Değişiklik önce önizlenir, sonra kaydedilir. Duyuru kapatma
  onay penceresiyle.

## 18 Sorular
- **Sonra:** yeni başlık ve kartlar; sekmede soru yoksa boş durum.
