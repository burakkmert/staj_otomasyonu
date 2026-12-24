# Kurulum

Bu belge iki şeyi anlatır: bildirim kanallarının (e-posta, bu cihazda bildirim, Telegram) nasıl
açılacağını ve sistemin bir Linux sunucuya nasıl kurulacağını. Bütün ayarlar `.env` dosyasındadır;
örnek değerler `.env.example` içindedir. `.env` dosyası hiçbir zaman git'e eklenmez.

## 1. Bildirim kanalları

Her kanal ayarı yoksa kapalıdır. E-posta her zaman vardır (geliştirmede yalnızca kayda ve terminale
yazılır); diğer kanallar isteğe bağlıdır.

| Kanal | Kimin için | Açmak için |
|---|---|---|
| E-posta | Herkes | `BILDIRIM_EPOSTA=smtp` ve `SMTP_*` değerleri |
| Bu cihazda bildirim (web push) | Herkes | `BILDIRIM_PUSH=webpush` ve `VAPID_*` anahtarları |
| Telegram | Öğrenci ve komisyon | `BILDIRIM_TELEGRAM=telegram`, `TELEGRAM_BOT_TOKEN`, `TELEGRAM_BOT_ADI`; panelde "Telegram bildirimi" açık |

WhatsApp ve Teams'e gönderim yoktur (okul izin vermiyor).

### 1.1 E-posta

`BILDIRIM_EPOSTA` üç değerden birini alır:

- `gunluk` (geliştirme, varsayılan): e-posta gönderilmez. Mesaj bildirimler tablosuna kaydedilir;
  alıcı, konu ve metin terminale yazılır (`docker compose logs backend`). Giriş kodu da böyle görünür.
- `smtp`: e-posta aşağıdaki SMTP sunucusuyla gönderilir. Geliştirmede `SMTP_SUNUCU=mailpit` yazılırsa
  e-postalar yine dışarı çıkmaz; http://localhost:8025 adresindeki Mailpit kutusunda görünür.
- `sahte`: testler içindir; mesaj bellekte tutulur.

SMTP ayarları:

```
BILDIRIM_EPOSTA=smtp
SMTP_SUNUCU=smtp.ornek.edu.tr
SMTP_PORT=587
SMTP_KULLANICI=staj.komisyonu@ornek.edu.tr
SMTP_SIFRE=...
SMTP_TLS=1          # 587 numaralı port: STARTTLS
SMTP_SSL=0          # 465 numaralı port kullanılıyorsa SMTP_SSL=1, SMTP_TLS=0
BILDIRIM_GONDEREN=Staj Komisyonu <staj.komisyonu@ornek.edu.tr>
```

Ayarları yazdıktan sonra arka ucu yeniden başlatın (`docker compose up -d backend`) ve komisyon
başkanı hesabıyla **Yönetim paneli → E-posta ayarlarını dene → Test e-postası gönder** düğmesine basın.
Deneme e-postası başkanın kendi adresine gider; sonuç ekranda yazar, hata olursa nedeni de yazar
(parola ekrana ve günlüğe yazılmaz).

**a) Okulun SMTP sunucusu.** Bilgi işlemden bir gönderim hesabı (ör. staj komisyonu adına bir posta
kutusu) ve SMTP bilgilerini isteyin: sunucu adı, port (çoğunlukla 587 STARTTLS ya da 465 SSL), kullanıcı
adı ve parola. Okul Microsoft 365 kullanıyorsa sunucu `smtp.office365.com`, port 587, `SMTP_TLS=1`
olur; hesabın "SMTP AUTH" izninin bilgi işlem tarafından açılması gerekir. Gönderen adresi hesabın
kendi adresi olmalıdır, yoksa sunucu reddeder.

**b) Bir gönderim servisi** (Brevo, Mailgun, Amazon SES, SMTP2GO gibi). Serviste bir hesap açın,
gönderen alan adını (ör. `staj.ornek.edu.tr`) doğrulayın: servis DNS'e eklenecek SPF ve DKIM
kayıtlarını verir, bunları alan adı yöneticisi ekler. Ardından servisin SMTP bilgilerini yazın; ör.:

```
SMTP_SUNUCU=smtp-relay.brevo.com
SMTP_PORT=587
SMTP_TLS=1
SMTP_KULLANICI=<servisin verdiği kullanıcı>
SMTP_SIFRE=<servisin verdiği SMTP anahtarı>
BILDIRIM_GONDEREN=Staj Komisyonu <bildirim@staj.ornek.edu.tr>
```

**c) Gmail** (deneme ya da küçük kullanım için; günde yaklaşık 500 e-posta sınırı vardır). Google
hesabında iki adımlı doğrulamayı açın, **Google Hesabı → Güvenlik → Uygulama şifreleri** bölümünden
"Posta" için 16 haneli bir uygulama şifresi alın. Hesabın kendi parolası yazılmaz.

```
SMTP_SUNUCU=smtp.gmail.com
SMTP_PORT=587
SMTP_TLS=1
SMTP_KULLANICI=hesap@gmail.com
SMTP_SIFRE=<16 haneli uygulama şifresi>
BILDIRIM_GONDEREN=Staj Komisyonu <hesap@gmail.com>
```

Mesaj içerikleri: bütün eksikler tek mesajda gider; mesajlarda T.C. kimlik numarası ve belge içeriği
yazılmaz. Giriş kodu e-postası düz metindir ve bağlantı içermez.

### 1.2 Bu cihazda bildirim (web push)

Telefonda ya da bilgisayarda, site kapalıyken de bildirim gösterir. Bildirimde yalnızca konu ve sayfa
adresi bulunur. Çalışması için site HTTPS ile açılmalıdır (geliştirmede `localhost` da olur).

1. Anahtar çiftini üretin (bir kez):

   ```
   docker compose run --rm backend python -m app.bildirim.push
   ```

2. Çıkan iki satırı `.env`'e yazın ve kanalı açın:

   ```
   BILDIRIM_PUSH=webpush
   VAPID_GENEL_ANAHTAR=...
   VAPID_GIZLI_ANAHTAR=...
   VAPID_ILETISIM=mailto:staj.komisyonu@ornek.edu.tr
   ```

3. Kullanıcı **Bildirimler** sayfasında "Bu cihazda bildirimleri aç" der, tarayıcı izin ister.
   iPhone'da önce site ana ekrana eklenir (Paylaş → Ana Ekrana Ekle), sonra izin verilir.

Gizli anahtar değişirse eski abonelikler çalışmaz; kullanıcıların bildirimi yeniden açması gerekir.

### 1.3 Telegram

1. Telegram'da @BotFather ile bir bot açın, jetonu (token) ve botun adını alın.
2. `.env`:

   ```
   BILDIRIM_TELEGRAM=telegram
   TELEGRAM_BOT_TOKEN=...
   TELEGRAM_BOT_ADI=staj_ornek_bot
   ```

3. Yönetim panelinde "Telegram bildirimi" ayarı açık olmalıdır (öğrenci mesajları için).
4. Öğrenci ve komisyon üyeleri **Bildirimler** sayfasından "Telegram'dan bildirim al" der; Telegram
   açılır, Başlat'a basılınca hesap bağlanır. Telegram'a ulaşılamazsa mesaj e-postayla gider.

Aynı botu aynı anda yalnızca bir sunucu çalıştırmalıdır (Telegram güncellemeleri tek yerden okunur).

## 2. Linux sunucuya kurulum

Bu akşamki kurulumun kopyala-yapıştır rehberi **`docs/canliya_alma.md`**'dir (Google Cloud, Ubuntu 24.04,
sslip.io adresleri). Bu bölüm yalnızca düzeni ve ayrıntıları anlatır.

Aynı sunucuda başka projeler de (ör. game jam sitesi) çalışır; bu yüzden hiçbir proje dışarıya port açmaz.
HTTPS'i ve adresleri sunucuda **bir tane** ortak Caddy verir; Caddy de bir Docker kapsayıcısıdır
(`sunucu/docker-compose.yml`, `sunucu/Caddyfile`) ve projelere `ortak_ag` adlı Docker ağı üzerinden ulaşır.

```
İnternet ──80/443──> Caddy (sunucu/, tek) ──ortak_ag──> staj-web:80        (derlenmiş ön yüz)
                                         │            └> staj-backend:8000 (/api)
                                         │                  └─ db (PostgreSQL, yalnızca projenin ağında)
                                         └──ortak_ag──> game jam servisi   (o projenin compose'u)
```

### 2.1 Dosyalar

| Dosya | Ne işe yarar |
|---|---|
| `sunucu/kur.sh` | Taze Ubuntu'yu hazırlar: güncelleme, 4 GB swap, Docker, güvenlik duvarı (22, 80, 443), `ortak_ag`, Caddy. Tekrar çalıştırılabilir. |
| `sunucu/docker-compose.yml`, `sunucu/Caddyfile` | Ortak Caddy. Adresler `staj.<IP>.sslip.io`, `gamejam.<IP>.sslip.io`; IP `sunucu/.env`'den. |
| `docker-compose.prod.yml` | Staj projesi: db, backend, web. Port açmaz; backend ve web `ortak_ag`'a `staj-backend`, `staj-web` adlarıyla katılır. |
| `.env.uretim.ornek` | Üretimde gereken bütün değişkenler, açıklamaları ve nasıl üretilecekleri. `.env` adıyla kopyalanır. |
| `sunucu/staj.sh` | Kısa komutlar: `baslat`, `saglik`, `gunluk`, `baskan`, `hesap`, `eposta-dene`, `guncelle`, `yedek`, `geri-yukle`, `anahtar-uret`… |

### 2.2 Üretimde değişen davranış (`ORTAM=uretim`)

- Uydurma hesap açılmaz; yalnızca `BASKAN_EPOSTA`'daki gerçek adres başkan olarak açılır (adres uydurmaysa,
  ör. `@ornek.test`, hiç açılmaz). Diğer hocalar `./sunucu/staj.sh hesap <rol> <eposta> "<Ad>"` ile eklenir.
- Sabit test kodu (`E2E_GIRIS_KODU`) ve elle "bugün" (`SAHTE_BUGUN`) yok sayılır.
- Giriş kodu terminale yazılmaz, yalnızca e-postayla gider. E-posta ayarlanmamışsa gönderim hata olarak kaydedilir.
- Beklenmeyen hatada kullanıcı genel bir mesaj görür; ayrıntı yalnızca sunucu günlüğündedir. `/docs` kapalıdır.
- Oturum çerezi yalnızca HTTPS'te gönderilir. Açılışta `app.uretim_denetimi` unutulan ayarları günlüğe yazar
  (`./sunucu/staj.sh denetle` ile de çalışır).

### 2.3 Hoca hesapları

Panelde hesap yönetimi yoktur:

```
./sunucu/staj.sh hesap uye ad.soyad@balikesir.edu.tr "Ad Soyad"
```

Roller: `baskan`, `uye`, `danisman`, `buro`. Öğrenci hesabı ilk girişte kendiliğinden açılır.

### 2.4 Başka bir projeyi aynı sunucuya eklemek

O projenin compose dosyasında web servisi dış ağa katılır ve port yayımlamaz:

```yaml
services:
  web:
    networks: [default, ortak]
networks:
  ortak:
    external: true
    name: ortak_ag
```

Sonra `sunucu/Caddyfile`'daki örnek bloğun yorumu kaldırılır, servis adı ve iç portu yazılır,
`./sunucu/staj.sh caddy-yenile` çalıştırılır. Servis adları ağda çakışmasın diye ağdaki takma ad
(`aliases`) projeye özgü seçilir (bu projede `staj-web`, `staj-backend`).

### 2.5 Şifreleme anahtarı

TC kimlik no ve IBAN veritabanında `STAJ_SIFRELEME_ANAHTARI` ile şifrelidir. Anahtarı bir kez üretin:

```
./sunucu/staj.sh anahtar-uret
```

- Anahtar yalnızca `.env`'de (izin 600) ve **sunucunun dışında** bir parola yöneticisinde durur.
- Yedeklerle aynı yere konmaz: yedek çalınırsa anahtarsız TC ve IBAN okunamaz.
- Anahtar kaybolursa eski kayıtlardaki TC ve IBAN bir daha okunamaz; değiştirilirse de öyle.

### 2.6 Bellek sınırları

`docker-compose.prod.yml` her kapsayıcıya üst sınır koyar; toplam yaklaşık 1,7 GB (ortak Caddy 256 MB).
e2-standard-2'de (8 GB + 4 GB swap) aynı sunucudaki game jam projesine (ClamAV ~1,5-3 GB) de yer kalır.

| Kapsayıcı | Bellek | İşlemci |
|---|---|---|
| db (PostgreSQL) | 512 MB | 1 |
| backend (FastAPI, LibreOffice ile PDF) | 1 GB | 1,5 |
| web (derlenmiş ön yüz) | 128 MB | 0,5 |

Arka uç tek işlemle çalışır: okuma ve bildirim zamanlayıcıları uygulamanın içindedir, iki kez çalışmamalı.

### 2.7 Yedekleme

`./sunucu/staj.sh yedek` (içinde `docker/yedekle.sh`) veritabanının dökümünü ve yüklenen belgeleri (`veri/`)
`~/yedek/staj` klasörüne alır, 14 günden eskileri siler. Her gece kendiliğinden almak için (sudo'suz):

```
crontab -e
# her gece 03.15'te
15 3 * * * /opt/staj/sunucu/staj.sh yedek >> $HOME/yedek/yedek.log 2>&1
```

Yedek klasörü başka bir yere de kopyalanmalıdır (ör. bilgisayarınıza `scp`; docs/canliya_alma.md 12. adım).
Geri yükleme (önce onay ister, mevcut durumun yedeğini de alır):

```
./sunucu/staj.sh geri-yukle ~/yedek/staj/veritabani_<zaman>.dump ~/yedek/staj/veri_<zaman>.tar.gz
```

### 2.8 Telefonda uygulama gibi kullanma

Site HTTPS ile açılınca telefonda "Ana ekrana ekle" çıkar (Android Chrome'da menüden, iPhone Safari'de
Paylaş → Ana Ekrana Ekle). Simge ve ad `frontend/public/manifest.webmanifest`'ten gelir. Bildirim izni
**Bildirimler** sayfasındaki "Bu cihazda bildirimleri aç" düğmesiyle istenir.

## 3. Yerel model (Ollama)

İsteğe bağlıdır. Varsayılan sağlayıcı Gemini'dir; Ollama yalnızca `.env`'de `OKUMA_SAGLAYICI=ollama`
yazılınca kullanılır. Amaç: komisyon ekran kartlı (GPU) bir makineye geçerse belgeler ve sorular kurum
dışına çıkmadan okunabilsin. İstek, aynı makinede (ya da kurum ağında) çalışan Ollama'ya gider; anahtar
gerekmez.

Nasıl çalışır:
- Okuma talimatı, alan listesi, JSON şeması ve doğrulama Gemini'yle aynıdır; cevap şemaya uymazsa
  okuma kabul edilmez.
- Ollama PDF okumaz: her PDF sayfası `OLLAMA_GORUNTU_GENISLIGI` piksel genişliğinde JPEG'e çevrilir,
  fotoğraflar da aynı genişliğe küçültülür.
- Görsel modeller yavaştır. Bir okumanın en uzun süresi `OLLAMA_ZAMAN_ASIMI_SN` (varsayılan 900 sn =
  15 dakika). Aşılırsa ya da Ollama kapalıysa belge **okuma bekliyor**da kalır, öğrenciden yeni dosya
  istenmez; zamanlayıcı `OKUMA_YENIDEN_DENEME_DK` dakika sonra yeniden dener. Model indirilmemişse de
  belge bekler (`ollama pull` sonrası kendiliğinden okunur).
- Soru-cevap aynı Ollama'yı kullanır; model `OLLAMA_SOHBET_MODEL` (boşsa `OLLAMA_MODEL`). Kullanıcı
  beklediği için zaman aşımı kısadır (`OLLAMA_SOHBET_ZAMAN_ASIMI_SN`, varsayılan 120 sn); cevap
  gelmezse soru komisyona düşer.
- Yönetim paneli → **Yapay zekâ** kartı kullanılan sağlayıcıyı ve modelleri gösterir;
  **Bağlantıyı dene** Ollama'daki modellerin indirilip indirilmediğine bakar ve küçük bir soru gönderir.

### 3.1 GPU'lu makinede kurulum

Gerekenler: NVIDIA ekran kartı ve güncel sürücüsü. Linux'ta ayrıca NVIDIA Container Toolkit
(`nvidia-ctk`); Windows'ta Docker Desktop (WSL 2) ekran kartını kendisi verir. Denemek için:

```
docker run --rm --gpus all ubuntu nvidia-smi
```

Ollama servisi `ollama` profiliyle açılır; varsayılan `docker compose up`'ta ve
`docker-compose.prod.yml`'de çalışmaz:

```
docker compose --profile ollama up -d
docker compose exec ollama ollama pull qwen2.5vl:3b
docker compose exec ollama ollama list
```

Modeller `ollama_modeller` biriminde saklanır, bir kez indirilir. Ekran kartı yoksa (ya da Container
Toolkit kurulu değilse) GPU isteğini kaldıran dosya eklenir, model işlemcide çalışır:

```
docker compose -f docker-compose.yml -f docker-compose.ollama-cpu.yml --profile ollama up -d
```

Modelin ekran kartında çalıştığını görmek için: `docker compose exec ollama ollama ps` (PROCESSOR
sütununda "100% GPU").

### 3.2 6 GB ekran belleğine sığan görsel modeller

Belge okumak için modelin görüntü alabilmesi (vision) gerekir. Boyutlar 4 bitlik (varsayılan) sürümlerin
yaklaşık indirme boyutudur; görüntüler ve bağlam için ayrıca 1-2 GB pay gerekir. Güncel adlar ve
boyutlar için: https://ollama.com/library

| Model | Yaklaşık boyut | Not |
|---|---|---|
| `qwen2.5vl:3b` | 3,2 GB | Varsayılan. Belge ve tablo okumada küçük boyuna göre iyi, Türkçe karakterleri okur. |
| `gemma3:4b` | 3,3 GB | Görsel ve çok dilli; soru-cevap için de kullanılabilir. |
| `minicpm-v:8b` | 5,5 GB | Daha iyi okur ama 6 GB'a sınırda sığar; bağlamı küçültmek gerekebilir. |
| `qwen2.5vl:7b` | 6 GB | 6 GB kartta bir kısmı işlemciye taşar, yavaşlar; 8 GB ve üstü için. |

Soru-cevap için yalnızca metin modeli yeter (ör. `qwen3:4b`, `gemma3:4b`). Okuma ve soru-cevap modeli
farklıysa ikisi aynı anda belleğe sığmayabilir; Ollama sırası gelince modeli değiştirir (ilk istek
gecikir). 6 GB kartta tek model (`OLLAMA_SOHBET_MODEL` boş) önerilir.

### 3.3 `.env` satırları

```
OKUMA_SAGLAYICI=ollama
OLLAMA_ADRES=http://ollama:11434
OLLAMA_MODEL=qwen2.5vl:3b
# Boşsa OLLAMA_MODEL kullanılır
OLLAMA_SOHBET_MODEL=
OLLAMA_ZAMAN_ASIMI_SN=900
OLLAMA_SOHBET_ZAMAN_ASIMI_SN=120
# Sayfa görüntüsünün genişliği ve modelin bağlam uzunluğu (num_ctx); görüntüler bağlama sığmalı
OLLAMA_GORUNTU_GENISLIGI=1024
OLLAMA_BAGLAM=16384
# Gemini'nin dakikalık sınırı için konan bekleme yerel modelde gerekmez
OKUMA_BEKLEME_SN=0
```

`.env` değişince backend yeniden başlatılır: `docker compose up -d backend`. Sunucuda Ollama başka bir
makinedeyse `OLLAMA_ADRES` o makinenin kurum ağı içindeki adresi olur (ör. `http://10.0.0.5:11434`);
Ollama'nın portu internete açılmamalıdır (kimlik doğrulaması yoktur).

Üretimde (`docker-compose.prod.yml`) Ollama yoktur. GPU'lu sunucuda ayrı çalıştırılıp projenin ağına
bağlanır:

```
docker run -d --gpus all --name ollama --network staj_default --restart unless-stopped -v ollama:/root/.ollama ollama/ollama
docker exec ollama ollama pull qwen2.5vl:3b
```

### 3.4 GPU'suz sunucuda neden önerilmez

- **Hız:** görsel model bir sayfanın görüntüsünü binlerce token olarak işler. İşlemcide bu, sayfa başına
  birkaç dakika sürer; EK-1 iki bakışla okunduğu için (form + imza/kaşe kutuları) bir başvuru 10 dakikayı
  geçebilir. Başvuru döneminde kuyruk birikir, öğrenci sonucu saatler sonra görür. Soru-cevap da
  120 saniyede cevap veremez, sorular komisyona düşer.
- **Bellek:** 3-4 milyarlık bir model ve 16K bağlam 5-6 GB RAM ister. 2-4 GB'lık paylaşımlı bir sunucuda
  (bkz. 2.6) uygulamanın ve diğer projelerin belleğini tüketir.
- **İşlemci:** okuma sırasında bütün çekirdekler dolar; aynı sunucudaki site ve veritabanı yavaşlar.
- **Doğruluk:** GPU'suz makineye sığan küçük modeller, imza/kaşe ve bulanık fotoğrafta Gemini'den daha
  çok "emin değil" der; komisyonun elle baktığı belge artar.

Bu yüzden GPU'suz sunucuda Gemini (yalnızca uydurma ya da izinli belgelerle) ya da sahte okuyucu kalır;
Ollama ekran kartlı bir makine olunca seçilir.
