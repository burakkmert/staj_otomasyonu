"""Komut satırından deneme e-postası gönderir (sunucuda SMTP ayarlarını denemek için).

    docker compose -f docker-compose.prod.yml exec backend python -m app.eposta_deneme adres@ornek.edu.tr
    docker compose -f docker-compose.prod.yml exec backend python -m app.eposta_deneme --goster adres@ornek.edu.tr
    docker compose -f docker-compose.prod.yml exec backend python -m app.eposta_deneme --yanitsiz adres@ornek.edu.tr

Yönetim panelindeki "Test e-postası gönder" düğmesiyle aynı metni gönderir; hesap gerekmez.
--goster: gönderilen iletinin bütün başlıklarını (ve her parçanın türünü) yazar.
--yanitsiz: bu denemede Reply-To başlığı eklenmez (bütün e-postalar için: KOMISYON_YANIT_ADRESI_KULLAN=0).
Parola iletide olmadığı için ekrana da yazılmaz; hata olursa yalnızca hatanın türü yazılır.
"""

import sys
from email.message import EmailMessage

from app.bildirim import metinler
from app.bildirim.saglayici import GonderimHatasi, Mesaj, eposta_gondericisi, eposta_yontemi
from app.bildirim.saglayici.smtp import SmtpGonderici, ileti_olustur
from app.yapilandirma import yapilandirma


def basliklari_yaz(ileti: EmailMessage) -> str:
    """İletinin başlıkları ve parçalarının başlıkları (gövde yazılmaz)."""
    satirlar = [f"{ad}: {deger}" for ad, deger in ileti.items()]
    for i, parca in enumerate(ileti.iter_parts(), 1):
        satirlar.append(f"--- parça {i}")
        satirlar.extend(f"  {ad}: {deger}" for ad, deger in parca.items())
    return "\n".join(satirlar)


def gonder(adres: str, goster: bool = False, yanitsiz: bool = False) -> tuple[bool, str]:
    adres = adres.strip()
    if "@" not in adres:
        return False, "Geçerli bir e-posta adresi yazın."
    ayar = yapilandirma()
    konu, metin = metinler.deneme_epostasi(None)
    mesaj = Mesaj(adres, konu, metin)
    gonderici = eposta_gondericisi()
    yanit_adresi = None if yanitsiz else ayar.yanit_adresi
    if isinstance(gonderici, SmtpGonderici) and yanitsiz:
        gonderici.yanit_adresi = None
    ek = []
    if ayar.gonderen_uyarisi:
        ek.append(f"UYARI: {ayar.gonderen_uyarisi}")
    try:
        gonderici.gonder(mesaj)
        basarili, sonuc = True, f"Deneme e-postası gönderildi: {adres} ({eposta_yontemi()})"
    except GonderimHatasi as e:
        basarili, sonuc = False, f"Gönderilemedi: {e}"
    if goster:
        if isinstance(gonderici, SmtpGonderici) and gonderici.son_ileti is not None:
            ileti = gonderici.son_ileti
        else:   # SMTP seçili değil: SMTP seçilseydi gidecek iletinin başlıkları
            ileti = ileti_olustur(ayar.gonderen, mesaj, yanit_adresi, ayar.eposta_html)
        ek.append("Başlıklar:\n" + basliklari_yaz(ileti))
    return basarili, "\n".join([sonuc, *ek])


if __name__ == "__main__":
    argumanlar = sys.argv[1:]
    secenekler = {"--goster", "--yanitsiz"}
    goster, yanitsiz = "--goster" in argumanlar, "--yanitsiz" in argumanlar
    argumanlar = [a for a in argumanlar if a not in secenekler]
    if len(argumanlar) != 1:
        print(__doc__)
        sys.exit(2)
    basarili, sonuc = gonder(argumanlar[0], goster, yanitsiz)
    print(sonuc)
    sys.exit(0 if basarili else 1)
