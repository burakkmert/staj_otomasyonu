"""E-posta, SMTP ile (okulun sunucusu, bir gönderim servisi ya da Gmail; docs/kurulum.md).
Geliştirmede sunucu Mailpit kapsayıcısı olabilir: posta dışarı çıkmaz, http://localhost:8025'te görünür.
Kullanıcı adı ve parola .env'den gelir; parola günlüğe ve ekrana yazılmaz."""

import smtplib
from email.message import EmailMessage
from email.utils import formatdate, make_msgid, parseaddr

from app.bildirim.saglayici.temel import GonderimHatasi, Mesaj


def _alan_adi(gonderen: str) -> str | None:
    """Message-ID'nin alan adı gönderen adresinden gelir; adres yoksa sunucunun adı kullanılır."""
    alan = parseaddr(gonderen)[1].rpartition("@")[2].strip()
    return alan or None


class SmtpGonderici:
    kanal = "eposta"

    def __init__(self, sunucu: str, port: int, gonderen: str, kullanici: str = "", sifre: str = "",
                 tls: bool = False, zaman_asimi: float = 10.0, ssl: bool = False):
        self.sunucu, self.port, self.gonderen = sunucu, port, gonderen
        self._kullanici, self._sifre, self.tls, self.zaman_asimi = kullanici, sifre, tls, zaman_asimi
        self.ssl = ssl

    def __repr__(self) -> str:      # parola görünmesin
        return f"SmtpGonderici({self.sunucu}:{self.port})"

    def gonder(self, mesaj: Mesaj) -> None:
        eposta = EmailMessage()
        eposta["From"] = self.gonderen
        eposta["To"] = mesaj.alici
        eposta["Subject"] = mesaj.konu
        eposta["Date"] = formatdate(localtime=False)
        eposta["Message-ID"] = make_msgid(domain=_alan_adi(self.gonderen))
        eposta.set_content(mesaj.metin)
        try:
            sinif = smtplib.SMTP_SSL if self.ssl else smtplib.SMTP
            with sinif(self.sunucu, self.port, timeout=self.zaman_asimi) as baglanti:
                if self.tls and not self.ssl:
                    baglanti.starttls()
                if self._kullanici:
                    baglanti.login(self._kullanici, self._sifre)
                baglanti.send_message(eposta)
        except (OSError, smtplib.SMTPException) as e:
            raise GonderimHatasi(f"E-posta gönderilemedi: {type(e).__name__}") from e
