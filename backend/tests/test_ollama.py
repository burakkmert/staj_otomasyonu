"""Yerel model (Ollama) okuyucusu, soru-cevabı ve yönetim panelindeki bağlantı denemesi.

Gerçek model çağrılmaz: Ollama'nın HTTP cevapları httpx.MockTransport ile taklit edilir.
"""

import base64
import io
import json
from datetime import timedelta

import httpx
import pytest
from PIL import Image
from sqlalchemy import select

from app import okuma_isi, saat
from app.modeller import Belge as BelgeKaydi
from app.okuma import baglanti, okuyucu_olustur
from app.okuma.alanlar import EK1
from app.okuma.ollama import OllamaOkuyucu, goruntulere_cevir, model_yuklu_mu, yuklu_modeller
from app.okuma.sahte import hepsi_bos
from app.okuma.sema import TALIMAT, json_semasi
from app.okuma.temel import Belge, OkumaHatasi, ServisHatasi
from app.sohbet.istem import CEVAP_SEMASI
from app.sohbet.saglayici import ParcaGirdisi, SohbetServisHatasi, cevaplayici_olustur
from app.sohbet.saglayici.mesajli import MesajliCevaplayici
from app.yapilandirma import Yapilandirma
from tests.test_basvuru import _bos_okuyucuyla, _hazirlik, detay, okuyucu  # noqa: F401
from tests.test_hoca import baskan, uye

ADRES = "http://ollama.ornek.test:11434"
OLLAMA_DEGISKENLERI = ("OLLAMA_ADRES", "OLLAMA_MODEL", "OLLAMA_SOHBET_MODEL", "OLLAMA_ZAMAN_ASIMI_SN",
                       "OLLAMA_SOHBET_ZAMAN_ASIMI_SN", "OLLAMA_GORUNTU_GENISLIGI", "OLLAMA_BAGLAM")


@pytest.fixture(autouse=True)
def _ollama_ayarlari_bos(monkeypatch):
    """Geliştiricinin .env'indeki OLLAMA_* satırları varsayılan değer testlerini bozmasın."""
    for degisken in OLLAMA_DEGISKENLERI:
        monkeypatch.delenv(degisken, raising=False)
VERI = hepsi_bos(None, EK1)


def _pdf(sayfa: int = 2, genislik: int = 1200) -> bytes:
    sayfalar = [Image.new("RGB", (genislik, round(genislik * 1.414)), "white") for _ in range(sayfa)]
    tampon = io.BytesIO()
    sayfalar[0].save(tampon, "PDF", save_all=True, append_images=sayfalar[1:])
    return tampon.getvalue()


def _png(genislik: int = 2000, yukseklik: int = 1000) -> bytes:
    tampon = io.BytesIO()
    Image.new("RGB", (genislik, yukseklik), "white").save(tampon, "PNG")
    return tampon.getvalue()


def _istemci(isleyici):
    return httpx.Client(transport=httpx.MockTransport(isleyici))


def ollama_cevabi(veri) -> dict:
    return {"model": "qwen2.5vl:3b", "message": {"role": "assistant", "content": json.dumps(veri)},
            "done": True, "prompt_eval_count": 1500, "eval_count": 200}


def _okuyucu(isleyici, uykular=None, **kw) -> OllamaOkuyucu:
    return OllamaOkuyucu(ADRES, "qwen2.5vl:3b", istemci=_istemci(isleyici),
                         uyu=(uykular.append if uykular is not None else lambda _: None), **kw)


# --- istek biçimi ------------------------------------------------------------------------


def test_istek_bicimi_pdf_sayfalari_goruntu_olarak_gider():
    gelen = {}

    def isleyici(istek):
        gelen["adres"] = str(istek.url)
        gelen["govde"] = json.loads(istek.content)
        return httpx.Response(200, json=ollama_cevabi(VERI))

    sonuc = _okuyucu(isleyici, goruntu_genisligi=800, baglam=8192).oku(Belge(_pdf(2), "application/pdf"), EK1)
    assert gelen["adres"] == f"{ADRES}/api/chat"
    govde = gelen["govde"]
    assert govde["model"] == "qwen2.5vl:3b" and govde["stream"] is False
    assert govde["format"] == json_semasi(EK1)                       # öteki okuyucularla aynı şema
    assert govde["options"] == {"temperature": 0, "num_ctx": 8192}
    sistem, kullanici = govde["messages"]
    assert sistem == {"role": "system", "content": TALIMAT}           # aynı istem
    assert kullanici["role"] == "user" and "alan" in kullanici["content"].lower()
    assert len(kullanici["images"]) == 2                              # sayfa başına bir görüntü
    goruntu = Image.open(io.BytesIO(base64.b64decode(kullanici["images"][0])))
    assert goruntu.format == "JPEG" and goruntu.width == 800
    metin = json.dumps(govde)
    assert ".pdf" not in metin and "beklenen" not in metin and "application/pdf" not in metin
    assert sonuc.veri == VERI and sonuc.saglayici == "ollama" and sonuc.model == "qwen2.5vl:3b"
    assert (sonuc.giris_token, sonuc.cikis_token, sonuc.deneme_sayisi) == (1500, 200, 1)


def test_fotograf_kucultulur_kucuk_goruntu_buyutulmez():
    buyuk = goruntulere_cevir(_png(2000, 1000), "image/png", 1024)
    assert len(buyuk) == 1 and Image.open(io.BytesIO(buyuk[0])).size == (1024, 512)
    kucuk = goruntulere_cevir(_png(600, 300), "image/png", 1024)
    assert Image.open(io.BytesIO(kucuk[0])).size == (600, 300)


def test_bozuk_belge_okuma_hatasi():
    with pytest.raises(OkumaHatasi, match="görüntüye çevrilemedi"):
        goruntulere_cevir(b"%PDF-1.4 bozuk", "application/pdf", 1024)


def test_ikinci_bakista_kutu_metni_ve_goruntusu_ayni_mesajda():
    from app.okuma.mesajli import Parca

    okuyucu = _okuyucu(lambda _: httpx.Response(200, json=ollama_cevabi({})))
    govde = okuyucu._govde("talimat", [Parca(metin="1. kutu"), Parca(icerik=_png(), mime_turu="image/png"),
                                        Parca(metin="2. kutu"), Parca(icerik=_png(), mime_turu="image/png")], {})
    kullanicilar = govde["messages"][1:]
    assert [m["content"] for m in kullanicilar] == ["1. kutu", "2. kutu"]
    assert [len(m["images"]) for m in kullanicilar] == [1, 1]


def test_json_olmayan_ya_da_sema_disi_cevap_kabul_edilmez():
    bozuk = {"message": {"content": "Elbette! İşte cevap:"}}
    with pytest.raises(OkumaHatasi, match="JSON değil"):
        _okuyucu(lambda _: httpx.Response(200, json=bozuk)).oku(Belge(_png(), "image/png"), EK1)
    with pytest.raises(OkumaHatasi, match="şemaya uymuyor"):
        _okuyucu(lambda _: httpx.Response(200, json=ollama_cevabi({"x": 1}))).oku(Belge(_png(), "image/png"), EK1)


# --- zaman aşımı ve yeniden deneme ----------------------------------------------------------


def test_zaman_asimi_ayardan_gelir_varsayilan_uzun():
    varsayilan = okuyucu_olustur(Yapilandirma(jwt_gizli_anahtar="x", okuma_saglayici="ollama"))
    assert isinstance(varsayilan, OllamaOkuyucu)
    assert varsayilan.zaman_asimi == 900 and varsayilan._istemci.timeout.read == 900
    assert varsayilan.adres == "http://ollama:11434/api/chat" and varsayilan.model == "qwen2.5vl:3b"
    ayar = Yapilandirma(jwt_gizli_anahtar="x", okuma_saglayici="ollama", ollama_adres=ADRES + "/",
                        ollama_model="gemma3:4b", ollama_zaman_asimi_sn=60)
    okuyucu = okuyucu_olustur(ayar)
    assert okuyucu._istemci.timeout.read == 60 and okuyucu.model == "gemma3:4b"
    assert okuyucu.adres == f"{ADRES}/api/chat"


def test_zaman_asiminda_hemen_yinelenmez_servis_hatasi():
    sira = []

    def isleyici(istek):
        sira.append(1)
        raise httpx.ReadTimeout("yavaş", request=istek)

    with pytest.raises(ServisHatasi, match="zamanında cevap vermedi"):
        _okuyucu(isleyici).oku(Belge(_png(), "image/png"), EK1)
    assert len(sira) == 1


def test_baglanti_kopunca_bir_kez_yeniden_dener():
    sira, uykular = [], []

    def isleyici(istek):
        sira.append(1)
        if len(sira) == 1:
            raise httpx.ConnectError("model yükleniyor", request=istek)
        return httpx.Response(200, json=ollama_cevabi(VERI))

    sonuc = _okuyucu(isleyici, uykular).oku(Belge(_png(), "image/png"), EK1)
    assert sonuc.deneme_sayisi == 2 and len(uykular) == 1


def test_sunucu_hatasi_surerse_servis_hatasi():
    sira = []

    def isleyici(_):
        sira.append(1)
        return httpx.Response(500, json={"error": "model belleğe sığmadı"})

    with pytest.raises(ServisHatasi, match="500"):
        _okuyucu(isleyici).oku(Belge(_png(), "image/png"), EK1)
    assert len(sira) == 2                                  # ilk istek + bir yeniden deneme


def test_model_indirilmemisse_belge_bekler():
    with pytest.raises(ServisHatasi, match="ollama pull qwen2.5vl:3b"):
        _okuyucu(lambda _: httpx.Response(404, json={"error": "model 'qwen2.5vl:3b' not found"})).oku(
            Belge(_png(), "image/png"), EK1)


def test_model_bossa_acik_hata():
    with pytest.raises(OkumaHatasi, match="OLLAMA_MODEL"):
        OllamaOkuyucu(ADRES, "")


def test_zaman_asiminda_belge_okuma_bekliyorda_kalir_sonra_yeniden_okunur(okuyucu, db):  # noqa: F811
    def isleyici(istek):
        raise httpx.ReadTimeout("yavaş", request=istek)

    c, bid = _bos_okuyucuyla("01", _okuyucu(isleyici))
    d = detay(c, bid)
    assert d["belgeler"]["EK-1"]["okuma_durumu"] == "okuma_bekliyor"
    belge = db.scalar(select(BelgeKaydi))
    assert "zamanında cevap vermedi" in belge.okuma_hatasi
    belge.sonraki_deneme = saat.simdi() - timedelta(minutes=1)
    db.commit()
    okuma_isi.bekleyenleri_isle(okuyucu=okuyucu)
    assert detay(c, bid)["belgeler"]["EK-1"]["okuma_durumu"] == "okundu"


def test_onbellek_anahtari_goruntu_genisligine_bagli():
    a = OllamaOkuyucu(ADRES, "m", goruntu_genisligi=1024)
    b = OllamaOkuyucu(ADRES, "m", goruntu_genisligi=1280)
    assert okuma_isi.onbellek_anahtari("ozet", EK1, a) != okuma_isi.onbellek_anahtari("ozet", EK1, b)


# --- soru-cevap ------------------------------------------------------------------------------


PARCALAR = [ParcaGirdisi(1, "ayarlar", "Staj süresi", "Zorunlu staj 20 iş günüdür.")]
SOHBET_CEVABI = {"karar": "cevap", "cevap": "Staj 20 iş günüdür.", "kaynak_nolari": [1]}


def _cevaplayici(isleyici, uykular=None, yeniden_deneme=1):
    okuyucu = OllamaOkuyucu(ADRES, "qwen3:4b")
    return MesajliCevaplayici(okuyucu, istemci=_istemci(isleyici), yeniden_deneme=yeniden_deneme,
                              uyu=(uykular.append if uykular is not None else lambda _: None))


def test_sohbet_modeli_ayri_bos_ise_okuma_modeli():
    ayar = Yapilandirma(jwt_gizli_anahtar="x", okuma_saglayici="ollama", ollama_model="qwen2.5vl:3b",
                        ollama_sohbet_model="qwen3:4b", ollama_sohbet_zaman_asimi_sn=45)
    cevaplayici = cevaplayici_olustur(ayar)
    assert (cevaplayici.saglayici, cevaplayici.model) == ("ollama", "qwen3:4b")
    assert cevaplayici._istemci.timeout.read == 45
    ayar = Yapilandirma(jwt_gizli_anahtar="x", okuma_saglayici="ollama", ollama_model="qwen2.5vl:3b")
    assert cevaplayici_olustur(ayar).model == "qwen2.5vl:3b"


def test_sohbet_istek_bicimi_ve_cevabi():
    gelen = {}

    def isleyici(istek):
        gelen["adres"] = str(istek.url)
        gelen["govde"] = json.loads(istek.content)
        return httpx.Response(200, json=ollama_cevabi(SOHBET_CEVABI))

    cevap = _cevaplayici(isleyici).cevapla("Staj kaç gün?", PARCALAR)
    assert gelen["adres"] == f"{ADRES}/api/chat"
    govde = gelen["govde"]
    assert govde["model"] == "qwen3:4b" and govde["format"] == CEVAP_SEMASI and govde["stream"] is False
    assert all("images" not in m for m in govde["messages"])           # yalnızca metin
    assert "Staj kaç gün?" in govde["messages"][1]["content"]
    assert cevap.karar == "cevap" and cevap.kaynak_nolari == [1] and cevap.saglayici == "ollama"
    assert (cevap.giris_token, cevap.cikis_token) == (1500, 200)


def test_sohbet_baglanti_kopunca_bir_kez_yeniden_dener():
    sira, uykular = [], []

    def isleyici(istek):
        sira.append(1)
        if len(sira) == 1:
            return httpx.Response(503, json={"error": "yükleniyor"})
        return httpx.Response(200, json=ollama_cevabi(SOHBET_CEVABI))

    assert _cevaplayici(isleyici, uykular).cevapla("Staj kaç gün?", PARCALAR).cevap_var
    assert len(sira) == 2 and len(uykular) == 1


def test_sohbet_hata_surerse_soru_komisyona_duser():
    sira = []

    def isleyici(istek):
        sira.append(1)
        raise httpx.ConnectError("kapalı", request=istek)

    with pytest.raises(SohbetServisHatasi, match="ulaşılamadı"):
        _cevaplayici(isleyici).cevapla("Staj kaç gün?", PARCALAR)
    assert len(sira) == 2


def test_sohbet_zaman_asimi_yinelenmez():
    sira = []

    def isleyici(istek):
        sira.append(1)
        raise httpx.ReadTimeout("yavaş", request=istek)

    with pytest.raises(SohbetServisHatasi, match="zamanında"):
        _cevaplayici(isleyici).cevapla("Staj kaç gün?", PARCALAR)
    assert len(sira) == 1


def test_sohbet_bozuk_cevap():
    with pytest.raises(SohbetServisHatasi):
        _cevaplayici(lambda _: httpx.Response(200, json={"message": {"content": "merhaba"}})).cevapla(
            "Staj kaç gün?", PARCALAR)


# --- yönetim paneli -------------------------------------------------------------------------


def _ollama_ayari(**kw) -> Yapilandirma:
    return Yapilandirma(jwt_gizli_anahtar="x", okuma_saglayici="ollama", ollama_adres=ADRES,
                        ollama_model="qwen2.5vl:3b", **kw)


def test_yuklu_modeller_listesi():
    def isleyici(istek):
        assert str(istek.url) == f"{ADRES}/api/tags"
        return httpx.Response(200, json={"models": [{"name": "qwen2.5vl:3b"}, {"name": "gemma3:latest"}]})

    yukluler = yuklu_modeller(ADRES, istemci=_istemci(isleyici))
    assert yukluler == ["qwen2.5vl:3b", "gemma3:latest"]
    assert model_yuklu_mu("gemma3", yukluler) and not model_yuklu_mu("gemma3:4b", yukluler)


def test_baglanti_denemesi_ollama_basarili():
    tags = _istemci(lambda _: httpx.Response(200, json={"models": [{"name": "qwen2.5vl:3b"}]}))
    cevaplayici = _cevaplayici(lambda _: httpx.Response(200, json=ollama_cevabi(SOHBET_CEVABI)))
    sonuc = baglanti.baglantiyi_dene(_ollama_ayari(), ollama_istemci=tags, cevaplayici=cevaplayici)
    assert sonuc["basarili"] is True and sonuc["saglayici"] == "ollama" and sonuc["yerel"] is True
    assert sonuc["okuma_modeli"] == sonuc["sohbet_modeli"] == "qwen2.5vl:3b" and sonuc["adres"] == ADRES


def test_baglanti_denemesi_eksik_modeli_soyler():
    tags = _istemci(lambda _: httpx.Response(200, json={"models": [{"name": "qwen2.5vl:3b"}]}))
    sonuc = baglanti.baglantiyi_dene(_ollama_ayari(ollama_sohbet_model="qwen3:4b"), ollama_istemci=tags)
    assert sonuc["basarili"] is False and sonuc["eksik_modeller"] == ["qwen3:4b"]
    assert "ollama pull qwen3:4b" in sonuc["mesaj"]


def test_baglanti_denemesi_ulasilamazsa_nedenini_soyler():
    def isleyici(istek):
        raise httpx.ConnectError("kapalı", request=istek)

    sonuc = baglanti.baglantiyi_dene(_ollama_ayari(), ollama_istemci=_istemci(isleyici))
    assert sonuc["basarili"] is False and "Ollama'ya ulaşılamadı" in sonuc["mesaj"]


def test_panel_saglayiciyi_gosterir_ve_dener():
    # Testlerde sağlayıcı sahte: dışarıya istek gitmez
    bilgi = baskan().get("/api/yonetim/yapay-zeka").json()
    assert bilgi["saglayici"] == "sahte" and bilgi["okuma_modeli"] == "sahte"
    sonuc = baskan().post("/api/yonetim/yapay-zeka/dene").json()
    assert sonuc["basarili"] is True and "cevap verdi" in sonuc["mesaj"]


def test_panel_yalnizca_baskan():
    assert uye().get("/api/yonetim/yapay-zeka").status_code == 403
    assert uye().post("/api/yonetim/yapay-zeka/dene").status_code == 403
