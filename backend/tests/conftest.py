"""Test ayarları.

Testler ayrı bir veritabanı (staj_test) kullanır; gerçek verilere dokunmaz.
Her testten önce tablolar boşaltılır. Bütün veriler uydurmadır (@ornek.test).

Geliştiricinin .env dosyası testleri etkilemez: uygulama ayarlarının ortam değişkenleri önce silinir,
testin gerektirdikleri aşağıda yazılır, gerisi koddaki varsayılanda kalır.
"""

import os

from app.yapilandirma import Yapilandirma

# docker-compose.yml'in verdiği yollar .env tercihi değil, kapsayıcının düzenidir; onlar kalır.
KAPSAYICI_AYARLARI = {"ornek_formlar_klasoru", "bos_formlar_klasoru", "veri_klasoru", "sohbet_kaynak_dosyasi"}
for _ad in list(os.environ):
    if _ad.lower() in Yapilandirma.model_fields and _ad.lower() not in KAPSAYICI_AYARLARI:
        del os.environ[_ad]
Yapilandirma.model_config["env_file"] = None     # testler kapsayıcı dışında çalışırsa da .env okunmaz

# Uygulama içe aktarılmadan önce test veritabanına yönlendir.
os.environ["DATABASE_URL"] = os.environ.get(
    "TEST_DATABASE_URL", "postgresql+psycopg://staj:staj@localhost:5433/staj_test"
)
os.environ["ORTAM"] = "gelistirme"
os.environ["JWT_GIZLI_ANAHTAR"] = "yalnizca-test-icin-anahtar-" + "x" * 32
os.environ["BASKAN_EPOSTA"] = "baskan@ornek.test"
os.environ["IZINLI_ALAN_ADLARI"] = "balikesir.edu.tr,ogr.balikesir.edu.tr,ornek.test"
os.environ["OGRENCI_ALAN_ADLARI"] = "ogr.balikesir.edu.tr,ornek.test"
os.environ["SAHTE_BUGUN"] = ""
os.environ["KOMISYON_EPOSTA"] = "staj.komisyonu@ornek.test"   # uydurma, yalnızca testler
os.environ["OKUMA_ZAMANLAYICI"] = "0"           # testlerde okuma elle çalıştırılır
os.environ["OKUMA_SAGLAYICI"] = "sahte"         # testler internete çıkmaz
os.environ["BILDIRIM_EPOSTA"] = "sahte"            # e-posta gönderilmez, bellekte tutulur
os.environ["BILDIRIM_PUSH"] = "sahte"               # cihaz bildirimi bellekte tutulur
os.environ["BILDIRIM_TELEGRAM"] = "sahte"
os.environ["TELEGRAM_BOT_TOKEN"] = ""
os.environ["TELEGRAM_BOT_ADI"] = ""
os.environ["BILDIRIM_ZAMANLAYICI"] = "0"         # testlerde bildirim işleri elle çalıştırılır
# TC/IBAN şifreleme anahtarı her test çalıştırmasında yeniden üretilir.
from cryptography.fernet import Fernet  # noqa: E402

os.environ["STAJ_SIFRELEME_ANAHTARI"] = Fernet.generate_key().decode()

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app import modeller  # noqa: E402,F401  (tabloların tanınması için)
from app import saat  # noqa: E402
from app.veritabani import OturumYap, Taban, motor  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def _tablolar():
    Taban.metadata.drop_all(motor)
    Taban.metadata.create_all(motor)
    yield
    Taban.metadata.drop_all(motor)


@pytest.fixture(autouse=True)
def _temizle():
    tablolar = ", ".join(t.name for t in Taban.metadata.sorted_tables)
    with motor.begin() as baglanti:
        baglanti.execute(text(f"TRUNCATE {tablolar} RESTART IDENTITY CASCADE"))
    saat._elle_ayarlanan = None
    from app.bildirim.saglayici import sahte as sahte_gonderici
    sahte_gonderici.sifirla()
    yield


@pytest.fixture
def db():
    with OturumYap() as oturum:
        yield oturum


@pytest.fixture
def istemci():
    from app.main import app

    with TestClient(app) as c:
        yield c
