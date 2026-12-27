# Vercel'de yayın (Hobby planı, kartsız)

Durum: **araştırma bitti, kod yazılmadı.** Aşağıdaki "Hobby'de kartsız yapılamayanlar" bölümündeki
kararlar verilmeden kod yazılmayacak. Docker kurulumu (`docker-compose.yml`, `sunucu/`,
`docs/canliya_alma.md`) olduğu gibi kalır; Vercel işi `vercel` dalında yürür.

Kaynaklar Vercel ve Neon'un resmi belgeleri (Aralık 2026'da okunan sürümler). Her bulgunun yanında adresi var.

## 1. Bulgular

### Vercel Functions (Python / FastAPI), Hobby
Kaynak: https://vercel.com/docs/functions/limitations, https://vercel.com/docs/functions/runtimes/python,
https://vercel.com/docs/plans/hobby

| Konu | Hobby değeri |
|---|---|
| Bellek | 2 GB (1 vCPU), artırılamaz |
| Süre | 300 sn (varsayılan ve en çok, Fluid compute) |
| Paket boyutu (Python, açılmış) | 500 MB; ağaç budama yok, `excludeFiles` ile dışlanır |
| İstek gövdesi | **4,5 MB** (20 MiB seçeneği yalnız Pro/Enterprise) |
| Cevap gövdesi | 4,5 MB; **akış (streaming) cevaplar hariç** |
| `/tmp` | 500 MB, kalıcı değil |
| Yanıttan sonra arka plan işi | `waitUntil` yalnız Node.js ve Edge'de; Python için belgelenmemiş, yok sayılmalı |
| Aylık kota | 4 CPU-saat, 360 GB-saat bellek, 1 milyon çağrı, 100 GB veri aktarımı |
| Çalışma günlükleri | **yalnız 1 saat** saklanır |
| Python sürümü | 3.12 varsayılan (Docker'daki sürümle aynı) |

- FastAPI çerçeve olarak tanınır; giriş dosyası `app.py`, `index.py`, `main.py` … ya da `pyproject.toml`
  içinde `[tool.vercel] entrypoint = "paket.modul:app"`. Python çerçevesi tanınınca **bütün istekleri o uygulama
  karşılar, `api/` altındaki başka dosyalar ayrı fonksiyon olmaz.**
- Aynı projede ön yüz ve arka uç için resmi yol **Services** (Beta, bütün planlarda):
  https://vercel.com/docs/services. `vercel.json` içinde `services` (her birinin kökü ayrı) ve
  `/api/(.*)` → arka uç, `/(.*)` → ön yüz yönlendirmesi. Böylece tek alan adı, CORS yok, çerez aynı kökende.

### Kapsayıcı (Docker) fonksiyon
Kaynak: https://vercel.com/docs/functions/runtimes/container, https://vercel.com/docs/networking/secure-compute,
https://vercel.com/docs/networking/static-ips

- "Container Runtime" Beta, bütün planlarda; ama belge **özel kapsayıcı imajını yalnız Secure Compute ya da
  Static IPs kullanan projeler için** destekliyor. Secure Compute yalnız Enterprise, Static IPs Pro/Enterprise
  (Pro'da proje başına aylık 100 $). Yani **Hobby'de LibreOffice'li kapsayıcı yok** (belge açıkça "yasak"
  demiyor ama desteklenen kurulumlar bunlar; güvenilmez).
- Ayrıca imaj yine aynı fonksiyon sınırlarına (300 sn, 2 GB) tabi; LibreOffice'in soğuk açılışı da yavaş.

### Vercel Cron
Kaynak: https://vercel.com/docs/cron-jobs/usage-and-pricing, https://vercel.com/docs/cron-jobs/manage-cron-jobs

- Hobby: proje başına 100 iş, ama **en sık günde bir kez**, zamanı **o UTC saati içinde herhangi bir an**.
  Günde birden çok çalışan ifade dağıtımda hata verir.
- Yeniden deneme yok; iki kez tetiklenebilir (işler tekrar edilebilir olmalı).
- Koruma: `CRON_SECRET` (en az 16 karakter) tanımlanınca Vercel `Authorization: Bearer <CRON_SECRET>` gönderir.
- Belge Cron'u "eski özellik" sayıyor, yerini "Schedules" alacak.

### Vercel Blob
Kaynak: https://vercel.com/docs/vercel-blob, …/usage-and-pricing, …/private-storage, …/client-upload,
…/python-sdk-reference

- Hobby ücretsiz pay: 1 GB depolama, 10.000 basit + 2.000 gelişmiş işlem, 10 GB aktarım (ay başına).
  **Aşılırsa ücret çıkmaz; Blob 30 gün kapanır.** Hız sınırı: saniyede ~20 basit, ~25 gelişmiş işlem.
- **Özel (private) depo var**: erişim türü depo açılırken seçilir, sonradan değişmez. Özel deponun adresi tek
  başına erişim vermez; arka uç kendi kimlik denetiminden sonra SDK ile okur (`get_blob(..., access="private")`
  ya da `stream_blob`).
- **İstemci yüklemesi** (tarayıcı → Blob, 4,5 MB sınırına takılmaz) özel depoyla çalışır
  (`upload(ad, dosya, { access: 'private', handleUploadUrl })`). Ama izni üreten `handleUpload()` **yalnız
  JavaScript SDK'da**; Python SDK açıkça "client uploads ve Vercel Signed URLs desteklenmez" diyor.
- Python SDK: `vercel` paketi (`vercel.blob`, eşzamanlı sürümü `vercel.blob.sync`): `put_blob`, `get_blob`,
  `stream_blob`, `head_blob`, `delete_blob` … Kimlik: Vercel'de depo projeye bağlanınca OIDC + `BLOB_STORE_ID`
  kendiliğinden; dışarıda `BLOB_READ_WRITE_TOKEN`.

### Neon PostgreSQL (ücretsiz plan)
Kaynak: https://neon.com/pricing, https://neon.com/docs/connect/connection-pooling,
https://vercel.com/docs/marketplace-storage

- Ücretsiz plan kalıcı, **kredi kartı istemiyor**. Proje başına 1 GB veri, ayda 100 CU-saat, 5 GB çıkış
  trafiği; 5 dk boşta kalınca uyur, ilk sorguda birkaç yüz ms'de uyanır. Kota bitince ay sonuna kadar durur.
- Havuzlu adres: uç nokta adına `-pooler` eklenir (PgBouncer, işlem kipi). Havuzda `SET`, `LISTEN/NOTIFY`,
  SQL düzeyinde `PREPARE`, oturum kilitleri yok. **Göçler (Alembic) doğrudan (havuzsuz) adresle** yapılır.
- Vercel Marketplace üzerinden bütün planlarda eklenebilir, adresleri ortam değişkeni olarak projeye yazar.

### Kart
- Vercel'e kayıt e-posta ya da GitHub ile; Hobby belgesinde kart istenmiyor, kart yalnız Pro'ya geçerken.
- Neon ücretsiz: kart yok. Blob Hobby: aşımda ücret değil kapanma.
- Hobby'de ekip üyesi eklenemez (proje tek kişinin hesabında durur).
- **Doğrulanamadı**: Vercel'in kullanım şartlarındaki "Hobby yalnız kişisel, ticari olmayan kullanım" maddesi
  (okunan belge sayfalarında geçmiyor, şartlar metnine bakılmadı). Ders projesi ticari değil; yine de bölümün
  gerçek kullanımı için şartlara senin bakman iyi olur.

## 2. Hobby'de kartsız yapılamayanlar (karar bekliyor)

### A. Zamanlanmış işler günde en çok bir kez
Bugün iki zamanlayıcı var: bildirim turu (5 dk'da bir: eksik mesajları, hatırlatmalar, gönderim) ve okuma
kuyruğu (60 sn'de bir; kota/servis hatasında yeniden deneme). Vercel Cron Hobby'de bunları yapamaz.

Seçenekler:
1. **Vercel Cron günde bir + istek içinde çalıştırma.** Yeni mesaj yazılınca hemen gönderilir (bugünkü
   `hemen_gonder` istekte çalışır); belge yüklenince okuma aynı istekte yapılır. Günlük hatırlatmalar sabah
   bir kez. Kota yüzünden bekleyen okumalar günde bir ya da biri siteye girince yeniden denenir.
   En basit, dış servis yok.
2. 1 + **dış ücretsiz zamanlayıcı** (ör. GitHub Actions `schedule`, en sık ~5 dk, gecikmeli; ya da
   cron-job.org) aynı korumalı uç noktayı `CRON_SECRET` ile sık çağırır. Kart yok ama Vercel dışı bir parça.
3. Pro plan (kartlı) — istenmiyor.

### B. Tarayıcıdan doğrudan Blob'a yükleme izni Python'da üretilemiyor
Seçenekler:
1. **Services ile küçük bir Node fonksiyonu** (`blob_izin/`, `@vercel/blob/client` `handleUpload`): izin
   vermeden önce FastAPI'ye oturum çerezini iletip "bu öğrenci bu başvuruya bu türde belge yükleyebilir mi"
   diye sorar; izin kısa ömürlü, yalnız PDF, en çok ayardaki MB. Yükleme bitince ön yüz FastAPI'ye "yüklendi"
   der; FastAPI Blob'dan okur, doğrular (PDF, boyut, özet), kendi adıyla yeniden yazar, ham dosyayı
   siler. Services Beta.
2. İzin jetonunu Python'da üretmek (JS SDK'nın HMAC biçimini taklit). Belgelenmemiş biçim; SDK değişirse kırılır.
   İlk tercih 1'di; canlıda 1 çalışmadığı için (aşağıda "Neden B-2'ye geçildi") **şimdi bu yol kullanılıyor**,
   biçim kütüphanenin kendisine karşı testle denetleniyor.
3. Yüklemeyi arka uçtan geçirmek: 4,5 MB üstü dosyalar (ayar 10 MB, defter 50 MB) yüklenemez.

### C. LibreOffice
Hobby'de kapsayıcı yok (yukarıda). Yapılabilir yol kartsız: **şablonların PDF hâli bir kez (yerelde,
LibreOffice'le) üretilip depoya konur; Vercel'de doldurma reportlab ile bu PDF'in üzerine yazı yerleştirerek
yapılır** (pypdf ile birleştirme). Docker yolunda bugünkü LibreOffice dönüşümü kalır, `PDF_URETICI=libreoffice
| bindirme` ile seçilir. Sınırı: Word'ün kendi satır kaydırması ve tablo büyümesi taklit edilemez; uzun yazılar
kutuya sığdırılır (küçültme/kaydırma). Görünüm "aynı şablon, aynı yerde yazı" olur, piksel piksel aynı değil.

### D. Belge okuma süresi
Arka plan iş parçacığı yok; okuma yükleme isteğinin içinde (en çok 300 sn) yapılır. Gemini yavaşsa ya da
ikinci bakış da çalışırsa öğrenci yüklemeden sonra bekler; süre aşılırsa belge "okuma bekliyor"da kalır, A'daki
yolla yeniden denenir.

### E. Büyük dosyaların indirilmesi
Cevap 4,5 MB sınırı akışta yok: hoca belgeyi arka uç üzerinden **akış olarak** indirir (Python SDK'da imzalı
bağlantı yok). Arka uç Blob'dan okur, akıtır; erişim kaydı bugünkü gibi yazılır.

## 3. Seçilen yol ve nasıl çalıştığı

Onaylanan yol: **A-1** (günde bir Cron + istekte çalıştırma), **B-1** (Node izin işlevi; canlıda çalışmadı,
**B-2**'ye geçildi), **C** (PDF bindirme), **D** ve **E**. Docker yolu hiç değişmedi: yeni ayarların hepsinin varsayılanı bugünkü davranıştır.

| Ayar | Docker (varsayılan) | Vercel | Ne değişir |
|---|---|---|---|
| `DEPOLAMA` | `yerel` (`veri/`) | `blob` | Belgeler Vercel Blob'un **özel** deposunda; herkese açık bağlantı yok |
| `ARKA_PLAN` | `zamanlayici` | `istek` | Okuma ve bildirim isteğin içinde; günlük iş Cron'la |
| `VERITABANI_HAVUZU` | `1` | `0` | İşlev bağlantı havuzu tutmaz (Neon'un havuzlu adresi zaten havuzlu) |
| `PDF_URETICI` | `libreoffice` | `bindirme` | Form PDF'i LibreOffice'siz üretilir |
| `TELEGRAM_YONTEMI` | `yoklama` | `webhook` | Telegram mesajları siteye gelir |

### Dosyalar
- `vercel.json`: iki "servis". `arka_uc` (Python, depo kökü, giriş `vercel_giris.py`) ve `on_yuz` (Vite,
  `frontend/`). `/api/...` arka uca, gerisi ön yüze gider. Tek adres: CORS yok, çerez aynı kökende. Günlük Cron: her gün 04:00 UTC (07:00 TR) civarı.
- `vercel_giris.py`: arka ucun Vercel'deki girişi. `backend/`'i Python yoluna ekler, `bos_formlar/` ve
  `docs/güncel_ayarlar.md` yollarını verir. Docker kullanmaz.
- `requirements.txt` (kökte): yalnız Vercel için; `backend/requirements.txt`'deki paketlerin **düz kopyası** +
  `vercel-blob`. Vercel'in ayrıştırıcısı `-r` ile dahil etmeyi ve ASCII dışı yorumu kabul etmedi
  (`PYTHON_REQUIREMENTS_PARSE_ERROR ... at position 110`: 110. bayt `-r` satırının başıydı). Bu yüzden kök
  dosyada `-r`, yorum, `[ek]`, ortam işareti ve `==x.*` yok: `uvicorn[standard]` → `uvicorn`, `psycopg[binary]`
  → `psycopg` + `psycopg-binary`, `==0.115.*` → `>=0.115,<0.116`. **`backend/requirements.txt`'e paket
  eklenir ya da sürümü değişirse kök dosya da elle güncellenir**; `test_vercel_gereksinimleri_backend_ile_ayni`
  paket adları ayrışırsa düşer (sürümleri denetlemez).
- `backend/app/depolama.py`: dosya saklama katmanı (`YerelDepo` / `BlobDepo`).
- `backend/app/yukleme_izni.py`, `backend/app/sunucusuz_api.py`: yükleme izni (fiş), Blob yükleme jetonu,
  yüklemeyi tamamlama, günlük iş, Telegram webhook uçları.
- `backend/app/formlar/bindirme.py` ve `bos_formlar/bindirme/`: LibreOffice'siz form PDF'i.
- `.env.vercel.ornek`: Vercel panelinde girilecek değişkenlerin listesi (gerçek değer yok).

### Belge yükleme (Vercel)
1. Ön yüz `POST /api/yukleme/hazirla` ile izin ister. Arka uç oturumu ve iş kurallarını (bu öğrenci bu
   başvuruya bu belgeyi şimdi yükleyebilir mi, en çok kaç MB) bugünkü kodla denetler; rastgele geçici bir ad
   (`gelen/…`) ve imzalı bir **fiş** verir (`JWT_GIZLI_ANAHTAR`'dan türetilen anahtarla HMAC).
2. Tarayıcı dosyayı `@vercel/blob/client` ile doğrudan Blob'a yükler (4,5 MB sınırı yok). Kütüphanenin
   istediği kısa ömürlü jetonu arka uç verir (`POST /api/yukleme/jeton`): yalnız oturumdaki kullanıcının
   geçerli fişi için, fişteki adla, fişteki boyut sınırıyla ve izin verilen türlerle (PDF, JPEG, PNG; kaynak
   belgede ayrıca DOCX/TXT/MD). Jeton `BLOB_READ_WRITE_TOKEN` ile imzalanır; bu değer tarayıcıya gitmez.
3. Ön yüz `POST /api/yukleme/tamamla` ile fişi geri gönderir. Arka uç dosyayı Blob'dan okur ve **bugünkü
   denetimlerin aynısından** geçirir (içerik imzası, boyut, form kimliği, okuma), kalıcı adıyla saklar,
   geçici dosyayı siler. Okuma aynı istekte yapılır (en çok 300 sn).
4. Yarım kalan geçici dosyaları günlük iş siler (24 saatten eskiler).

Belgeyi açmak bugünkü gibi `GET /api/belgeler/{id}/dosya` ile, yetki denetimi ve erişim kaydıyla olur; dosya
arka uçtan **akış** olarak gelir (4,5 MB cevap sınırı akışta yok). Dosyalar bugün Docker'da da diskte
şifresiz durur (TC ve IBAN veritabanında şifreli); Blob'da da öyle, Vercel depoyu kendisi şifreler.
Hiçbir belgenin herkese açık adresi yoktur.

### Neden B-2'ye geçildi (Node işlevi kaldırıldı)
Canlıda EK-1 yüklemesi `POST /api/blob/izin` → **405** verdi. Nedeni: `vercel.json` `/api/blob/...`'yu ön yüz
servisine (`on_yuz`, Vite) yönlendiriyordu; ön yüz servisinin kendi `/(.*)` → `/index.html` kuralı isteği
durağan `index.html`'e çevirdi, durağan dosyaya POST 405 döner. Node işlevi (`frontend/api/blob/izin.ts`) o
serviste hiç işlev olarak kurulmamıştı. Vercel'in Services belgesi (vercel.com/docs/services,
…/services/routing, …/services/config-reference) bir Vite servisinin kendi kökündeki `api/` klasörünü işlev
olarak kurduğunu **söylemiyor**; yalnız "seçilen servis 404 ya da 405 dönerse Vercel bunu istemciye döner,
sonraki yönlendirmeyi denemez" diyor. FastAPI'ye hiç gitmedi (FastAPI bilinmeyen yola 404 döner, 405 değil).

Seçenekler: (a) Node işlevini ayrı bir servis yapmak: belgede yalnız `express` gibi çatılar örnekleniyor,
tek dosyalık Node işlevi için giriş kuralı yazılı değil, Beta içinde bir belirsizlik daha; (b) yolu taşımak:
sorun yol değil, işlevin kurulmaması; (c) jetonu Python'da üretmek. **(c) seçildi**: tek çalışma zamanı, tek
servis, belgelenmemiş bir Services davranışına dayanmıyor; jeton ucu oturum çerezini doğrudan görüyor (fiş
başka hesaba verilmişse reddedilir); Node tarafının `JWT_GIZLI_ANAHTAR`'ı bilmesi gerekmiyor. Riski: jeton
biçimi Python SDK'da resmî bir işlev değil, `@vercel/blob`'un kodundan alındı. Bu yüzden
`frontend/testler/blob_jeton.test.ts` Python'un ürettiği örnek jetonu kütüphanenin kendi `handleUpload`'ının
ürettiğiyle **bayt bayt** karşılaştırır; `@vercel/blob` yükseltilince bu test çalıştırılmalı
(`cd frontend; node --test testler/blob_jeton.test.ts`).

### Günlük iş (Vercel Cron)
`GET /api/zamanlanmis/gunluk`: `Authorization: Bearer <CRON_SECRET>` ister (yanlışsa 401; `CRON_SECRET` boşsa
uç kapalıdır, 404). Sırayla: bekleyen bildirimler ve hatırlatmalar, yarıda kesilmiş okumaları sıraya geri
koyma (10 dk'dan eski "okunuyor"), sıradaki okumalar (en çok ~200 sn), eski geçici yüklemeleri silme.
Yeni mesaj, karar gibi bildirimler zaten isteğin içinde hemen gider; günlük iş yalnız hatırlatmalar ve
gecikmiş işler içindir.

## 4. Kurulum: yapmanız gerekenler (sırayla)

Gereken: GitHub'da bu depo, `vercel` dalı itilmiş (push sizde). Kart gerekmez.

### 4.1 Vercel hesabı ve proje
1. https://vercel.com/signup → **Hobby** → "Continue with GitHub".
2. https://vercel.com/new → **Import Git Repository** → bu depoyu seçin → **Import**.
3. "Configure Project" ekranında hiçbir şeyi değiştirmeyin (Root Directory: depo kökü `./`; çatı ve komutlar
   `vercel.json`'dan gelir). Ortam değişkenlerini şimdilik boş bırakıp **Deploy**. İlk dağıtım `main`'den
   yapıldığı için `vercel.json` yoktur ve site çalışmaz; sorun değil.
4. **Settings → Environments → Production → Branch Tracking** (eski arayüzde **Settings → Git → Production
   Branch**) → `vercel` yazın → Save. Cron yalnız üretim dağıtımında çalışır; bu yüzden üretim dalı `vercel`
   olmalı.

### 4.2 Veritabanı (Neon) ve dosya deposu (Blob)
1. Proje → **Storage** → **Create Database** → **Neon** → Free plan → bölge: **Frankfurt (eu-central-1)** →
   Create → projeye bağlayın (Production, Preview). Vercel `DATABASE_URL` (havuzlu) ve
   `DATABASE_URL_UNPOOLED` (doğrudan) değişkenlerini kendisi ekler.
2. Proje → **Storage** → **Create** → **Blob** → erişim: **Private** (sonradan değiştirilemez) → bölge: Frankfurt →
   Create → projeye bağlayın. `BLOB_READ_WRITE_TOKEN` kendiliğinden eklenir.

### 4.3 Ortam değişkenleri
**Settings → Environment Variables**: `.env.vercel.ornek`'teki her satırı **Production** için ekleyin
(`<...>` yerine gerçek değer). Üç anahtarı (`JWT_GIZLI_ANAHTAR`, `STAJ_SIFRELEME_ANAHTARI`, `CRON_SECRET`)
kendi bilgisayarınızda, örnek dosyadaki komutlarla üretin. `STAJ_SIFRELEME_ANAHTARI`'nın bir kopyasını
güvenli bir yerde saklayın: kaybolursa TC/IBAN okunamaz. `JWT_GIZLI_ANAHTAR` ve `STAJ_SIFRELEME_ANAHTARI`
ilk kullanımdan sonra değiştirilmemeli.

`DATABASE_URL`, `DATABASE_URL_UNPOOLED`, `BLOB_READ_WRITE_TOKEN` 4.2'de eklendi; elle yazmayın.

### 4.4 Şema ve ilk hesap (bir kez, kendi bilgisayarınızda)
Neon'un **doğrudan** adresi gerekir (havuzlu değil): Proje → Storage → veritabanı → **.env.local** sekmesi →
`DATABASE_URL_UNPOOLED` değeri (adreste `-pooler` geçmeyen). Docker Desktop açıkken depo klasöründe:

```powershell
docker compose run --rm --no-deps -e ORTAM=uretim -e "DATABASE_URL=<Neon doğrudan adres>" -e "BASKAN_EPOSTA=<başkanın e-postası>" backend sh -c "alembic upgrade head && python -m app.baslangic_verisi"
```

Bu komut tabloları kurar, dönem ayarlarını yükler ve **yalnız** `BASKAN_EPOSTA` adresiyle başkan hesabını açar
(üretimde uydurma hesap, sabit kod yok). Tekrar çalıştırmak zararsızdır. Şema sonradan değişirse (yeni
sürüm) aynı komut yeniden çalıştırılır. Diğer hocalar başkanın yönetim panelinden ya da:

```powershell
docker compose run --rm --no-deps -e ORTAM=uretim -e "DATABASE_URL=<Neon doğrudan adres>" backend python -m app.hesap_ekle uye <eposta> "<Ad Soyad>"
```

(PowerShell komut geçmişi adresi saklar; iş bitince `Clear-History` yazabilirsiniz.)

### 4.5 Dağıtım
`vercel` dalını GitHub'a itin. Vercel kendiliğinden dağıtır (Deployments sekmesinde "Ready"). Değişken
ekledikten ya da değiştirdikten sonra: Deployments → son dağıtım → **⋯ → Redeploy**.

### 4.6 Deneme
1. Site adresini açın → başkan e-postasıyla giriş kodu isteyin → kod e-postaya gelmeli (gelmezse 5. bölüm).
2. Yönetim paneli → **Test e-postası gönder**.
3. Bir öğrenci hesabıyla küçük bir PDF yükleyin (üretimde uydurma alan adı kapalı; izinli alan adından bir
   adres gerekir): yükleme çubuğu ilerlemeli, belge okunmuş olarak dönmeli.
4. Günlük işi elle deneyin:

```powershell
Invoke-RestMethod -Uri "https://<proje-adi>.vercel.app/api/zamanlanmis/gunluk" -Headers @{ Authorization = "Bearer <CRON_SECRET>" }
```

   Cevapta `bildirim`, `okunan`, `kesilen_okuma`, `silinen_gecici` görünür. Proje → **Settings → Cron Jobs**'ta
   iş listelenir; oradan **Run** ile de çalıştırılabilir.

### 4.7 Telegram (isteğe bağlı)
Değişkenlerde `BILDIRIM_TELEGRAM=telegram`, `TELEGRAM_YONTEMI=webhook`, `TELEGRAM_BOT_TOKEN`, `TELEGRAM_BOT_ADI`,
`TELEGRAM_WEBHOOK_GIZLI` (en az 16 karakter; harf, rakam, _ ve -) → Redeploy. Sonra bir kez, kendi
bilgisayarınızda:

```powershell
docker compose run --rm --no-deps -e "TELEGRAM_BOT_TOKEN=<bot jetonu>" -e "TELEGRAM_WEBHOOK_GIZLI=<aynı gizli değer>" -e "SITE_ADRESI=https://<proje-adi>.vercel.app" backend python -m app.bildirim.telegram_webhook kur
```

Aynı komutun sonu `durum` olursa son hatayı gösterir, `sil` olursa webhook'u kaldırır (Docker'daki yoklamaya
dönmek için).

### 4.8 Deneme modu (örnek hesaplar)

Sistemi e-posta kutusu olmadan her rolle denemek içindir. Vercel'de iki değişken ekleyip yeniden dağıtın:

| Değişken | Değer |
|---|---|
| `DEMO_MODU` | `1` |
| `DEMO_GIRIS_KODU` | `101010` (6 hane) |

Sonra demo verisini Neon'a kurun (kendi bilgisayarınızda, depo klasöründe; kod güncel olmalı). Adres,
`DATABASE_URL_UNPOOLED` değeridir; şifreleme anahtarı ve Blob jetonu Vercel'dekiyle **aynı** olmalıdır.

```powershell
docker compose run --build --rm --no-deps -e ORTAM=uretim -e DEPOLAMA=blob -e "DATABASE_URL=<Neon doğrudan adres>" -e "BLOB_READ_WRITE_TOKEN=<Blob jetonu>" -e "STAJ_SIFRELEME_ANAHTARI=<Vercel'deki anahtar>" backend python -m app.demo_verisi
```

Komut tekrar çalıştırılabilir: demo hesaplarının başvurularını, belgelerini ve sorularını silip yeniden
kurar; gerçek hesaplara ve başvurulara dokunmaz. Denemeler veriyi karıştırınca yeniden çalıştırmak yeter.

| Rol | Adres | Nasıl girilir |
|---|---|---|
| Komisyon başkanı | `demo-baskan@ornek.test` | Akademik / İdari personel |
| Komisyon üyesi | `demo-uye@ornek.test` | Akademik / İdari personel |
| Danışman | `demo-danisman@ornek.test` | Akademik / İdari personel |
| Staj bürosu | `demo-buro@ornek.test` | Akademik / İdari personel |
| Öğrenci | `demo-ogrenci@ornek.test`, numara `202313709991` | Öğrenci sekmesinde numarayla |

Bilinmesi gerekenler:

- Kod giriş ekranında herkese görünür. Bu yüzden demo hesapları yalnız demo kayıtlarını görür; ayarları,
  duyuruları, personel ve gerçek öğrenci hesaplarını değiştiremez. Sabit kod başka hiçbir hesapta geçmez.
- `demo-*@ornek.test` adreslerine hiçbir e-posta gönderilmez.
- Demo hesabıyla yüklenen belgeler gerçek okuma servisine gider (kota ve Blob alanı harcar).
- Kurulum, yoksa 2026 yaz dönemini, 2026 tatillerini ve iki **örnek** takvim tarihini (2025-2026 bahar
  bütünlemesi, 2026-2027 güz yarıyılı başlangıcı) ekler; bunlar komisyonun takvim ekranında görünür.
- Deneme bitince `DEMO_MODU` değişkenini silin ya da `0` yapıp yeniden dağıtın.

## 5. Sorun giderme

| Belirti | Neden / ne yapılır |
|---|---|
| Dağıtım "services" hatası veriyor | Services Beta. Build günlüğündeki iletiyi okuyun; `vercel.json` belgeye göre yazıldı ama Vercel'de denenmedi, Beta değişebilir. |
| `PYTHON_REQUIREMENTS_PARSE_ERROR` | Kökteki `requirements.txt`'de `-r`, yorum, `[ek]` ya da ASCII dışı karakter var; yalnız düz `paket>=x,<y` satırları olmalı (3. bölüm, Dosyalar). |
| Ana sayfa açılıyor, `/api/...` 404 | Arka uç servisi kurulmamış: build günlüğünde `arka_uc` servisinin Python kurulumuna bakın. `requirements.txt` kökte olmalı. |
| Arka uç açılışta "No module named app" | `vercel_giris.py` `backend/`'i yola ekler; `excludeFiles` `backend/app`'i dışlamamalı. |
| Giriş kodu gelmiyor | Vercel → Logs (1 saat saklanır) → SMTP satırları. Gmail uygulama şifresi 16 harf, boşluksuz; `SMTP_KULLANICI` tam adres. Gereksiz klasörüne bakın. |
| Her istek 500, günlükte veritabanı hatası | `DATABASE_URL` havuzlu adres (`-pooler`), `VERITABANI_HAVUZU=0` olmalı. Şema kurulmadıysa 4.4. |
| "prepared statement already exists" | `VERITABANI_HAVUZU=0` girilmemiş (havuzsuz kipte hazır sorgu kapalıdır). |
| Yüklemede `POST /api/blob/izin` → 405 | Eski sürüm: o yol artık yok, jetonu arka uç verir (`/api/yukleme/jeton`). Son sürümü dağıtın; tarayıcıda sayfayı yenileyin (eski JavaScript önbellekte kalmış olabilir). |
| Yüklemede "Yükleme sunucuda başarısız oldu" | Tarayıcı Ağ sekmesinde `POST /api/yukleme/jeton`'a bakın. **503**: `BLOB_READ_WRITE_TOKEN` yok, Blob deposu projeye bağlı değil (4.2) ya da bağlandıktan sonra yeniden dağıtılmadı. **403**: fiş süresi doldu ya da başka hesabın; dosyayı yeniden seçin. **405/404**: `vercel.json`'daki `/api/(.*)` yönlendirmesi arka uca gitmiyor. Jeton 200 ama Blob'a `PUT` hata veriyorsa depo Private değil ya da dosya türü/boyutu izin dışında. |
| Yüklemede "Sunucuya ulaşılamadı" | Gerçekten ağ hatası (tarayıcı çevrimdışı ya da istek hiç gitmedi); sunucu reddederse bu ileti çıkmaz. |
| Yükleme %100, sonra "dosya bulunamadı" | Blob deposu Private değil ya da başka bir depo bağlı. Private depo oluşturup bağlayın. |
| Belge "okuma bekliyor"da kalıyor | Gemini kotası ya da yavaşlığı. Günlük iş yeniden dener; hemen denemek için 4.6'daki komut. |
| Form PDF'inde "yeniden hazırlanmalı" hatası | `bos_formlar/*.docx` değişmiş. Docker'da `docker compose run --rm --no-deps backend python -m app.formlar.bindirme hazirla /veri/bindirme_cikti`, çıkanları `bos_formlar/bindirme/`'ye koyup commit'leyin. |
| Cron hiç çalışmıyor | Üretim dalı `vercel` mi (4.1), `CRON_SECRET` var mı? Hobby'de saat içinde herhangi bir dakikada, günde bir kez çalışır. |
| Kota aşıldı uyarısı | Hobby aşımda ücret almaz; Blob 30 gün kapanır, işlevler durur. Usage sekmesine bakın. |

## 6. Hobby'de sınırlı kalanlar

- **Zamanlanmış işler günde bir kez** (saat içinde rastgele dakikada, yeniden deneme yok). Hatırlatmalar sabah
  toplu gider; kota yüzünden bekleyen okumalar en geç ertesi gün ya da yeni bir yüklemeyle okunur. (Vercel'in
  yeni "Schedules" özelliği belgede Hobby'de 15 dakikada bir çalışabiliyor ve Cron Jobs'un yerini alacak;
  denenmedi, ileride `crons` ona taşınabilir.)
- **Okuma yüklemenin içinde**: öğrenci okuma bitene kadar bekler (çoğunlukla birkaç saniye, en çok 300 sn).
- **Çalışma günlükleri 1 saat** saklanır; erişim ve işlem kayıtları veritabanında olduğu için etkilenmez.
- **Kota**: Neon proje başına 1 GB, Blob 1 GB ve ayda 10.000 basit işlem; aşılırsa hizmet durur, ücret
  yok. Dönem sonunda eski belgeler arşivlenmeli.
- **PDF bindirme**: aynı şablon, aynı yerler, aynı yazı tipi; çok uzun yazılar kutuya sığsın diye küçültülür ya
  da kaydırılır (Word tabloyu büyütürdü). Karşılaştırma örneği:
  `docker compose run --rm --no-deps backend python -m app.formlar.bindirme_ornek /veri/bindirme_ornek`.
- **Takım üyesi yok**: Hobby projeyi tek hesap yönetir. Hobby koşulları "kişisel, ticari olmayan" kullanım
  içindir; ders projesi buna uyar, kurumda kalıcı kullanım için başkanın değerlendirmesi gerekir.
- Services ve Python çalışma zamanı Vercel'de **Beta**. Bu yapılandırma Vercel'e dağıtılarak denenmedi
  (hesap sizde); ilk dağıtımda build günlüğüne bakın.
