"""Anthropic ve OpenRouter okuyucuları (23 Aralık 2026).

Hiçbiri internete çıkmaz: cevaplar httpx.MockTransport ile taklit edilir. Gönderilen istekte dosya
adı ve anahtarın kendisi (başlık dışında) bulunmaz; cevap aynı şemayla doğrulanır.
"""

import json

import httpx
import pytest

from app.okuma import okuyucu_olustur
from app.okuma.alanlar import EK1
from app.okuma.anthropic import AnthropicOkuyucu
from app.okuma.openrouter import OpenRouterOkuyucu
from app.okuma.sahte import hepsi_bos
from app.okuma.sema import TALIMAT, json_semasi
from app.okuma.temel import Belge, OkumaHatasi, ServisHatasi
from app.yapilandirma import Yapilandirma

ANAHTAR = "deneme-anahtari-gizli-456"
PDF = Belge(b"%PDF-1.4 uydurma", "application/pdf")
JPG = Belge(b"\xff\xd8\xff uydurma", "image/jpeg")
VERI = hepsi_bos(None, EK1)


def _istemci(isleyici):
    return httpx.Client(transport=httpx.MockTransport(isleyici))


def anthropic_cevabi(veri):
    return {"content": [{"type": "text", "text": "tamam"},
                        {"type": "tool_use", "name": "kaydet", "id": "t1", "input": veri}],
            "usage": {"input_tokens": 900, "output_tokens": 120}}


def openrouter_cevabi(veri):
    return {"choices": [{"message": {"role": "assistant", "content": json.dumps(veri)}}],
            "usage": {"prompt_tokens": 800, "completion_tokens": 100,
                      "completion_tokens_details": {"reasoning_tokens": 30}}}


def test_anthropic_istegi_ve_cevabi():
    gelen = {}

    def isleyici(istek):
        gelen["adres"] = str(istek.url)
        gelen["basliklar"] = istek.headers
        gelen["govde"] = json.loads(istek.content)
        return httpx.Response(200, json=anthropic_cevabi(VERI))

    okuyucu = AnthropicOkuyucu(ANAHTAR, "claude-model", istemci=_istemci(isleyici))
    sonuc = okuyucu.oku(PDF, EK1)
    assert gelen["adres"] == "https://api.anthropic.com/v1/messages"
    assert gelen["basliklar"]["x-api-key"] == ANAHTAR and gelen["basliklar"]["anthropic-version"]
    govde = gelen["govde"]
    assert govde["model"] == "claude-model" and govde["system"] == TALIMAT
    assert govde["tool_choice"] == {"type": "tool", "name": "kaydet"}
    assert govde["tools"][0]["input_schema"] == json_semasi(EK1)
    blok = govde["messages"][0]["content"][1]
    assert blok["type"] == "document" and blok["source"]["media_type"] == "application/pdf"
    metin = json.dumps(govde)
    assert ANAHTAR not in metin and ".pdf" not in metin and "beklenen" not in metin
    assert sonuc.veri == VERI and sonuc.saglayici == "anthropic"
    assert (sonuc.giris_token, sonuc.cikis_token) == (900, 120)


def test_anthropic_goruntu_blogu():
    gelen = {}

    def isleyici(istek):
        gelen["govde"] = json.loads(istek.content)
        return httpx.Response(200, json=anthropic_cevabi(VERI))

    AnthropicOkuyucu(ANAHTAR, "m", istemci=_istemci(isleyici)).oku(JPG, EK1)
    assert gelen["govde"]["messages"][0]["content"][1]["type"] == "image"


def test_anthropic_arac_cagrisi_yoksa_hata():
    okuyucu = AnthropicOkuyucu(ANAHTAR, "m", istemci=_istemci(
        lambda _: httpx.Response(200, json={"content": [{"type": "text", "text": "{}"}]})))
    with pytest.raises(OkumaHatasi, match="bulunamadı"):
        okuyucu.oku(PDF, EK1)


def test_openrouter_istegi_ve_cevabi():
    gelen = {}

    def isleyici(istek):
        gelen["adres"] = str(istek.url)
        gelen["basliklar"] = istek.headers
        gelen["govde"] = json.loads(istek.content)
        return httpx.Response(200, json=openrouter_cevabi(VERI))

    sonuc = OpenRouterOkuyucu(ANAHTAR, "saglayici/model", istemci=_istemci(isleyici)).oku(PDF, EK1)
    assert gelen["adres"] == "https://openrouter.ai/api/v1/chat/completions"
    assert gelen["basliklar"]["authorization"] == f"Bearer {ANAHTAR}"
    govde = gelen["govde"]
    assert govde["messages"][0] == {"role": "system", "content": TALIMAT}
    assert govde["response_format"]["json_schema"]["schema"] == json_semasi(EK1)
    dosya = govde["messages"][1]["content"][1]
    assert dosya["type"] == "file" and dosya["file"]["filename"] == "belge.pdf"     # gerçek ad gitmez
    assert ANAHTAR not in json.dumps(govde)
    assert sonuc.veri == VERI and sonuc.saglayici == "openrouter" and sonuc.dusunme_token == 30


def test_openrouter_json_olmayan_cevap():
    cevap = {"choices": [{"message": {"content": "merhaba"}}]}
    okuyucu = OpenRouterOkuyucu(ANAHTAR, "m", istemci=_istemci(lambda _: httpx.Response(200, json=cevap)))
    with pytest.raises(OkumaHatasi, match="JSON değil"):
        okuyucu.oku(PDF, EK1)


def test_sema_disi_cevap_kabul_edilmez():
    okuyucu = OpenRouterOkuyucu(ANAHTAR, "m", istemci=_istemci(
        lambda _: httpx.Response(200, json=openrouter_cevabi({"alanlar": {}}))))
    with pytest.raises(OkumaHatasi, match="şemaya uymuyor"):
        okuyucu.oku(PDF, EK1)


@pytest.mark.parametrize("sinif", [AnthropicOkuyucu, OpenRouterOkuyucu])
def test_429_bekleyip_yeniden_dener(sinif):
    sira, uykular = [], []
    cevap = anthropic_cevabi(VERI) if sinif is AnthropicOkuyucu else openrouter_cevabi(VERI)

    def isleyici(_):
        sira.append(1)
        if len(sira) == 1:
            return httpx.Response(429, headers={"retry-after": "3"}, json={"error": {"message": "yavaş"}})
        return httpx.Response(200, json=cevap)

    sonuc = sinif(ANAHTAR, "m", istemci=_istemci(isleyici), uyu=uykular.append).oku(PDF, EK1)
    assert uykular == [3.0] and sonuc.deneme_sayisi == 2


@pytest.mark.parametrize("sinif", [AnthropicOkuyucu, OpenRouterOkuyucu])
def test_sunucu_hatasi_surerse_servis_hatasi(sinif):
    okuyucu = sinif(ANAHTAR, "m", istemci=_istemci(lambda _: httpx.Response(503, json={"error": {"message": "x"}})),
                    uyu=lambda _: None)
    with pytest.raises(ServisHatasi):
        okuyucu.oku(PDF, EK1)


@pytest.mark.parametrize("sinif, degisken", [(AnthropicOkuyucu, "STAJ_CLAUDE_KEY"),
                                             (OpenRouterOkuyucu, "STAJ_OPENROUTER_KEY")])
def test_anahtar_bossa_acik_hata_anahtar_gorunmez(sinif, degisken):
    with pytest.raises(OkumaHatasi, match=degisken):
        sinif("", "m")
    assert ANAHTAR not in repr(sinif(ANAHTAR, "m"))


def test_saglayici_ayardan_secilir():
    ayar = Yapilandirma(jwt_gizli_anahtar="x", okuma_saglayici="anthropic", staj_claude_key=ANAHTAR,
                        okuma_modeli="claude-model")
    assert isinstance(okuyucu_olustur(ayar), AnthropicOkuyucu)
    ayar = Yapilandirma(jwt_gizli_anahtar="x", okuma_saglayici="claude", staj_claude_key=ANAHTAR)
    assert isinstance(okuyucu_olustur(ayar), AnthropicOkuyucu)          # eski ad
    ayar = Yapilandirma(jwt_gizli_anahtar="x", okuma_saglayici="openrouter", staj_openrouter_key=ANAHTAR,
                        okuma_modeli="saglayici/model")
    okuyucu = okuyucu_olustur(ayar)
    assert isinstance(okuyucu, OpenRouterOkuyucu) and okuyucu.model == "saglayici/model"
