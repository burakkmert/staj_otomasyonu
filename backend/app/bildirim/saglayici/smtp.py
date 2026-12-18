"""E-posta, SMTP ile. Geliştirmede sunucu Mailpit kapsayıcısıdır: posta dışarı çıkmaz,
http://localhost:8025 adresinde görünür. Kullanıcı adı ve parola .env'den gelir."""

import smtplib
from email.message import EmailMessage
from email.utils import formatdate, make_msgid

from app.bildirim.saglayici.temel import GonderimHatasi, Mesaj


class SmtpGonderici:
    kanal = "eposta"

    def __init__(self, sunucu: str, port: int, gonderen: str, kullanici: str = "", sifre: str = "",
                 tls: bool = False, zaman_asimi: float = 10.0):
        self.sunucu, self.port, self.gonderen = sunucu, port, gonderen
        self._kullanici, self._sifre, self.tls, self.zaman_asimi = kullanici, sifre, tls, zaman_asimi

    def __repr__(self) -> str:      # parola görünmesin
        return f"SmtpGonderici({self.sunucu}:{self.port})"

    def gonder(self, mesaj: Mesaj) -> None:
        eposta = EmailMessage()
        eposta["From"] = self.gonderen
        eposta["To"] = mesaj.alici
        eposta["Subject"] = mesaj.konu
        eposta["Date"] = formatdate(localtime=False)
        eposta["Message-ID"] = make_msgid(domain="staj.ornek.test")
        eposta.set_content(mesaj.metin)
        try:
            with smtplib.SMTP(self.sunucu, self.port, timeout=self.zaman_asimi) as baglanti:
                if self.tls:
                    baglanti.starttls()
                if self._kullanici:
                    baglanti.login(self._kullanici, self._sifre)
                baglanti.send_message(eposta)
        except (OSError, smtplib.SMTPException) as e:
            raise GonderimHatasi(f"E-posta gönderilemedi: {type(e).__name__}") from e
