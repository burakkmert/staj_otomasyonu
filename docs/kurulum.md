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
