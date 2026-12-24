# Staj Yönetim Sistemi

Balıkesir Üniversitesi Bilgisayar Mühendisliği Bölümü için staj başvurusu, belge kontrolü ve komisyon
değerlendirmesi. Öğrenci staj belgelerini yükler, sistem belgeyi okuyup eksikleri bulur, komisyon yalnızca
tamamlanmış başvurulara bakar. Onay ve ret yalnızca komisyondadır.

Teknoloji: Python (FastAPI, SQLAlchemy, Alembic), PostgreSQL, React + TypeScript (Vite), pytest, Playwright,
Docker Compose.

## Çalıştırma (geliştirme)

`.env.example` dosyasını `.env` adıyla kopyalayıp `JWT_GIZLI_ANAHTAR` ve `POSTGRES_PASSWORD` değerlerini doldurun.

```
docker compose up --build
```

Site: http://localhost:5173. Testler: `docker compose run --rm backend pytest`.
Sunucuya kurulum: `docs/canliya_alma.md`.

## Giriş

Parola yoktur; e-postaya gelen tek kullanımlık kodla girilir. Öğrenci numarasını yazar ve kodun nereye
gideceğini seçer: okul e-postası (varsayılan) ya da kişisel e-posta. Komisyon üyeleri, danışmanlar ve staj bürosu
e-postayla girer; hesapları sunucuda komutla açılır. Personel hesabına isteğe bağlı kişisel e-posta eklenebilir;
giriş ekranına kurum ya da kişisel adres yazılır, kod yazılan adrese gider.

```bash
./sunucu/staj.sh hesap uye ad.soyad@balikesir.edu.tr "Ad Soyad" kisisel.adres@gmail.com
./sunucu/staj.sh hesap danisman kisisel.adres@gmail.com "Ad Soyad"     # yalnızca Gmail adresi olan hoca
./sunucu/staj.sh personel-eposta ad.soyad@balikesir.edu.tr kisisel.adres@gmail.com   # sonradan; "-" siler
```

Başkan kişisel e-postayı yönetim panelindeki "Personel e-postaları" kartından da değiştirir.

### Neden kişisel e-posta?

Okulun Microsoft 365 e-posta filtresi dışarıdan gelen doğrulama kodlarını bazı öğrencilerde Gereksiz klasörüne
atıyor ya da hiç teslim etmiyor (denendi). Bu yüzden öğrenci kodu kişisel e-postasına da isteyebilir. Okul
tarafı bir gönderici adresi verirse bu seçenek kapatılabilir (`KISISEL_EPOSTA_GIRISI=0` ya da yönetim paneli).

Önlemler:
- Okul e-postası varsayılandır ve her zaman kabul edilir.
- Bir numaraya ilk kez kişisel e-postayla girilince o adres numaraya bağlanır; başka bir kişisel adres kabul
  edilmez. Başkan yönetim panelinden sıfırlayabilir.
- Okul e-postasıyla hiç girmemiş öğrencinin başvurusu komisyonda "Okul e-postası doğrulanmadı" etiketiyle görünür.
- Islak imzalı EK-1 komisyona elden teslim edilir.
