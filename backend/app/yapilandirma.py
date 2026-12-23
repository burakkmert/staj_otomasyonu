"""Ortam değişkenleri (.env) buradan okunur. Gizli bilgi koda yazılmaz."""

from datetime import date
from functools import lru_cache

from pydantic import SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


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
    # Okuma sağlayıcısı: gemini, anthropic (eski adı claude), openrouter ya da sahte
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
    # Chatbot (app/sohbet). Sağlayıcı: gemini ya da sahte. Anahtar STAJ_GEMINI_KEY'den okunur.
    sohbet_saglayici: str = "gemini"
    sohbet_modeli: str = "gemini-3.5-flash-lite"
    # Kaynak dosya; kapsayıcıda docs/ klasörü /docs olarak bağlanır
    sohbet_kaynak_dosyasi: str = "../docs/güncel_ayarlar.md"
    # Teknik değerler (19 Aralık 2026, kullanıcı): soru en çok 500 karakter, modele en çok 4 parça,
    # girişsiz sorularda IP başına dakikada 5 soru. Arama eşiği testle seçildi (docs/durum.md).
    sohbet_soru_en_uzun: int = 500
    sohbet_parca_sayisi: int = 4
    sohbet_dakikada_soru: int = 5
    sohbet_arama_esigi: float = 0.5
    # Bildirim (app/bildirim). E-posta: smtp ya da sahte. Telegram: telegram ya da sahte.
    # WhatsApp: yalnızca sahte, yeni mesajlarda kullanılmaz (19 Aralık 2026 kararı). Geliştirmede SMTP, Mailpit kapsayıcısıdır;
    # e-postalar dışarı çıkmaz, http://localhost:8025 adresinde görünür.
    bildirim_eposta: str = "smtp"
    bildirim_whatsapp: str = "sahte"
    bildirim_telegram: str = "sahte"
    telegram_bot_token: SecretStr = SecretStr("")
    telegram_bot_adi: str = ""
    # Telegram bağlama kodu kaç dakika geçerli (19 Aralık 2026, kullanıcı)
    telegram_kod_dk: int = 10
    smtp_sunucu: str = "localhost"
    smtp_port: int = 1025
    smtp_kullanici: str = ""
    smtp_sifre: SecretStr = SecretStr("")
    smtp_tls: bool = False
    bildirim_gonderen: str = "Staj Portalı <staj.komisyonu@ornek.test>"
    # Mesajlardaki komisyon adresi ve site bağlantısı
    komisyon_eposta: str = "staj.komisyonu@ornek.test"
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
    izinli_alan_adlari: str = "ornek.test"
    # Bu alan adlarından gelen kayıtsız kişinin hesabı, kod doğrulanınca öğrenci olarak açılır.
    ogrenci_alan_adlari: str = "ogr.balikesir.edu.tr,ornek.test"
    # Öğrenci numarasıyla girişte kodun gittiği adres: {numara}@bu alan adı
    ogrenci_numara_alan_adi: str = "ogr.balikesir.edu.tr"
    baskan_eposta: str = "baskan@ornek.test"
    # Microsoft (Entra ID, okul hesabı) girişi, OpenID Connect. Üçü de doluysa giriş ekranında
    # "Microsoft ile giriş" düğmesi görünür; boşsa görünmez. Kurulum: docs/durum.md.
    ms_giris_kiraci: str = ""            # tenant id ya da alan adı (ör. balikesir.edu.tr)
    ms_giris_istemci_id: str = ""        # uygulama (client) id
    ms_giris_istemci_sirri: SecretStr = SecretStr("")
    # Microsoft'un dönüş adresi; boşsa site_adresi + /api/giris/microsoft/donus
    ms_giris_donus_adresi: str = ""
    sahte_bugun: date | None = None
    veri_klasoru: str = "../veri"
    # Yalnızca uçtan uca testlerde (e2e/): giriş kodu hep bu olur. Üretimde yok sayılır.
    e2e_giris_kodu: str = ""

    @field_validator("sahte_bugun", mode="before")
    @classmethod
    def _bos_ise_yok(cls, v):
        return None if v in ("", None) else v

    @property
    def gelistirme(self) -> bool:
        return self.ortam == "gelistirme"

    @property
    def alan_adlari(self) -> set[str]:
        return _kume(self.izinli_alan_adlari)

    @property
    def ogrenci_alan_adlari_kumesi(self) -> set[str]:
        return _kume(self.ogrenci_alan_adlari) & self.alan_adlari


def _kume(metin: str) -> set[str]:
    return {a.strip().lower() for a in metin.split(",") if a.strip()}


@lru_cache
def yapilandirma() -> Yapilandirma:
    return Yapilandirma()
