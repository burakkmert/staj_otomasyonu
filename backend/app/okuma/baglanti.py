"""Yönetim panelindeki "Yapay zekâ" kartı: hangi sağlayıcı ve modelin kullanıldığı (salt okunur, .env'den)
ve "Bağlantıyı dene" (seçili sağlayıcıya küçük bir soru-cevap isteği).

Deneme isteğinde belge ya da kişi bilgisi gitmez: uydurma tek bir kaynak cümlesi ve bir soru gider.
Ollama'da önce indirilmiş modellerin listesine bakılır; okuma modeli indirilmemişse söylenir.
"""

import time

from app.okuma.temel import OkumaHatasi
from app.yapilandirma import Yapilandirma, ollama_sohbet_modeli, yapilandirma

DENEME_SORUSU = "Zorunlu staj kaç iş günüdür?"
DENEME_KAYNAGI = "Zorunlu staj 20 iş günüdür."


def saglayici_bilgisi(ayar: Yapilandirma | None = None) -> dict:
    ayar = ayar or yapilandirma()
    saglayici = ayar.okuma_saglayici.strip().lower()
    if saglayici == "claude":
        saglayici = "anthropic"
    bilgi = {"saglayici": saglayici, "okuma_modeli": ayar.okuma_modeli, "sohbet_modeli": ayar.okuma_modeli,
             "yerel": False, "adres": None, "zaman_asimi_sn": None}
    if saglayici == "ollama":
        bilgi.update(okuma_modeli=ayar.ollama_model, sohbet_modeli=ollama_sohbet_modeli(ayar), yerel=True,
                     adres=ayar.ollama_adres, zaman_asimi_sn=ayar.ollama_zaman_asimi_sn)
    elif saglayici == "sahte":
        bilgi.update(okuma_modeli="sahte", sohbet_modeli="sahte", yerel=True)
    return bilgi


def baglantiyi_dene(ayar: Yapilandirma | None = None, ollama_istemci=None, cevaplayici=None) -> dict:
    """Seçili sağlayıcıya küçük bir istek atar. Hata fırlatmaz; sonucu ve nedenini döndürür."""
    from app.sohbet.saglayici import ParcaGirdisi, SohbetServisHatasi, cevaplayici_olustur

    ayar = ayar or yapilandirma()
    bilgi = saglayici_bilgisi(ayar)
    sonuc = {**bilgi, "basarili": False, "mesaj": "", "sure_sn": None, "eksik_modeller": []}
    baslangic = time.monotonic()
    try:
        if bilgi["saglayici"] == "ollama":
            from app.okuma.ollama import model_yuklu_mu, yuklu_modeller

            yukluler = yuklu_modeller(ayar.ollama_adres, istemci=ollama_istemci)
            eksik = [m for m in dict.fromkeys([bilgi["okuma_modeli"], bilgi["sohbet_modeli"]])
                     if not model_yuklu_mu(m, yukluler)]
            if eksik:
                sonuc["eksik_modeller"] = eksik
                sonuc["mesaj"] = ("Ollama'ya ulaşıldı ama model indirilmemiş: " + ", ".join(eksik)
                                  + ". Sunucuda: " + "; ".join(f"ollama pull {m}" for m in eksik))
                return sonuc
        cevaplayici = cevaplayici or cevaplayici_olustur(ayar)
        cevap = cevaplayici.cevapla(DENEME_SORUSU, [ParcaGirdisi(1, "ayarlar", "Deneme", DENEME_KAYNAGI)])
    except (SohbetServisHatasi, OkumaHatasi) as e:
        sonuc["sure_sn"] = round(time.monotonic() - baslangic, 1)
        sonuc["mesaj"] = f"Bağlantı kurulamadı: {e}"
        return sonuc
    sonuc["sure_sn"] = round(time.monotonic() - baslangic, 1)
    sonuc["basarili"] = True
    sonuc["mesaj"] = f"Model cevap verdi ({sonuc['sure_sn']} sn, karar: {cevap.karar})."
    return sonuc
