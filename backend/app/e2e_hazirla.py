"""Uçtan uca testler (e2e/) için boş veritabanı hazırlar: staj_e2e silinip yeniden açılır.

Yalnızca docker-compose.e2e.yml içindeki backend-e2e çalıştırır. Adı staj_e2e olmayan
veritabanına dokunmaz; geliştirme ve pytest veritabanları etkilenmez.
"""

import sys

from sqlalchemy.engine import make_url

from app.veritabani_sifirla import sifirla
from app.yapilandirma import yapilandirma

E2E_VERITABANI = "staj_e2e"


def main() -> None:
    url = make_url(yapilandirma().database_url)
    if url.database != E2E_VERITABANI:
        sys.exit(f"Yalnızca {E2E_VERITABANI} sıfırlanır; DATABASE_URL başka bir veritabanını gösteriyor.")
    sifirla(E2E_VERITABANI)
    print(f"{E2E_VERITABANI} boş olarak açıldı.")


if __name__ == "__main__":
    main()
