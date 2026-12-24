"""Komut satırından deneme e-postası gönderir (sunucuda SMTP ayarlarını denemek için).

    docker compose -f docker-compose.prod.yml exec backend python -m app.eposta_deneme adres@ornek.edu.tr

Yönetim panelindeki "Test e-postası gönder" düğmesiyle aynı metni gönderir; hesap gerekmez.
Parola ekrana yazılmaz; hata olursa yalnızca hatanın türü yazılır.
"""

import sys

from app.bildirim import metinler
from app.bildirim.saglayici import GonderimHatasi, Mesaj, eposta_gondericisi, eposta_yontemi


def gonder(adres: str) -> tuple[bool, str]:
    adres = adres.strip()
    if "@" not in adres:
        return False, "Geçerli bir e-posta adresi yazın."
    konu, metin = metinler.deneme_epostasi(None)
    try:
        eposta_gondericisi().gonder(Mesaj(adres, konu, metin))
    except GonderimHatasi as e:
        return False, f"Gönderilemedi: {e}"
    return True, f"Deneme e-postası gönderildi: {adres} ({eposta_yontemi()})"


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print(__doc__)
        sys.exit(2)
    basarili, sonuc = gonder(sys.argv[1])
    print(sonuc)
    sys.exit(0 if basarili else 1)
