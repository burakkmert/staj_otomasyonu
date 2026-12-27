"""Veritabanı bağlantısı. Her istek kendi oturumunu (Session) alır, iş bitince kapatılır."""

from collections.abc import Iterator

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from sqlalchemy.pool import NullPool

from app.yapilandirma import yapilandirma


class Taban(DeclarativeBase):
    pass


def motor_olustur(adres: str, havuz: bool) -> Engine:
    """Docker'da uygulama kendi bağlantı havuzunu tutar. Sunucusuzda (VERITABANI_HAVUZU=0) her istek bağlantı açıp
    kapatır; havuzu Neon'un -pooler adresindeki PgBouncer tutar. PgBouncer işlem kipinde sunucu tarafı hazır
    sorgu (prepare) bağlantılar arasında taşınamayacağı için psycopg'nin kendiliğinden hazırlaması kapatılır."""
    if havuz:
        return create_engine(adres, pool_pre_ping=True)
    return create_engine(adres, poolclass=NullPool, connect_args={"prepare_threshold": None})


motor = motor_olustur(yapilandirma().database_url, yapilandirma().veritabani_havuzu)
OturumYap = sessionmaker(bind=motor, expire_on_commit=False)


def db_oturumu() -> Iterator[Session]:
    oturum = OturumYap()
    try:
        yield oturum
    finally:
        oturum.close()
