"""Sistemin "bugün"ü ve "şimdi"si.

Sunum aralıkta yapılacağı için tarih kuralları "bugün"ü buradan okur. Geliştirme
ortamında elle ayarlanabilir (ör. 1 Haziran 2027); üretim ortamında her zaman gerçek
tarih kullanılır. Giriş kodlarının süresi ise her zaman gerçek saate göre işler.
"""

from datetime import date, datetime, timezone

from app.yapilandirma import yapilandirma

_elle_ayarlanan: date | None = None


def simdi() -> datetime:
    return datetime.now(timezone.utc)


def bugun() -> date:
    y = yapilandirma()
    if y.gelistirme:
        if _elle_ayarlanan is not None:
            return _elle_ayarlanan
        if y.sahte_bugun is not None:
            return y.sahte_bugun
    return date.today()


def bugunu_ayarla(gun: date | None) -> None:
    """Yalnızca geliştirme ortamında çalışır. None verilirse gerçek tarihe döner."""
    if not yapilandirma().gelistirme:
        raise PermissionError("Bugünü ayarlamak yalnızca geliştirme ortamında açıktır.")
    global _elle_ayarlanan
    _elle_ayarlanan = gun
