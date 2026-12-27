"""E-posta, SMTP ile (okulun sunucusu, bir gönderim servisi ya da Gmail; docs/kurulum.md).
Geliştirmede sunucu Mailpit kapsayıcısı olabilir: posta dışarı çıkmaz, http://localhost:8025'te görünür.
Kullanıcı adı ve parola .env'den gelir; parola günlüğe ve ekrana yazılmaz.

İleti, elle yazılmış sıradan bir Gmail iletisine benzer: From satırında giriş yapılan hesap, Date ve
Message-ID başlıkları, UTF-8 ve quoted-printable düz metin. EPOSTA_HTML=1 ise aynı içeriğin sade HTML
hâli de eklenir (multipart/alternative); varsayılan yalnızca düz metin. Komisyon adresi From'a değil Reply-To'ya yazılır."""

import html
import secrets
import smtplib
from email.message import EmailMessage
from email.utils import formatdate, make_msgid, parseaddr

from app.bildirim.saglayici.temel import GonderimHatasi, Mesaj, demo_adresine_gonderme


def _alan_adi(gonderen: str) -> str | None:
    """Message-ID'nin alan adı gönderen adresinden gelir; adres yoksa sunucunun adı kullanılır."""
    alan = parseaddr(gonderen)[1].rpartition("@")[2].strip()
    return alan or None


def html_metni(metin: str) -> str:
    """Düz metnin sade HTML hâli: boş satırla ayrılan bölümler paragraf, satır sonları <br>."""
    paragraflar = [p for p in metin.strip().split("\n\n") if p.strip()]
    govde = "".join(
        "<p>" + "<br>\n".join(html.escape(satir) for satir in p.strip().split("\n")) + "</p>\n"
        for p in paragraflar)
    return f'<div dir="ltr">\n{govde}</div>\n'


def ileti_olustur(gonderen: str, mesaj: Mesaj, yanit_adresi: str | None = None,
                  html_ekle: bool = False) -> EmailMessage:
    eposta = EmailMessage()
    eposta["From"] = gonderen
    eposta["To"] = mesaj.alici
    if yanit_adresi:
        eposta["Reply-To"] = yanit_adresi
    eposta["Subject"] = mesaj.konu
    eposta["Date"] = formatdate(localtime=True)
    eposta["Message-ID"] = make_msgid(domain=_alan_adi(gonderen))
    eposta.set_content(mesaj.metin, subtype="plain", charset="utf-8", cte="quoted-printable")
    if html_ekle:
        eposta.add_alternative(html_metni(mesaj.metin), subtype="html", charset="utf-8", cte="quoted-printable")
        for parca in eposta.iter_parts():       # MIME-Version yalnızca en üstte olur
            del parca["MIME-Version"]
        eposta.set_boundary(secrets.token_hex(14))   # --goster'de de görünsün
    return eposta


class SmtpGonderici:
    kanal = "eposta"

    def __init__(self, sunucu: str, port: int, gonderen: str, kullanici: str = "", sifre: str = "",
                 tls: bool = False, zaman_asimi: float = 10.0, ssl: bool = False,
                 yanit_adresi: str | None = None, html_ekle: bool = False):
        self.sunucu, self.port, self.gonderen = sunucu, port, gonderen
        self._kullanici, self._sifre, self.tls, self.zaman_asimi = kullanici, sifre, tls, zaman_asimi
        self.ssl, self.yanit_adresi, self.html_ekle = ssl, yanit_adresi, html_ekle
        self.son_ileti: EmailMessage | None = None      # app.eposta_deneme --goster için

    def __repr__(self) -> str:      # parola görünmesin
        return f"SmtpGonderici({self.sunucu}:{self.port})"

    @demo_adresine_gonderme
    def gonder(self, mesaj: Mesaj) -> None:
        if not parseaddr(self.gonderen)[1]:
            raise GonderimHatasi("E-posta gönderilemedi: gönderen adresi yok (SMTP_KULLANICI)")
        eposta = ileti_olustur(self.gonderen, mesaj, self.yanit_adresi, self.html_ekle)
        self.son_ileti = eposta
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
