"""Ortam değişkenleri (.env) buradan okunur. Gizli bilgi koda yazılmaz."""

from datetime import date
from functools import lru_cache

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Yapilandirma(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    ortam: str = "gelistirme"
    database_url: str = "postgresql+psycopg://staj:staj@localhost:5433/staj"
    staj_claude_key: str = ""
    jwt_gizli_anahtar: str
    izinli_alan_adlari: str = "ornek.test"
    baskan_eposta: str = "baskan@ornek.test"
    sahte_bugun: date | None = None
    veri_klasoru: str = "../veri"

    @field_validator("sahte_bugun", mode="before")
    @classmethod
    def _bos_ise_yok(cls, v):
        return None if v in ("", None) else v

    @property
    def gelistirme(self) -> bool:
        return self.ortam == "gelistirme"

    @property
    def alan_adlari(self) -> set[str]:
        return {a.strip().lower() for a in self.izinli_alan_adlari.split(",") if a.strip()}


@lru_cache
def yapilandirma() -> Yapilandirma:
    return Yapilandirma()
