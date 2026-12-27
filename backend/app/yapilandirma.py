"""Ortam değişkenleri (.env) buradan okunur. Gizli bilgi koda yazılmaz."""

from datetime import date
from email.utils import parseaddr
from functools import lru_cache

from pydantic import SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# E-postanın From satırında adresin önündeki görünen ad
GORUNEN_AD = "Staj Yönetim Sistemi"


class Yapilandirma(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    ortam: str = "gelistirme"
    database_url: str = "postgresql+psycopg://staj:staj@localhost:5433/staj"
    # Anahtarlar SecretStr: yazdırılınca ya da günlüğe düşünce '**********' görünür.
    staj_claude_key: SecretStr = SecretStr("")
    staj_gemini_key: SecretStr = SecretStr("")
    staj_openrouter_key: SecretStr = SecretStr("")
    # TC kimlik no ve IBAN'ı veritabanında şifreleyen anahtar (app.sifreleme)
    staj_sifreleme_anahtari: SecretStr = SecretStr("")
    # Okuma sağlayıcısı: gemini, anthropic (eski adı claude), openrouter, ollama (yerel) ya da sahte
    okuma_saglayici: str = "gemini"
    okuma_modeli: str = "gemini-3.5-flash-lite"
    # Boşsa modelin varsayılanı kullanılır (minimal, low, medium, high)
    okuma_dusunme_seviyesi: str = ""
    # Görüntü çözünürlüğü: low, medium, high, ultra_high (PDF'te en çok high); boşsa model varsayılanı
    okuma_cozunurlugu: str = "high"
    # Bedava katmanın dakikalık sınırı için iki okuma arasında beklenecek süre (saniye)
    okuma_bekleme_sn: float = 15.0
    # Arka plan okuma: zamanlayıcı açık mı (testlerde kapalı), kuyruğa kaç saniyede bir bakılır,
    # "okuma bekliyor" belgesi kaç dakika sonra yeniden denenir
    okuma_zamanlayici: bool = True
    okuma_kuyruk_aralik_sn: int = 60
    okuma_yeniden_deneme_dk: int = 10
    # Yerel model (isteğe bağlı; OKUMA_SAGLAYICI=ollama ile seçilir, docs/kurulum.md "Yerel model").
    # OKUMA_MODELI yerine OLLAMA_MODEL kullanılır; soru-cevap modeli boşsa okuma modeliyle aynıdır.
    # Zaman aşımı uzun: görsel model ekran kartı olmadan bir sayfayı dakikalarca okuyabilir.
    ollama_adres: str = "http://ollama:11434"
    ollama_model: str = "qwen2.5vl:3b"
    ollama_sohbet_model: str = ""
    ollama_zaman_asimi_sn: float = 900.0
    ollama_sohbet_zaman_asimi_sn: float = 120.0
    # PDF sayfaları ve fotoğraflar bu genişlikte görüntüye çevrilir; bağlam (num_ctx) görüntüleri almalı
    ollama_goruntu_genisligi: int = 1024
    ollama_baglam: int = 16384
    # Soru-cevap (app/sohbet). Sağlayıcı ve model belge okuyucusuyla aynı: OKUMA_SAGLAYICI, OKUMA_MODELI.
    # Kaynak dosya; kapsayıcıda docs/ klasörü /docs olarak bağlanır
    sohbet_kaynak_dosyasi: str = "../docs/güncel_ayarlar.md"
    # Teknik değerler (19 Aralık 2026, kullanıcı): soru en çok 500 karakter, modele en çok 4 parça,
    # girişsiz sorularda IP başına dakikada 5 soru. Arama eşiği testle seçildi (docs/durum.md).
    sohbet_soru_en_uzun: int = 500
    sohbet_parca_sayisi: int = 4
    sohbet_dakikada_soru: int = 5
    sohbet_arama_esigi: float = 0.5
    # Benzer soru: onaylı bir sorunun sözcüklerinin en az bu oranı yeni soruda geçerse modele "aynı mı?" diye
    # sorulur; modele en çok bu kadar onaylı soru gider.
    sohbet_benzer_esigi: float = 0.5
    sohbet_benzer_sayisi: int = 5
    # Bildirim (app/bildirim; docs/kurulum.md). E-posta: gunluk (geliştirme: gönderilmez, kayda ve
    # terminale yazılır), smtp ya da sahte (testler). SMTP seçili ama sunucu boşsa günlüğe yazılır.
    # Telegram: telegram ya da sahte. Bu cihazda bildirim: kapali, webpush (VAPID anahtarları gerekir) ya da sahte.
    # WhatsApp ve Teams'e gönderim yok (hoca_kararlari 9. bölüm).
    bildirim_eposta: str = "gunluk"
    bildirim_telegram: str = "sahte"
    bildirim_push: str = "kapali"
    vapid_genel_anahtar: str = ""
    vapid_gizli_anahtar: SecretStr = SecretStr("")
    # Boşsa "mailto:" + KOMISYON_EPOSTA kullanılır (vapid_iletisim_adresi)
    vapid_iletisim: str = ""
    telegram_bot_token: SecretStr = SecretStr("")
    telegram_bot_adi: str = ""
    # Telegram bağlama kodu kaç dakika geçerli (19 Aralık 2026, kullanıcı)
    telegram_kod_dk: int = 10
    smtp_sunucu: str = "localhost"
    smtp_port: int = 1025
    smtp_kullanici: str = ""
    smtp_sifre: SecretStr = SecretStr("")
    smtp_tls: bool = False          # 587: STARTTLS
    smtp_ssl: bool = False          # 465: baştan şifreli bağlantı
    # From satırının adresi her zaman SMTP_KULLANICI'dır (Gmail ve okulun Microsoft 365'i başka gönderen
    # adresini kabul etmez ya da iletiyi sessizce atar). Bu değer yalnızca SMTP_KULLANICI bir e-posta adresi
    # değilse (gönderim servisi, Mailpit) kullanılır; farklıysa uyarı verilir (gonderen_uyarisi).
    bildirim_gonderen: str = ""
    # Mesajlardaki komisyon adresi ve site bağlantısı
    komisyon_eposta: str = "ceng@balikesir.edu.tr"
    # 0 olursa hiçbir e-postaya Reply-To (komisyon adresi) eklenmez
    komisyon_yanit_adresi_kullan: bool = True
    # 0 (varsayılan): e-postalar yalnızca düz metin (text/plain, utf-8); 1: aynı içeriğin sade HTML hâli de
    # eklenir (multipart/alternative)
    eposta_html: bool = False
    site_adresi: str = "http://localhost:5173"
    # Teknik değerler (19 Aralık 2026, kullanıcı): öğrenci "Çıkış yap"a basmazsa son işleminden
    # 30 dakika sonra "eksikle çıktı" sayılır. Zamanlayıcı kaç dakikada bir bakar; gönderilemeyen
    # mesaj en çok kaç kez denenir.
    bildirim_zamanlayici: bool = True
    bildirim_aralik_dk: int = 5
    bildirim_cikis_bekleme_dk: int = 30
    bildirim_en_cok_deneme: int = 5
    ornek_formlar_klasoru: str = "../ornek_formlar"
    bos_formlar_klasoru: str = "../bos_formlar"
    jwt_gizli_anahtar: str
    izinli_alan_adlari: str = "balikesir.edu.tr,ogr.balikesir.edu.tr"
    # Bu alan adlarından gelen kayıtsız kişinin hesabı, kod doğrulanınca öğrenci olarak açılır.
    ogrenci_alan_adlari: str = "ogr.balikesir.edu.tr"
    # Öğrenci numarasıyla girişte kodun gittiği adres: {numara}@bu alan adı
    ogrenci_numara_alan_adi: str = "ogr.balikesir.edu.tr"
    # Öğrenci kodu okul adresi yerine kişisel e-postasına isteyebilir mi (okulun e-posta filtresi kodları
    # tutabiliyor). 0: kapalı, panelden de açılamaz. 1: açık; başkan panelden kapatabilir.
    kisisel_eposta_girisi: bool = True
    # Boşsa başkan hesabı açılmaz; üretimde uydurma adres (ör. @ornek.test) de açılmaz
    baskan_eposta: str = ""
    sahte_bugun: date | None = None
    veri_klasoru: str = "../veri"
    # Yalnızca uçtan uca testlerde (e2e/): giriş kodu hep bu olur. Üretimde yok sayılır.
    e2e_giris_kodu: str = ""
    # Deneme modu (app/demo.py): örnek demo-*@ornek.test hesapları bu 6 haneli sabit kodla girer.
    # Kapalıyken (varsayılan) hiçbir şey değişmez. Kod başka hiçbir hesapta geçmez.
    demo_modu: bool = False
    demo_giris_kodu: str = ""

    # --- Sunucusuz yayın (Vercel; docs/vercel.md). Docker'da hepsi varsayılanında kalır. ---
    # Belgelerin yeri: yerel (veri/ klasörü) ya da blob (Vercel Blob, özel depo)
    depolama: str = "yerel"
    # Arka plan işleri: zamanlayici (uygulama içinde APScheduler) ya da istek (iş, isteği yapan istekte
    # çalışır; günlük işler korumalı /api/zamanlanmis/gunluk ucundan, Vercel Cron)
    arka_plan: str = "zamanlayici"
    # 0: her istek yeni bağlantı açar (NullPool). Sunucusuzda havuzu Neon'un -pooler adresi tutar.
    veritabani_havuzu: bool = True
    # Form PDF'i: libreoffice (docx doldurup çevirir) ya da bindirme (şablonun hazır PDF'inin üzerine yazar)
    pdf_uretici: str = "libreoffice"
    # Vercel Cron'un Authorization: Bearer başlığında gönderdiği gizli değer (en az 16 karakter)
    cron_secret: SecretStr = SecretStr("")
    # Telegram: yoklama (getUpdates, uygulama açıkken) ya da webhook (Telegram siteye gönderir)
    telegram_yontemi: str = "yoklama"
    telegram_webhook_gizli: SecretStr = SecretStr("")
    # Blob deposu projeye bağlanınca Vercel ekler; tarayıcıya yükleme jetonu bununla imzalanır
    blob_read_write_token: SecretStr = SecretStr("")
    # Tarayıcıdan Blob'a yükleme izninin (fiş) geçerlilik süresi
    yukleme_izni_dk: int = 15

    @field_validator("database_url", mode="before")
    @classmethod
    def _surucu_ekle(cls, v):
        """Neon ve Vercel adresi postgres:// ya da postgresql:// verir; SQLAlchemy'ye psycopg sürücüsü söylenir."""
        if isinstance(v, str):
            for onek in ("postgres://", "postgresql://"):
                if v.startswith(onek):
                    return "postgresql+psycopg://" + v[len(onek):]
        return v

    @property
    def blob(self) -> bool:
        return self.depolama == "blob"

    @property
    def istekte_calisir(self) -> bool:
        return self.arka_plan == "istek"

    @field_validator("sahte_bugun", mode="before")
    @classmethod
    def _bos_ise_yok(cls, v):
        return None if v in ("", None) else v

    @property
    def gelistirme(self) -> bool:
        return self.ortam == "gelistirme"

    @property
    def gonderen_adresi(self) -> str:
        """From satırının adresi: SMTP_KULLANICI bir e-posta adresiyse her zaman odur. Değilse (gönderim
        servisi, Mailpit) BILDIRIM_GONDEREN'in adresi; o da yoksa boş (gönderim hata olur). Komisyon adresi
        From'a yazılmaz."""
        kullanici = self.smtp_kullanici.strip()
        if "@" in kullanici:
            return kullanici
        return parseaddr(self.bildirim_gonderen.strip())[1]

    @property
    def gonderen(self) -> str:
        """E-postanın From satırı: görünen ad ve gonderen_adresi (adres yoksa boş)."""
        return f"{GORUNEN_AD} <{self.gonderen_adresi}>" if self.gonderen_adresi else ""

    @property
    def gonderen_uyarisi(self) -> str | None:
        """BILDIRIM_GONDEREN'de SMTP_KULLANICI'dan farklı bir adres yazılmışsa uyarı metni."""
        yazilan = parseaddr(self.bildirim_gonderen.strip())[1]
        if yazilan and yazilan.lower() != self.gonderen_adresi.lower():
            return (f"BILDIRIM_GONDEREN'deki adres ({yazilan}) SMTP_KULLANICI ile aynı değil; yok sayıldı, "
                    f"From satırında {self.gonderen_adresi} kullanılıyor.")
        return None

    @property
    def yanit_adresi(self) -> str | None:
        """Reply-To: komisyon adresi (From'dan farklıysa). Komisyon adresi From'a hiç yazılmaz.
        KOMISYON_YANIT_ADRESI_KULLAN=0 ise Reply-To eklenmez."""
        if not self.komisyon_yanit_adresi_kullan:
            return None
        komisyon = self.komisyon_eposta.strip()
        if komisyon and komisyon.lower() != self.gonderen_adresi.lower():
            return komisyon
        return None

    @property
    def vapid_iletisim_adresi(self) -> str:
        return self.vapid_iletisim.strip() or f"mailto:{self.komisyon_eposta.strip()}"

    @property
    def alan_adlari(self) -> set[str]:
        return _kume(self.izinli_alan_adlari)

    @property
    def ogrenci_alan_adlari_kumesi(self) -> set[str]:
        return _kume(self.ogrenci_alan_adlari) & self.alan_adlari


# Uydurma (deneme) adreslerin alan adları: üretimde bu adreslerle hesap açılmaz.
UYDURMA_ALAN_ADLARI = ("ornek.test", "example.com", "example.org", "localhost")


def uydurma_adres_mi(eposta: str) -> bool:
    ad, _, alan = eposta.strip().lower().rpartition("@")
    return not ad or not alan or alan.endswith(".test") or any(
        alan == a or alan.endswith("." + a) for a in UYDURMA_ALAN_ADLARI)


def _kume(metin: str) -> set[str]:
    return {a.strip().lower() for a in metin.split(",") if a.strip()}


@lru_cache
def yapilandirma() -> Yapilandirma:
    return Yapilandirma()


def ollama_sohbet_modeli(ayar: Yapilandirma) -> str:
    return ayar.ollama_sohbet_model.strip() or ayar.ollama_model
