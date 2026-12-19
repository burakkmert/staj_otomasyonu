"""Adı belli iki veritabanını boş olarak yeniden açar: staj_e2e (uçtan uca testler) ve
staj_deneme (okuma denemesi). Başka bir veritabanına dokunmaz."""

from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL, make_url

from app.yapilandirma import yapilandirma

SIFIRLANABILIR = {"staj_e2e", "staj_deneme"}


def sifirla(ad: str) -> URL:
    """Veritabanını siler, boş açar; bağlantı adresini döndürür."""
    if ad not in SIFIRLANABILIR:
        raise ValueError(f"{ad} sıfırlanamaz.")
    url = make_url(yapilandirma().database_url)
    yonetim = create_engine(url.set(database="postgres"), isolation_level="AUTOCOMMIT")
    with yonetim.connect() as baglanti:
        baglanti.execute(text(f"DROP DATABASE IF EXISTS {ad} WITH (FORCE)"))
        baglanti.execute(text(f"CREATE DATABASE {ad}"))
    yonetim.dispose()
    return url.set(database=ad)
