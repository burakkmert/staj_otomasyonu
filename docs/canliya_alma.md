# Canlıya alma: adım adım (Google Cloud, Ubuntu 24.04, sslip.io)

Bu rehber kopyala-yapıştır içindir. `<...>` ile yazılanlar yer tutucudur; kendi değerinizle değiştirin
(`<` ve `>` işaretleri de silinir). Her adımın sonunda **✔ Bunu görmelisin** satırı vardır; görmüyorsanız
sonraki adıma geçmeyin, en alttaki **Sorun çıkarsa** bölümüne bakın.

Düzen: tek bir sunucu, önünde tek bir Caddy (HTTPS), arkasında iki proje (staj ve game jam).

```
İnternet ──80/443──> Caddy (sunucu/docker-compose.yml) ──ortak_ag──> staj-web, staj-backend ──> db
                                                        └─ortak_ag──> game jam servisi
```

Adresler (alan adı yok, sslip.io IP'yi adrese çevirir):
- Staj: `https://staj.<IP>.sslip.io`
- Game jam: `https://gamejam.<IP>.sslip.io`

Süre: yaklaşık 1 saat (derlemeler dahil).

---

## 0. Başlamadan önce (bilgisayarınızda)

Hazır olsun:
- Google Cloud hesabı ve faturalandırması açık bir proje (ücretsiz deneme kredisi de olur).
- Gmail **uygulama şifresi**: Google Hesabı → Güvenlik → 2 Adımlı Doğrulama **açık** →
  https://myaccount.google.com/apppasswords → ad: `staj` → çıkan 16 harfi bir yere not edin.
- Gemini API anahtarı: https://aistudio.google.com → Get API key.
- Komisyon başkanının gerçek e-posta adresi.

Yerel commitleri GitHub'a gönderin (sunucu kodu GitHub'dan çeker):

```powershell
git push
```

✔ **Bunu görmelisin:** GitHub'da depoda `sunucu/` klasörü ve `.env.uretim.ornek` dosyası görünür.

---

## 1. Sabit dış IP ayırma

Google Cloud konsolu (https://console.cloud.google.com) → üstten projeyi seçin →
sol menü **VPC network → IP addresses** (VPC ağı → IP adresleri) → **Reserve external static IP address**
(Harici statik IP adresi ayır):

| Alan | Seçim |
|---|---|
| Name | `staj-ip` |
| Network Service Tier | Premium |
| IP version | IPv4 |
| Type | **Regional** (Bölgesel) |
| Region | `europe-west3 (Frankfurt)` |
| Attached to | None (makineyi oluştururken bağlanacak) |

**Reserve** (Ayır) düğmesine basın.

✔ **Bunu görmelisin:** listede `staj-ip` ve yanında bir IP (ör. `34.x.x.x`). Bu IP'yi not edin; rehberde
`<IP>` diye geçen her yer bu.

---

## 2. Sanal makineyi oluşturma

Sol menü **Compute Engine → VM instances** (VM örnekleri) → **Create instance** (Örnek oluştur).
(İlk kez açılıyorsa "Compute Engine API"yi **Enable** ile etkinleştirin, 1-2 dakika sürer.)

**Machine configuration** (Makine yapılandırması):

| Alan | Seçim |
|---|---|
| Name | `staj-sunucu` |
| Region | `europe-west3 (Frankfurt)` — **IP ile aynı bölge olmalı** |
| Zone | herhangi biri (ör. `europe-west3-a`) |
| Machine family | General purpose → **E2** |
| Machine type | **e2-standard-2** (2 vCPU, 8 GB) |

**OS and storage** (İşletim sistemi ve depolama) → **Change** (Değiştir):

| Alan | Seçim |
|---|---|
| Operating system | **Ubuntu** |
| Version | **Ubuntu 24.04 LTS** (x86/64, amd64) — "Minimal" ya da "Arm64" olanı **değil** |
| Boot disk type | Balanced persistent disk |
| Size (GB) | **30** |

**Select** ile kapatın.

**Networking** (Ağ iletişimi):
- **Firewall:** ☑ **Allow HTTP traffic** ve ☑ **Allow HTTPS traffic** (HTTP ve HTTPS trafiğine izin ver).
- **Network interfaces** → `default` satırını açın → **External IPv4 address** → `staj-ip`'yi seçin → **Done**.

En alttaki **Create** (Oluştur) düğmesine basın.

✔ **Bunu görmelisin:** VM listesinde `staj-sunucu` yanında yeşil tik; **External IP** sütununda 1. adımdaki IP.

---

## 3. Güvenlik duvarında HTTP ve HTTPS'i doğrulama

2. adımdaki iki kutu kuralları kendisi açar; yine de bakın: sol menü **VPC network → Firewall**
(VPC ağı → Güvenlik duvarı).

✔ **Bunu görmelisin:** şu üç kural, hepsi **Allow** ve **Ingress**:
- `default-allow-http` — `tcp:80` — Targets: `http-server`
- `default-allow-https` — `tcp:443` — Targets: `https-server`
- `default-allow-ssh` — `tcp:22`

İlk ikisi yoksa: **Create firewall rule** → Name `allow-http-https`, Targets: **All instances in the network**,
Source IPv4 ranges `0.0.0.0/0`, Protocols and ports → **Specified** → TCP: `80,443` → **Create**.

---

## 4. Sunucuya bağlanma (tarayıcıda SSH)

**Compute Engine → VM instances** → `staj-sunucu` satırındaki **SSH** düğmesi → açılan pencerede
**Authorize** (Yetkilendir).

✔ **Bunu görmelisin:** siyah bir terminal ve `<kullanici-adiniz>@staj-sunucu:~$` satırı.

Bundan sonraki bütün komutlar bu pencereye yapıştırılır (sağ tık → Yapıştır ya da Ctrl+V).

---

## 5. Repoyu çekme (özel repo: salt okunur deploy key)

**5.1 Sunucuda anahtar üretin** (parolasız; yalnızca bu repoyu okuyabilecek):

```bash
ssh-keygen -t ed25519 -C "staj-sunucu" -f ~/.ssh/staj_deploy -N ""
cat >> ~/.ssh/config <<'EOF'
Host github-staj
  HostName github.com
  User git
  IdentityFile ~/.ssh/staj_deploy
  IdentitiesOnly yes
EOF
chmod 600 ~/.ssh/config
ssh-keyscan github.com >> ~/.ssh/known_hosts 2>/dev/null
cat ~/.ssh/staj_deploy.pub
```

Son komutun yazdığı `ssh-ed25519 AAAA... staj-sunucu` satırının **tamamını** kopyalayın.

**5.2 GitHub'a ekleyin:** GitHub'da reponuz → **Settings** → **Deploy keys** → **Add deploy key**:
- Title: `staj-sunucu`
- Key: kopyaladığınız satır
- ☐ **Allow write access** — **işaretlemeyin** (salt okunur)
- **Add key**

**5.3 Deneyin ve çekin:**

```bash
ssh -T github-staj
sudo mkdir -p /opt/staj && sudo chown "$USER": /opt/staj
git clone git@github-staj:<github-kullanici-adi>/<repo-adi>.git /opt/staj
cd /opt/staj && ls
```

✔ **Bunu görmelisin:** `ssh -T` için `Hi <github-kullanici-adi>/<repo-adi>! You've successfully authenticated,
but GitHub does not provide shell access.`; `ls` çıktısında `backend  docker-compose.prod.yml  docs  frontend  sunucu ...`.

---

## 6. Sunucuyu hazırlama (`kur.sh`)

Sistem güncellemesi, 4 GB swap, Docker, güvenlik duvarı (22, 80, 443), ortak Docker ağı ve ortak Caddy.
E-posta, Let's Encrypt'in sertifika uyarıları içindir (kendi adresiniz):

```bash
cd /opt/staj
sudo bash sunucu/kur.sh <sizin-eposta-adresiniz>
```

5-10 dakika sürer. Bittiğinde **SSH penceresini kapatıp yeniden açın** (4. adımdaki SSH düğmesi; docker
izni ancak yeni pencerede geçerli olur), sonra:

```bash
cd /opt/staj && docker ps --format '{{.Names}}  {{.Status}}' && cat sunucu/.env
```

✔ **Bunu görmelisin:** betiğin sonunda `Sunucu hazır.` ve `Staj adresi: https://staj.<IP>.sslip.io`;
yeni pencerede `caddy-caddy-1  Up ...` ve `SUNUCU_IP=<IP>` (1. adımdaki IP).
Betik "Çekirdek güncellendi" derse: `sudo reboot`, 1 dakika bekleyip SSH'yi yeniden açın.

---

## 7. `.env` dosyasını oluşturma

```bash
cd /opt/staj
cp .env.uretim.ornek .env && chmod 600 .env
./sunucu/staj.sh anahtar-uret
```

`anahtar-uret` üç satır yazar (`POSTGRES_PASSWORD=...`, `JWT_GIZLI_ANAHTAR=...`, `STAJ_SIFRELEME_ANAHTARI=...`).
Pencerede açık kalsın. Şimdi dosyayı açın:

```bash
nano .env
```

Şu satırları doldurun (`<...>` kalmasın):

| Satır | Değer |
|---|---|
| `SITE_ADRESI` | `https://staj.<IP>.sslip.io` |
| `POSTGRES_PASSWORD`, `JWT_GIZLI_ANAHTAR`, `STAJ_SIFRELEME_ANAHTARI` | `anahtar-uret`'in yazdığı satırlar |
| `BASKAN_EPOSTA` | komisyon başkanının e-postası |
| `SMTP_KULLANICI` | uygulama şifresini aldığınız Gmail adresi |
| `SMTP_SIFRE` | 16 harfli uygulama şifresi, **boşluksuz** |
| `STAJ_GEMINI_KEY` | Gemini API anahtarı |
| `KOMISYON_YANIT_ADRESI_KULLAN` | `0` (Reply-To eklenmez) |
| `EPOSTA_HTML` | `0` (yalnızca düz metin) |

Son iki satır okulun e-posta filtresine takılma ihtimalini azaltır; dosyada `KOMISYON_YANIT_ADRESI_KULLAN=1`
yazıyorsa `0` yapın:

```
KOMISYON_YANIT_ADRESI_KULLAN=0
EPOSTA_HTML=0
```

Gmail satırları hazırdır (`smtp.gmail.com`, `587`, `SMTP_TLS=1`); değiştirmeyin. `KOMISYON_EPOSTA` hazır
(`ceng@balikesir.edu.tr`). Kaydetmek: **Ctrl+O**, **Enter**; çıkmak: **Ctrl+X**.

Unutulan yer tutucu kaldı mı:

```bash
grep -n "<" .env | grep -v ":#"
```

✔ **Bunu görmelisin:** son komut **hiçbir şey yazmaz**.

> `POSTGRES_PASSWORD`'ı projeyi ilk başlattıktan sonra değiştirmeyin: veritabanı ilk açılışta bu parolayla kurulur.
> Hemen ardından 12. bölümdeki **şifreleme anahtarı yedeğini** alın.

---

## 8. Projeyi başlatma

```bash
./sunucu/staj.sh baslat
```

İlk derleme 5-10 dakika sürer (ön yüz derlemesi ve LibreOffice). Sonra 1-2 dakika bekleyip:

```bash
./sunucu/staj.sh saglik
```

✔ **Bunu görmelisin:**
- `backend   Up ... (healthy)`, `db   Up ... (healthy)`, `web   Up ...`
- `{'durum': 'çalışıyor', 'ortam': 'uretim', 'bugun': '<bugünün tarihi>'}`
- `Üretim ayarları: sorun yok.`
- `200 https://staj.<IP>.sslip.io/api/saglik`
- `SONUÇ: her şey yolunda.`

Dış adres ilk seferde hata verirse sertifika alınıyordur; 1 dakika sonra `saglik`'i tekrarlayın.
`HATA:` satırı varsa yazdığı `.env` satırını düzeltip `./sunucu/staj.sh baslat`.

---

## 9. Hesapları açma

Başkan hesabı `BASKAN_EPOSTA`'dan ilk açılışta kendiliğinden açılır (uydurma hesap açılmaz). Diğer hocalar:

```bash
./sunucu/staj.sh hesap uye <ad.soyad>@balikesir.edu.tr "<Ad Soyad>" <kisisel.adres>@gmail.com
./sunucu/staj.sh hesap danisman <ad.soyad>@balikesir.edu.tr "<Ad Soyad>"
./sunucu/staj.sh hesap buro <ad.soyad>@balikesir.edu.tr "<Ad Soyad>"
./sunucu/staj.sh hesap uye <kisisel.adres>@gmail.com "<Ad Soyad>"      # yalnızca Gmail adresi olan hoca
```

Son değer (kişisel e-posta) isteğe bağlıdır. Yazılırsa hoca giriş ekranında kurum ya da kişisel adresini yazabilir;
kod yazdığı adrese gider (okulun sunucusu otomatik postaları geri çevirebiliyor). Sonradan eklemek, değiştirmek ya
da silmek:

```bash
./sunucu/staj.sh personel-eposta <ad.soyad>@balikesir.edu.tr <kisisel.adres>@gmail.com
./sunucu/staj.sh personel-eposta <ad.soyad>@balikesir.edu.tr -        # siler
```

Başkan da yönetim panelindeki "Personel e-postaları" kartından görür ve değiştirir (her değişiklik kayda geçer).

Başkanı sonradan değiştirmek ya da ikinci başkan eklemek: `./sunucu/staj.sh baskan <eposta> "<Ad Soyad>" [kişisel]`.
Hoca hesabı istenen adresle açılabilir (yalnızca Gmail adresi de olur); `IZINLI_ALAN_ADLARI` dışındaki bir adresle
yalnızca bu komutla açılmış hesap girebilir. Öğrenci hesabı ilk girişte kendiliğinden açılır.

Kod bir hocaya hiç ulaşmıyorsa (acil durum): `./sunucu/staj.sh kod-uret <eposta>`. Sunucu 30 dakika geçerli, tek
kullanımlık bir kod yazar, e-posta göndermez; üretildiği kayda geçer. Kişi giriş ekranında her zamanki gibi
"Doğrulama kodu gönder"e basar ve bu kodu yazar.

✔ **Bunu görmelisin:** her komut için `<eposta> hesabı açıldı (uye).` gibi bir satır (kişisel e-posta
yazıldıysa `Kişisel e-posta: <adres>.` da).

---

## 10. Test e-postası

```bash
./sunucu/staj.sh eposta-dene <kendi-eposta-adresiniz>
```

✔ **Bunu görmelisin:** `Deneme e-postası gönderildi: ... (SMTP smtp.gmail.com:587 (STARTTLS))` ve birkaç saniye
içinde gelen kutunuzda "Staj Yönetim Sistemi: deneme e-postası" (gelmezse Spam klasörüne bakın).

---

## 11. Telefonda deneme

1. Telefonun tarayıcısında `https://staj.<IP>.sslip.io` adresini açın.
   ✔ Adres çubuğunda kilit simgesi; "güvenli değil" uyarısı yok.
2. Giriş türü **Akademik / İdari personel** → başkanın e-postası → **Doğrulama kodu gönder**. Kod başkanın
   e-postasına gelir (terminale yazılmaz) → kodu yazıp **Giriş yap**.
   ✔ Kodla girilir, menüde **Yönetim paneli** görünür. Panelde **E-posta ayarlarını dene** de çalışır.
3. Çıkış yapıp giriş türü **Öğrenci** → kendi öğrenci numaranız → kod `<numara>@ogr.balikesir.edu.tr` kutusuna gelir.
   ✔ İlk girişte profil formu açılır.
4. Uygulama gibi kullanmak: Android Chrome'da menü → **Ana ekrana ekle**; iPhone Safari'de Paylaş →
   **Ana Ekrana Ekle**.
   ✔ Ana ekranda simge; açınca adres çubuğu olmadan açılır.

Sonra yedeği bir kez elle alın ve her gece kendiliğinden alınsın:

```bash
./sunucu/staj.sh yedek
(crontab -l 2>/dev/null; echo '15 3 * * * /opt/staj/sunucu/staj.sh yedek >> $HOME/yedek/yedek.log 2>&1') | crontab -
crontab -l
```

✔ **Bunu görmelisin:** `Yedek alındı: /home/<kullanici>/yedek/staj (...)` ve `crontab -l` çıktısında `15 3 * * *` satırı.

---

## 12. Şifreleme anahtarının yedeği (HEMEN yapın)

`STAJ_SIFRELEME_ANAHTARI` öğrencilerin TC kimlik no ve IBAN'ını şifreler. **Kaybolursa ya da değişirse bu
bilgiler bir daha okunamaz**; sunucu silinirse anahtar da gider.

1. Anahtarı bir kez ekrana yazdırın:

   ```bash
   grep '^STAJ_SIFRELEME_ANAHTARI=' /opt/staj/.env
   ```

2. Değeri bir **parola yöneticisine** kaydedin (Bitwarden, 1Password ya da Google Parola Yöneticisi;
   kayıt adı: "staj sifreleme anahtari"). Mümkünse `.env`'in tamamını da aynı yerde "güvenli not" olarak
   saklayın (`cat /opt/staj/.env` → kopyala); sunucu kaybolursa her şey bununla geri kurulur.
3. İkinci kopya: kâğıda yazıp kapalı bir zarfta güvenli bir yerde tutun.
4. **Koymayın:** GitHub'a, e-postaya, WhatsApp/Telegram'a, ekran görüntüsüne ve **yedeklerle aynı yere**
   (yedek çalınırsa anahtarsız TC/IBAN okunamaz; ikisi birlikteyse okunur).
5. Doğrulama: parola yöneticisindeki değerle `grep` çıktısının aynı olduğuna bakın. SSH penceresini temizleyin: `clear`.

Yedekleri sunucunun dışına almak için (bilgisayarınızda, gcloud kuruluysa):
`gcloud compute scp --recurse staj-sunucu:~/yedek/staj ./staj_yedek --zone <bolge-a>` — ya da SSH
penceresinin sağ üstündeki dişli → **Download file** ile tek tek.

---

## 13. Game jam sitesini ekleme

Ortak Caddy ve `ortak_ag` hazır; game jam projesi yalnızca bu ağa katılır, dışarıya port açmaz.

**13.1 Repoyu çekin** (o repo için ayrı deploy key; GitHub aynı anahtarı iki repoda kabul etmez):

```bash
ssh-keygen -t ed25519 -C "gamejam-sunucu" -f ~/.ssh/gamejam_deploy -N ""
cat >> ~/.ssh/config <<'EOF'
Host github-gamejam
  HostName github.com
  User git
  IdentityFile ~/.ssh/gamejam_deploy
  IdentitiesOnly yes
EOF
cat ~/.ssh/gamejam_deploy.pub
```

Çıkan satırı game jam reposunun **Settings → Deploy keys**'ine (yazma izni olmadan) ekleyin, sonra:

```bash
sudo mkdir -p /opt/gamejam && sudo chown "$USER": /opt/gamejam
git clone git@github-gamejam:<github-kullanici-adi>/<gamejam-repo-adi>.git /opt/gamejam
```

**13.2 O projenin `docker-compose` dosyasında** (sunucudaki kopyada ya da reposunda):
- Web servisinden `ports:` satırlarını kaldırın (80/443'ü yalnızca ortak Caddy tutar).
  Varsa projenin kendi Caddy/nginx'i HTTPS yapmasın; düz HTTP dinlesin.
- Web servisini ortak ağa katın ve ağda çakışmayan bir ad verin:

  ```yaml
  services:
    <web-servisi>:
      networks:
        default:
        ortak:
          aliases: [gamejam-web]
  networks:
    ortak:
      external: true
      name: ortak_ag
  ```

- ClamAV bellek ister (1,5-3 GB): ClamAV servisine `mem_limit: 3g` koyun; sunucuda 8 GB + 4 GB swap var.

Projeyi o projenin kendi talimatıyla başlatın (ör. `cd /opt/gamejam && docker compose up -d --build`).

**13.3 Caddy'ye ekleyin:**

```bash
nano /opt/staj/sunucu/Caddyfile
```

En alttaki "Game jam sitesi" bloğunda satır başlarındaki `# ` işaretlerini kaldırın ve `GAMEJAM_SERVISI:PORT`
yerine `gamejam-web:<web servisinin içerideki portu>` yazın (ör. `gamejam-web:3000`; o projenin compose
dosyasında `ports:`'un sağ tarafı ya da `EXPOSE` satırı). Kaydedip:

```bash
cd /opt/staj && ./sunucu/staj.sh caddy-yenile
```

✔ **Bunu görmelisin:** `Valid configuration`, `Caddy yeniden açıldı.`; 1 dakika içinde
`https://gamejam.<IP>.sslip.io` kilit simgesiyle açılır.

> Not: `sunucu/Caddyfile` staj reposunda durur. Sunucuda değiştirdiyseniz aynı değişikliği bilgisayarınızda da
> yapıp commitleyin; yoksa `guncelle` sırasında `git pull` "local changes would be overwritten" der
> (çözüm: `git stash && ./sunucu/staj.sh guncelle && git stash pop`).

---

## 14. Sonraki günler: kısa komutlar

```bash
cd /opt/staj
./sunucu/staj.sh yardim         # bütün komutlar
./sunucu/staj.sh saglik         # her şey yolunda mı
./sunucu/staj.sh gunluk         # arka ucun günlüğü (Ctrl+C ile çık); web: gunluk web
./sunucu/staj.sh guncelle       # bilgisayardan git push yaptıktan sonra: çek, derle, başlat, kontrol et
./sunucu/staj.sh yedek          # elle yedek (~/yedek/staj)
./sunucu/staj.sh geri-yukle ~/yedek/staj/veritabani_<zaman>.dump ~/yedek/staj/veri_<zaman>.tar.gz
./sunucu/staj.sh push-anahtari  # isteğe bağlı: "bu cihazda bildirim" için VAPID anahtarları
./sunucu/staj.sh kod-uret <eposta>  # acil durum: 30 dakikalık giriş kodu ekrana (e-posta gitmez)
./sunucu/staj.sh hesap uye <eposta> "<Ad Soyad>" [kişisel]   # hoca hesabı (kişisel e-posta isteğe bağlı)
./sunucu/staj.sh personel-eposta <eposta> <kişisel|->        # hocanın kişisel e-postası (- siler)
./sunucu/staj.sh caddy-gunluk   # sertifika sorunları
```

---

## Neden kişisel e-posta?

Okulun Microsoft 365 e-posta filtresi dışarıdan (Gmail SMTP) gelen doğrulama kodlarını bazı öğrencilerde
Gereksiz klasörüne atıyor, bazılarında hiç teslim etmiyor (denendi; Reply-To'suz ve yalnızca düz metinle de).
Kişisel adreslere (Gmail vb.) sorunsuz gidiyor. Bu yüzden öğrenci giriş ekranında kodu okul e-postası yerine
kişisel e-postasına da isteyebilir (`KISISEL_EPOSTA_GIRISI=1`, panelden de açılıp kapanır).

Önlemler: okul e-postası varsayılan ve her zaman kabul edilir; bir numaraya bağlanan kişisel adres sonra
değiştirilemez (başkan panelden sıfırlar); okul e-postasıyla hiç girmemiş öğrencinin başvurusu komisyonda
"Okul e-postası doğrulanmadı" etiketiyle görünür; ıslak imzalı EK-1 elden teslim edilir. Okul bir gönderici
adresi (ör. bölümün kendi SMTP hesabı) verirse bu ayar kapatılabilir.

Okulun sunucusu otomatik postaları hocaların kurum adresinden de geri çevirebiliyor. Bu yüzden personel hesabına
isteğe bağlı bir kişisel e-posta eklenir (`hesap ... [kişisel]`, `personel-eposta` ya da yönetim paneli). Hoca giriş
ekranına kurum ya da kişisel adresini yazar, kod yazılan adrese gider; e-posta bildirimleri de kişisel adrese
gider. Kayıtlı olmayan bir adres yazılırsa davranış değişmez.

---

## Sorun çıkarsa: 5 yaygın hata

**1. Tarayıcı "bağlantı güvenli değil" diyor ya da site hiç açılmıyor (sertifika alınamadı).**
`./sunucu/staj.sh caddy-gunluk` → `obtaining certificate` satırlarına bakın.
- `connection refused` / `timeout`: 80 ve 443 dışarıdan kapalı. 3. adımdaki kuralları ve makinenin
  **Allow HTTP/HTTPS traffic** kutularını kontrol edin (VM → Edit → Networking).
- `rateLimited` / `too many certificates`: sslip.io'nun ortak sınırı doldu. Caddy kendiliğinden yeniden dener
  (ve ikinci sağlayıcı ZeroSSL'e geçer); 10-60 dakika bekleyin. `caddy_veri` birimini **silmeyin**.
- Adres yanlış IP'ye gidiyor: `cat sunucu/.env` → `SUNUCU_IP` 1. adımdaki IP mi? Değilse düzeltip
  `./sunucu/staj.sh caddy-yenile`.

**2. Giriş kodu e-postası gelmiyor.**
`./sunucu/staj.sh eposta-dene <adresiniz>` çalıştırın:
- `SMTPAuthenticationError`: uygulama şifresi yanlış ya da boşluklu, 2 Adımlı Doğrulama kapalı, ya da
  `SMTP_KULLANICI` şifreyi aldığınız hesap değil. `.env`'i düzeltip `./sunucu/staj.sh baslat`.
- `E-posta ayarlı değil`: `BILDIRIM_EPOSTA=smtp` ve `SMTP_SUNUCU=smtp.gmail.com` satırlarına bakın.
- "gönderildi" diyor ama gelmiyor: Spam klasörü; okul adresleri dış Gmail'i birkaç dakika geciktirebilir.
Giriş kodu güvenlik gereği terminale **yazılmaz**; `./sunucu/staj.sh gunluk` yalnızca hatanın türünü gösterir.

**3. Sayfada `502 Bad Gateway`.**
Caddy çalışıyor ama proje cevap vermiyor. `./sunucu/staj.sh durum` → `backend` `healthy` değilse
`./sunucu/staj.sh gunluk`. Sık nedenler: ilk açılış henüz bitmedi (2 dakika bekleyin);
`.env`'de eksik değer (`POSTGRES_PASSWORD .env içinde olmalı`); `network ortak_ag ... could not be found`
→ `sudo bash sunucu/kur.sh` yeniden (ağı kurar, bozmaz) ve `./sunucu/staj.sh baslat`.

**4. `permission denied while trying to connect to the Docker daemon socket`.**
`kur.sh`'den sonra SSH penceresi yeniden açılmadı. Pencereyi kapatıp SSH düğmesiyle yeniden açın
(ya da bir kerelik `newgrp docker`).

**5. Günlükte `password authentication failed for user "staj"`.**
`POSTGRES_PASSWORD` ilk başlatmadan sonra değiştirilmiş; veritabanı eski parolayı bekliyor. `.env`'deki
eski değeri geri yazın (parola yöneticisindeki `.env` kopyası) ve `./sunucu/staj.sh baslat`.
Henüz hiç gerçek veri yoksa veritabanını sıfırdan kurmak da olur — **bütün veriyi siler**:
`docker compose -f docker-compose.prod.yml down -v && ./sunucu/staj.sh baslat`.

Diğer: derleme sırasında `Killed` → bellek yetmedi; `free -h` ile swap'ın açık olduğuna bakın (`kur.sh`
yeniden çalıştırılabilir), game jam'i derleme süresince durdurun. `git clone` için
`Permission denied (publickey)` → 5.2'deki deploy key eklenmemiş ya da `github-staj` yerine `github.com` yazılmış.
