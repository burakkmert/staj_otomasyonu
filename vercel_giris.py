"""Vercel'deki arka uç işlevinin giriş noktası (docs/vercel.md). Docker bu dosyayı kullanmaz.

Arka uç kodu backend/ altındadır; Docker'da klasörler kapsayıcıya bağlanır (/bos_formlar, /docs, /veri).
Vercel'de dosyalar işlevin içinde depo düzeniyle durur: burada yolları bu dosyanın yerine göre verip
backend/'i Python yoluna ekleriz. Ayar zaten verilmişse (Vercel panelinde) ona dokunulmaz.
"""

import os
import sys
from pathlib import Path

KOK = Path(__file__).resolve().parent
sys.path.insert(0, str(KOK / "backend"))

os.environ.setdefault("BOS_FORMLAR_KLASORU", str(KOK / "bos_formlar"))
os.environ.setdefault("SOHBET_KAYNAK_DOSYASI", str(KOK / "docs" / "güncel_ayarlar.md"))
os.environ.setdefault("VERI_KLASORU", "/tmp/veri")   # DEPOLAMA=blob iken belgeler buraya yazılmaz

from app.main import app  # noqa: E402,F401
