"""Alembic: veritabanı şemasındaki değişiklikleri sırayla uygular (alembic upgrade head)."""

from logging.config import fileConfig

from alembic import context

from app import modeller  # noqa: F401  (tabloların tanınması için)
from app.veritabani import Taban, motor

if context.config.config_file_name is not None:
    fileConfig(context.config.config_file_name)

with motor.connect() as baglanti:
    context.configure(connection=baglanti, target_metadata=Taban.metadata)
    with context.begin_transaction():
        context.run_migrations()
