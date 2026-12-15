"""Veritabanı tabloları (2. aşama). Kalan tablolar ait oldukları aşamada eklenecek.

Tablolar ve ilişkileri:
- kullanicilar: herkesin hesabı; rol buradan gelir, e-posta alan adından değil.
- giris_kodlari: e-postaya giden kodların yalnızca özeti (hash). E-posta adresine bağlıdır,
  çünkü kayıtsız öğrencinin hesabı kod doğrulandıktan sonra açılır.
- donemler: yıl ve staj türüne göre başvuru dönemi.
- ayarlar: her dönemin kendi ayarları (dönem -> ayarlar). Bir dönemin ayarı değişince
  başka dönem etkilenmez.
- ayar_gecmisi: her değişikliğin eski ve yeni değeri, kim, ne zaman (ayar -> geçmiş).
- akademik_takvim, tatiller: bütünleme, ders dönemleri, resmi tatiller ve yarım günler.
"""

from __future__ import annotations

import enum
from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.veritabani import Taban


class Rol(str, enum.Enum):
    ogrenci = "ogrenci"
    baskan = "baskan"        # komisyon başkanı
    danisman = "danisman"
    buro = "buro"            # staj bürosu


class StajTuru(str, enum.Enum):
    yaz = "yaz"
    donem_ici = "donem_ici"


class TatilTuru(str, enum.Enum):
    tam = "tam"
    yarim = "yarim"


class Kullanici(Taban):
    __tablename__ = "kullanicilar"

    id: Mapped[int] = mapped_column(primary_key=True)
    eposta: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    # Kendiliğinden açılan öğrenci hesabında ilk girişte sorulur, o zamana kadar boştur.
    ad_soyad: Mapped[str | None] = mapped_column(String(200))
    rol: Mapped[Rol] = mapped_column(Enum(Rol, name="rol"))
    ogrenci_no: Mapped[str | None] = mapped_column(String(20))
    telefon: Mapped[str | None] = mapped_column(String(20))
    whatsapp_izni: Mapped[bool] = mapped_column(Boolean, default=False)
    olusturma: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    @property
    def profil_eksik(self) -> bool:
        """Öğrencinin ilk girişte doldurması gereken bilgiler eksik mi?"""
        if self.rol != Rol.ogrenci:
            return False
        return not (self.ad_soyad and self.ogrenci_no and self.telefon)


class GirisKodu(Taban):
    __tablename__ = "giris_kodlari"

    id: Mapped[int] = mapped_column(primary_key=True)
    eposta: Mapped[str] = mapped_column(String(255), index=True)
    kod_ozeti: Mapped[str] = mapped_column(String(64))
    olusturma: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    son_gecerlilik: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    yanlis_deneme: Mapped[int] = mapped_column(Integer, default=0)
    kullanildi: Mapped[bool] = mapped_column(Boolean, default=False)
    iptal: Mapped[bool] = mapped_column(Boolean, default=False)


class Donem(Taban):
    __tablename__ = "donemler"
    __table_args__ = (UniqueConstraint("yil", "staj_turu"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    yil: Mapped[int] = mapped_column(Integer)
    staj_turu: Mapped[StajTuru] = mapped_column(Enum(StajTuru, name="staj_turu"))
    acilis: Mapped[date | None] = mapped_column(Date)
    kapanis: Mapped[date | None] = mapped_column(Date)

    ayarlar: Mapped[list[Ayar]] = relationship(back_populates="donem")


class Ayar(Taban):
    __tablename__ = "ayarlar"
    __table_args__ = (UniqueConstraint("donem_id", "ad"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    donem_id: Mapped[int] = mapped_column(ForeignKey("donemler.id", ondelete="CASCADE"), index=True)
    ad: Mapped[str] = mapped_column(String(100))
    deger: Mapped[Any] = mapped_column(JSON, nullable=True)
    acik: Mapped[bool] = mapped_column(Boolean, default=True)

    donem: Mapped[Donem] = relationship(back_populates="ayarlar")


class AyarGecmisi(Taban):
    __tablename__ = "ayar_gecmisi"

    id: Mapped[int] = mapped_column(primary_key=True)
    ayar_id: Mapped[int] = mapped_column(ForeignKey("ayarlar.id", ondelete="CASCADE"), index=True)
    eski_deger: Mapped[Any] = mapped_column(JSON, nullable=True)
    yeni_deger: Mapped[Any] = mapped_column(JSON, nullable=True)
    eski_acik: Mapped[bool] = mapped_column(Boolean)
    yeni_acik: Mapped[bool] = mapped_column(Boolean)
    degistiren_id: Mapped[int | None] = mapped_column(ForeignKey("kullanicilar.id"))
    zaman: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class AkademikTakvim(Taban):
    __tablename__ = "akademik_takvim"
    __table_args__ = (UniqueConstraint("akademik_yil", "olay"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    akademik_yil: Mapped[str] = mapped_column(String(9))     # ör. "2026-2027"
    olay: Mapped[str] = mapped_column(String(50))             # ör. "bahar_butunlemesi"
    baslangic: Mapped[date] = mapped_column(Date)
    bitis: Mapped[date] = mapped_column(Date)


class Tatil(Taban):
    __tablename__ = "tatiller"

    id: Mapped[int] = mapped_column(primary_key=True)
    tarih: Mapped[date] = mapped_column(Date, unique=True)
    tur: Mapped[TatilTuru] = mapped_column(Enum(TatilTuru, name="tatil_turu"))
    ad: Mapped[str] = mapped_column(String(100))
