"""Veritabanı bağlantısı. Her istek kendi oturumunu (Session) alır, iş bitince kapatılır."""

from collections.abc import Iterator

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.yapilandirma import yapilandirma


class Taban(DeclarativeBase):
    pass


motor = create_engine(yapilandirma().database_url, pool_pre_ping=True)
OturumYap = sessionmaker(bind=motor, expire_on_commit=False)


def db_oturumu() -> Iterator[Session]:
    oturum = OturumYap()
    try:
        yield oturum
    finally:
        oturum.close()
