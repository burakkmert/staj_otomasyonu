"""Sunucu ayarlarının denetimi: .env'de unutulan ya da geliştirmeden kalan değerleri bulur.

    docker compose -f docker-compose.prod.yml exec backend python -m app.uretim_denetimi

Gizli değerler (anahtar, parola) yazdırılmaz; yalnızca var mı, biçimi doğru mu diye bakılır.
HATA varsa çıkış kodu 1'dir. Açılışta (app.baslangic_verisi) da çalışır ve yalnızca uyarı yazar.
"""

import sys

from cryptography.fernet import Fernet

from app import demo
from app.yapilandirma import Yapilandirma, uydurma_adres_mi, yapilandirma

HATA, UYARI = "HATA", "UYARI"


def denetle(ayar: Yapilandirma | None = None) -> list[tuple[str, str]]:
    ayar = ayar or yapilandirma()
    sorunlar: list[tuple[str, str]] = []

    def ekle(seviye: str, mesaj: str) -> None:
        sorunlar.append((seviye, mesaj))

    if ayar.ortam != "uretim":
        ekle(HATA, f"ORTAM=uretim olmalı (şu an: {ayar.ortam}).")
    if len(ayar.jwt_gizli_anahtar.strip()) < 32:
        ekle(HATA, "JWT_GIZLI_ANAHTAR en az 32 karakter olmalı.")
    anahtar = ayar.staj_sifreleme_anahtari.get_secret_value().strip()
    if not anahtar:
        ekle(HATA, "STAJ_SIFRELEME_ANAHTARI boş: TC/IBAN içeren belge kaydedilemez.")
    else:
        try:
            Fernet(anahtar.encode())
        except ValueError:
            ekle(HATA, "STAJ_SIFRELEME_ANAHTARI geçerli bir Fernet anahtarı değil.")
    if ayar.e2e_giris_kodu.strip():
        ekle(UYARI, "E2E_GIRIS_KODU dolu; üretimde yok sayılır ama boş bırakın.")
    if ayar.sahte_bugun is not None:
        ekle(UYARI, "SAHTE_BUGUN dolu; üretimde yok sayılır ama boş bırakın.")

    # E-posta: giriş kodu yalnızca e-postayla gider
    sunucu = ayar.smtp_sunucu.strip().lower()
    if ayar.bildirim_eposta.strip().lower() != "smtp" or not sunucu or sunucu in ("mailpit", "localhost"):
        ekle(HATA, "E-posta ayarlı değil: BILDIRIM_EPOSTA=smtp ve gerçek bir SMTP_SUNUCU gerekli "
                   "(giriş kodu gönderilemez).")
    elif not (ayar.smtp_tls or ayar.smtp_ssl):
        ekle(UYARI, "SMTP_TLS ve SMTP_SSL kapalı: parola şifresiz gider (587 için SMTP_TLS=1).")
    if ayar.bildirim_eposta.strip().lower() == "smtp" and sunucu and not ayar.smtp_kullanici.strip():
        ekle(UYARI, "SMTP_KULLANICI boş: çoğu sunucu (Gmail dahil) giriş ister.")
    if not ayar.gonderen_adresi:
        ekle(HATA, "Gönderen adresi yok: SMTP_KULLANICI e-posta adresi olmalı (ya da BILDIRIM_GONDEREN dolu).")
    elif uydurma_adres_mi(ayar.gonderen_adresi):
        ekle(HATA, "BILDIRIM_GONDEREN (ya da SMTP_KULLANICI) uydurma bir adres.")
    if ayar.gonderen_uyarisi:
        ekle(UYARI, ayar.gonderen_uyarisi)

    baskan = ayar.baskan_eposta.strip()
    if not baskan or uydurma_adres_mi(baskan):
        ekle(HATA, "BASKAN_EPOSTA boş ya da uydurma: başkan hesabı açılmaz.")
    if uydurma_adres_mi(ayar.komisyon_eposta):
        ekle(UYARI, "KOMISYON_EPOSTA uydurma: e-postalarda bu adres görünür.")
    # Deneme modunda demo hesaplarının alan adı (ornek.test) sorun sayılmaz
    demo_alani = {demo.ALAN[1:]} if ayar.demo_modu else set()
    uydurma_alanlar = sorted(a for a in ayar.alan_adlari - demo_alani if uydurma_adres_mi("x@" + a))
    if uydurma_alanlar:
        ekle(HATA, f"IZINLI_ALAN_ADLARI uydurma alan adı içeriyor: {', '.join(uydurma_alanlar)}.")
    if not ayar.site_adresi.strip().startswith("https://"):
        ekle(UYARI, "SITE_ADRESI https:// ile başlamalı (e-postalardaki bağlantılar).")

    saglayici = ayar.okuma_saglayici.strip().lower()
    if saglayici == "sahte":
        ekle(UYARI, "OKUMA_SAGLAYICI=sahte: belgeler gerçekten okunmaz.")
    elif saglayici == "gemini" and not ayar.staj_gemini_key.get_secret_value().strip():
        ekle(HATA, "OKUMA_SAGLAYICI=gemini ama STAJ_GEMINI_KEY boş.")
    elif saglayici == "ollama":
        ekle(UYARI, "OKUMA_SAGLAYICI=ollama: docker-compose.prod.yml'de Ollama yok (docs/kurulum.md 3.3).")

    if ayar.bildirim_push.strip().lower() == "webpush" and not (
            ayar.vapid_genel_anahtar.strip() and ayar.vapid_gizli_anahtar.get_secret_value().strip()):
        ekle(HATA, "BILDIRIM_PUSH=webpush ama VAPID anahtarları boş.")
    if ayar.demo_modu:
        if demo.giris_kodu(ayar) is None:
            ekle(HATA, "DEMO_MODU=1 ama DEMO_GIRIS_KODU 6 haneli bir sayı değil: demo hesaplarına girilemez.")
        else:
            ekle(UYARI, "DEMO_MODU=1: demo-*@ornek.test hesapları sabit kodla girer (yalnız demo verisini görür).")
    _sunucusuz(ayar, ekle)
    return sorunlar


def _sunucusuz(ayar: Yapilandirma, ekle) -> None:
    """Vercel (docs/vercel.md) ayarları: yalnızca bu ayarlar kullanılıyorsa denetlenir."""
    if ayar.depolama not in ("yerel", "blob"):
        ekle(HATA, f"DEPOLAMA yerel ya da blob olmalı (şu an: {ayar.depolama}).")
    if ayar.blob and not ayar.blob_read_write_token.get_secret_value().startswith("vercel_blob_rw_"):
        ekle(HATA, "DEPOLAMA=blob ama BLOB_READ_WRITE_TOKEN yok: tarayıcıdan yükleme jetonu üretilemez "
                   "(Blob deposunu projeye bağlayın).")
    if ayar.arka_plan not in ("zamanlayici", "istek"):
        ekle(HATA, f"ARKA_PLAN zamanlayici ya da istek olmalı (şu an: {ayar.arka_plan}).")
    if ayar.pdf_uretici not in ("libreoffice", "bindirme"):
        ekle(HATA, f"PDF_URETICI libreoffice ya da bindirme olmalı (şu an: {ayar.pdf_uretici}).")
    if ayar.istekte_calisir:
        gizli = ayar.cron_secret.get_secret_value()
        if len(gizli) < 16:
            ekle(HATA, "ARKA_PLAN=istek ama CRON_SECRET en az 16 karakter değil: günlük iş çalışmaz.")
        if ayar.veritabani_havuzu:
            ekle(UYARI, "ARKA_PLAN=istek (sunucusuz) ama VERITABANI_HAVUZU=1: Neon'da 0 olmalı.")
        if ayar.telegram_yontemi != "webhook" and ayar.bildirim_telegram.strip().lower() == "telegram":
            ekle(HATA, "Sunucusuzda Telegram yoklaması çalışmaz: TELEGRAM_YONTEMI=webhook olmalı.")
    if ayar.telegram_yontemi == "webhook" and len(ayar.telegram_webhook_gizli.get_secret_value()) < 16:
        ekle(HATA, "TELEGRAM_YONTEMI=webhook ama TELEGRAM_WEBHOOK_GIZLI en az 16 karakter değil.")


def yazdir(sorunlar: list[tuple[str, str]]) -> None:
    if not sorunlar:
        print("Üretim ayarları: sorun yok.")
    for seviye, mesaj in sorunlar:
        print(f"{seviye}: {mesaj}")


def main() -> int:
    sorunlar = denetle()
    yazdir(sorunlar)
    return 1 if any(s == HATA for s, _ in sorunlar) else 0


if __name__ == "__main__":
    sys.exit(main())
