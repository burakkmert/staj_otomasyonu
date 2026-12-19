"""Bağlı hesaba tek deneme mesajı atar (yalnızca geliştirmede, elle).

    docker compose exec backend python -m app.bildirim.telegram_deneme --eposta ogrenci1@ornek.test
"""

import argparse
import sys

from sqlalchemy import select

from app.bildirim.saglayici import (
    AliciUlasilamaz, GonderimHatasi, Mesaj, telegram_gercek_mi, telegram_gondericisi, telegram_hazir,
)
from app.bildirim.telegram_bagla import baglantiyi_kopar
from app.modeller import Kullanici
from app.veritabani import OturumYap
from app.yapilandirma import yapilandirma

METIN = "Deneme mesajı: staj bildirimlerin buraya gelecek."


def calistir(eposta: str) -> tuple[int, str]:
    """(çıkış kodu, ekrana yazılacak yazı) döndürür."""
    if not yapilandirma().gelistirme:
        return 1, "Bu komut yalnızca geliştirme ortamında çalışır."
    if not telegram_hazir():
        return 1, "TELEGRAM_BOT_TOKEN ya da TELEGRAM_BOT_ADI .env'de boş."
    with OturumYap() as db:
        kullanici = db.scalar(select(Kullanici).where(Kullanici.eposta == eposta.strip().lower()))
        if kullanici is None:
            return 1, f"{eposta} adresli hesap yok."
        chat_id = kullanici.telegram_chat_id
        if chat_id is None:
            return 1, f"{eposta} hesabına Telegram bağlı değil. Önce siteden \"Telegram'dan bildirim al\" düğmesiyle bağla."
        try:
            telegram_gondericisi().gonder(Mesaj(str(chat_id), "Deneme", METIN))
        except AliciUlasilamaz as e:
            baglantiyi_kopar(db, chat_id)
            db.commit()
            return 1, f"{e}. Bağlantı kaldırıldı; siteden yeniden bağla."
        except GonderimHatasi as e:
            return 1, str(e)
    if not telegram_gercek_mi():
        return 0, "BILDIRIM_TELEGRAM=sahte: mesaj gerçekten gitmedi, yalnızca denendi."
    return 0, "Mesaj gönderildi."


if __name__ == "__main__":
    ayristirici = argparse.ArgumentParser(description="Bağlı Telegram hesabına tek deneme mesajı atar.")
    ayristirici.add_argument("--eposta", required=True, help="Telegram'ı bağlı hesabın e-postası")
    kod, yazi = calistir(ayristirici.parse_args().eposta)
    print(yazi)
    sys.exit(kod)
