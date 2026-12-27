"""Deneme (demo) modu: siteyi deneyecek kişi her rolü örnek hesaplarla gezebilsin (docs/vercel.md).

- DEMO_MODU=1 iken aşağıdaki beş hesap sabit DEMO_GIRIS_KODU ile girer. Başka hiçbir hesapta bu kod geçmez.
- demo-*@ornek.test adreslerine hiçbir e-posta gönderilmez (gerçek SMTP hesabının itibarı bozulmasın).
- Deneme kodu giriş ekranında herkese yazılı olduğu için demo hesapları gerçek dünyadan ayrıdır: yalnızca
  demo öğrencilerin başvurularını ve sorularını görür; herkesi etkileyen ayarları ve hesapları değiştiremez.
  Gerçek hesaplar da demo kayıtlarını görmez (EK-3 listesine, rapora ve bildirimlere karışmasın). Bu ayrım
  DEMO_MODU kapatılsa da sürer.

Demo verisi: python -m app.demo_verisi
"""

from fastapi import HTTPException

from app.modeller import Kullanici, Rol
from app.yapilandirma import Yapilandirma, yapilandirma

ON_EK, ALAN = "demo-", "@ornek.test"

# Giriş yapılabilen demo hesapları: (e-posta, rol, ad soyad)
HESAPLAR = (
    ("demo-baskan@ornek.test", Rol.baskan, "Deneme Başkan"),
    ("demo-uye@ornek.test", Rol.uye, "Deneme Komisyon Üyesi"),
    ("demo-danisman@ornek.test", Rol.danisman, "Deneme Danışman"),
    ("demo-buro@ornek.test", Rol.buro, "Deneme Staj Bürosu"),
    ("demo-ogrenci@ornek.test", Rol.ogrenci, "Deren Deneme"),
)
GIRIS_ADRESLERI = frozenset(h[0] for h in HESAPLAR)

KAPALI_ISLEM = ("Deneme hesabında bu işlem kapalı: herkesi ya da gerçek hesapları etkiler. "
                "Gerçek hesapla yapılabilir.")


def demo_adresi_mi(adres: str | None) -> bool:
    adres = (adres or "").strip().lower()
    return adres.startswith(ON_EK) and adres.endswith(ALAN)


def demo_mu(kullanici: Kullanici | None) -> bool:
    """Demo dünyasının hesabı mı (giriş yapılan beş hesap ve girişi olmayan demo öğrenciler)."""
    return kullanici is not None and demo_adresi_mi(kullanici.eposta)


def ayni_dunya(a: Kullanici | None, b: Kullanici | None) -> bool:
    return demo_mu(a) == demo_mu(b)


def giris_kodu(ayar: Yapilandirma | None = None) -> str | None:
    """Demo modu açıksa ve kod 6 haneliyse o kod; değilse None."""
    ayar = ayar or yapilandirma()
    kod = ayar.demo_giris_kodu.strip()
    return kod if ayar.demo_modu and len(kod) == 6 and kod.isascii() and kod.isdigit() else None


def giris_hesabi_mi(adres: str) -> bool:
    """Bu adres sabit kodla girebilen demo hesabı mı (yalnızca demo modu açıkken)."""
    return giris_kodu() is not None and adres in GIRIS_ADRESLERI


def yalniz_gercek(kullanici: Kullanici) -> None:
    """Herkesi etkileyen işlemlerin başında çağrılır: demo hesabına 403."""
    if demo_mu(kullanici):
        raise HTTPException(403, KAPALI_ISLEM)
