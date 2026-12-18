"""Girişsiz sorularda IP başına dakikada en çok SOHBET_DAKIKADA_SORU soru (bedava kota için).

Sayaç bellekte tutulur; uygulama yeniden başlayınca sıfırlanır. Giriş yapan kullanıcıya uygulanmaz.
"""

import threading
import time
from collections import defaultdict, deque

PENCERE_SN = 60.0

_kilit = threading.Lock()
_istekler: dict[str, deque[float]] = defaultdict(deque)


def izin_var(ip: str, dakikada: int, simdi: float | None = None) -> bool:
    """Bu IP'nin son bir dakikadaki soru sayısı sınırın altındaysa soruyu sayar ve True döner."""
    simdi = time.monotonic() if simdi is None else simdi
    with _kilit:
        liste = _istekler[ip]
        while liste and simdi - liste[0] >= PENCERE_SN:
            liste.popleft()
        if len(liste) >= dakikada:
            return False
        liste.append(simdi)
        return True


def sifirla() -> None:
    with _kilit:
        _istekler.clear()
