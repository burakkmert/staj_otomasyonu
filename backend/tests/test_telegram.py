"""Telegram: hesabı bağlama, yoklama, Bot API göndericisi ve elle deneme komutu.

İnternete çıkmaz: bağlama sahte Telegram'la, gerçek gönderici httpx'in taklit bağlantısıyla denenir.
Jeton ve sohbet numaraları uydurmadır.
"""

import json
import logging
import re
from datetime import timedelta

import httpx
import pytest
from sqlalchemy import select

from app import giris, saat
from app.bildirim import telegram_bagla as bagla, telegram_deneme, telegram_yoklama
from app.bildirim.saglayici import (
    AliciUlasilamaz, GonderimHatasi, Mesaj, telegram_adresi, telegram_gondericisi, telegram_hazir,
)
from app.bildirim.saglayici.sahte import ENGELLEYENLER, GIDENLER
from app.bildirim.saglayici.telegram import EN_UZUN, TelegramGonderici, parcala
from app.bildirim.saglayici.telegram_sahte import SahteTelegram, engel_guncellemesi, mesaj_guncellemesi
from app.modeller import Kullanici, TelegramKodu
from app.yapilandirma import Yapilandirma, yapilandirma
from tests.test_basvuru import _hazirlik, istemci_ac, okuyucu  # noqa: F401
from tests.test_hoca import baskan

JETON = "123456:uydurma-jeton"
SOHBET = 7000000001


@pytest.fixture(autouse=True)
def _yeniden_giris(monkeypatch):
    monkeypatch.setattr(giris, "YENI_KOD_BEKLEME", timedelta(0))


def kod_al(c) -> str:
    cevap = c.post("/api/ben/telegram/kod")
    assert cevap.status_code == 200, cevap.text
    return cevap.json()["baglanti"].split("?start=")[1]


def yaz(sohbet: int, metin: str, tur: str = "private") -> str | None:
    """Öğrenci bota yazar; botun cevabını verir."""
    once = len(GIDENLER["telegram"])
    telegram_yoklama.isle(SahteTelegram(), mesaj_guncellemesi(sohbet, metin, tur))
    yeni = GIDENLER["telegram"][once:]
    assert all(m.alici == str(sohbet) for m in yeni)
    return yeni[-1].metin if yeni else None


def telegram_bagla(c, sohbet: int) -> None:
    assert yaz(sohbet, f"/start {kod_al(c)}") == bagla.BAGLANDI
    assert c.get("/api/ben").json()["telegram"]["bagli"] is True


def sohbeti(db, no: int = 1) -> int | None:
    db.expire_all()
    return db.scalar(select(Kullanici).where(Kullanici.eposta == f"ogrenci{no}@ornek.test")).telegram_chat_id


# --- bağlama -------------------------------------------------------------------------------


def test_baglama_ve_kaldirma(db):
    c = istemci_ac(1)
    assert c.get("/api/ben").json()["telegram"] == {"bagli": False, "koptu": False, "kullanilabilir": True}
    telegram_bagla(c, SOHBET)
    assert sohbeti(db) == SOHBET
    cevap = c.delete("/api/ben/telegram")
    assert cevap.status_code == 200 and cevap.json()["telegram"]["bagli"] is False
    assert sohbeti(db) is None
    telegram_bagla(c, SOHBET)                          # kaldırdıktan sonra yeniden bağlanabilir


def test_kod_baglantiya_uygun_ve_ozeti_saklanir(db):
    kod = kod_al(istemci_ac(1))
    assert re.fullmatch(r"[A-Za-z0-9_-]{32,64}", kod)
    kayit = db.scalars(select(TelegramKodu)).one()
    assert kod not in kayit.kod_ozeti and kayit.son_gecerlilik - kayit.olusturma == timedelta(minutes=10)


def test_kod_suresi_ayardan_gelir(db, monkeypatch):
    monkeypatch.setattr(yapilandirma(), "telegram_kod_dk", 3)
    cevap = istemci_ac(1).post("/api/ben/telegram/kod").json()
    kayit = db.scalars(select(TelegramKodu)).one()
    assert cevap["gecerlilik_dk"] == 3 and kayit.son_gecerlilik - kayit.olusturma == timedelta(minutes=3)


@pytest.mark.parametrize("gecen, sonuc", [(timedelta(minutes=9, seconds=50), bagla.BAGLANDI),
                                          (timedelta(minutes=10, seconds=10), bagla.GECERSIZ)])
def test_kodun_suresi(db, monkeypatch, gecen, sonuc):
    kod = kod_al(istemci_ac(1))
    simdi = saat.simdi()
    monkeypatch.setattr(bagla.saat, "simdi", lambda: simdi + gecen)
    assert yaz(SOHBET, f"/start {kod}") == sonuc


def test_yeni_kod_eskisini_gecersiz_kilar(db):
    c = istemci_ac(1)
    eski, yeni = kod_al(c), kod_al(c)
    assert yaz(SOHBET, f"/start {eski}") == bagla.GECERSIZ and sohbeti(db) is None
    assert yaz(SOHBET, f"/start {yeni}") == bagla.BAGLANDI


def test_kod_bir_kez_kullanilir(db):
    c = istemci_ac(1)
    kod = kod_al(c)
    assert yaz(SOHBET, f"/start {kod}") == bagla.BAGLANDI
    assert yaz(SOHBET, f"/start {kod}") == bagla.ZATEN_BAGLI       # aynı kişi iki kez bastı
    assert yaz(SOHBET + 1, f"/start {kod}") == bagla.GECERSIZ      # bağlantıyı başkası ele geçirdi
    assert sohbeti(db) == SOHBET
    c.delete("/api/ben/telegram")
    assert yaz(SOHBET, f"/start {kod}") == bagla.GECERSIZ and sohbeti(db) is None


def test_kaldirinca_bekleyen_kod_da_gecersiz(db):
    c = istemci_ac(1)
    kod = kod_al(c)
    c.delete("/api/ben/telegram")
    assert yaz(SOHBET, f"/start {kod}") == bagla.GECERSIZ


def test_bagliyken_yeni_kod_verilmez():
    c = istemci_ac(1)
    telegram_bagla(c, SOHBET)
    assert c.post("/api/ben/telegram/kod").status_code == 409


def test_bir_telegram_hesabi_tek_ogrenciye(db):
    c1, c2 = istemci_ac(1), istemci_ac(2)
    telegram_bagla(c1, SOHBET)
    kod = kod_al(c2)
    assert yaz(SOHBET, f"/start {kod}") == bagla.BASKASINA_BAGLI
    assert sohbeti(db, 1) == SOHBET and sohbeti(db, 2) is None
    c1.delete("/api/ben/telegram")
    assert yaz(SOHBET, f"/start {kod}") == bagla.BAGLANDI          # kod harcanmadı, süresi içinde geçerli
    assert sohbeti(db, 2) == SOHBET


@pytest.mark.parametrize("metin", ["/start", "/start uydurma-kod", "merhaba", "/start a b", ""])
def test_kodsuz_ve_gecersiz_yazilar_baglamaz(db, metin):
    istemci_ac(1)
    assert yaz(SOHBET, metin) in (bagla.TANITIM, bagla.GECERSIZ)
    assert sohbeti(db) is None


def test_grup_sohbeti_yok_sayilir(db):
    kod = kod_al(istemci_ac(1))
    assert yaz(-100, f"/start {kod}", "group") is None and sohbeti(db) is None


def test_bot_engellenince_baglanti_hemen_kalkar(db):
    c = istemci_ac(1)
    telegram_bagla(c, SOHBET)
    telegram_yoklama.isle(SahteTelegram(), engel_guncellemesi(SOHBET))
    assert c.get("/api/ben").json()["telegram"] == {"bagli": False, "koptu": True, "kullanilabilir": True}
    telegram_bagla(c, SOHBET)
    assert c.get("/api/ben").json()["telegram"]["koptu"] is False


def test_ogrenci_ve_komisyon_baglar_danisman_buro_baglayamaz():
    from tests.test_hoca import buro, danisman, uye
    assert baskan().post("/api/ben/telegram/kod").status_code == 200
    assert uye().post("/api/ben/telegram/kod").status_code == 200
    for istemci in (danisman(), buro()):
        assert istemci.post("/api/ben/telegram/kod").status_code == 403
        assert istemci.delete("/api/ben/telegram").status_code == 403
        assert istemci.get("/api/ben").json()["telegram"]["kullanilabilir"] is False


# --- yoklama ------------------------------------------------------------------------------------


class _Kuyruk(SahteTelegram):
    def __init__(self, olaylar):
        super().__init__()
        self.olaylar, self.baslangiclar = olaylar, []

    def guncellemeler(self, baslangic, bekle_sn):
        self.baslangiclar.append(baslangic)
        return [o for o in self.olaylar if baslangic is None or o["update_id"] >= baslangic]


def test_yoklama_kaldigi_yerden_surer_bozuk_olay_durdurmaz(db):
    kod = kod_al(istemci_ac(1))
    g = _Kuyruk([{"update_id": 5, "message": {"bozuk": 1}}, mesaj_guncellemesi(SOHBET, f"/start {kod}", no=6)])
    sonraki = telegram_yoklama.bir_yoklama(g, None)
    assert sonraki == 7 and sohbeti(db) == SOHBET
    assert telegram_yoklama.bir_yoklama(g, sonraki) == 7 and g.baslangiclar == [None, 7]


def test_yoklama_sahtede_ve_jetonsuz_baslamaz(monkeypatch, caplog):
    telegram_yoklama.baslat()
    assert telegram_yoklama._is is None
    monkeypatch.setattr(yapilandirma(), "bildirim_telegram", "telegram")
    caplog.set_level(logging.WARNING, logger="uvicorn.error")
    telegram_yoklama.baslat()
    assert telegram_yoklama._is is None and "TELEGRAM_BOT_TOKEN" in caplog.text


# --- Bot API göndericisi ---------------------------------------------------------------------------


def _gonderici(durum=200, govde=None, hata=None):
    istekler = []

    def cevapla(istek: httpx.Request) -> httpx.Response:
        istekler.append(istek)
        if hata:
            raise hata(f"baglanti yok: {istek.url}")
        return httpx.Response(durum, json=govde if govde is not None else {"ok": True, "result": {}})
    return TelegramGonderici(JETON, httpx.Client(transport=httpx.MockTransport(cevapla))), istekler


def test_send_message_istegi():
    g, istekler = _gonderici()
    g.gonder(Mesaj(str(SOHBET), "Konu", "Merhaba <b>Deniz</b>"))
    assert istekler[0].url == f"https://api.telegram.org/bot{JETON}/sendMessage"
    govde = json.loads(istekler[0].content)
    assert govde["chat_id"] == SOHBET and govde["text"] == "Merhaba <b>Deniz</b>" and "parse_mode" not in govde


def test_get_updates_istegi():
    g, istekler = _gonderici(govde={"ok": True, "result": [{"update_id": 9}]})
    assert g.guncellemeler(None, 25) == [{"update_id": 9}]
    g.guncellemeler(10, 25)
    ilk, ikinci = (json.loads(i.content) for i in istekler)
    assert "offset" not in ilk and ikinci["offset"] == 10 and ikinci["timeout"] == 25
    assert ikinci["allowed_updates"] == ["message", "my_chat_member"]


@pytest.mark.parametrize("durum, aciklama, kalici", [
    (403, "Forbidden: bot was blocked by the user", True),
    (403, "Forbidden: user is deactivated", True),
    (400, "Bad Request: chat not found", True),
    (400, "Bad Request: message text is empty", False),
    (429, "Too Many Requests: retry after 5", False),
    (401, "Unauthorized", False),
    (502, "Bad Gateway", False),
])
def test_hata_turleri(durum, aciklama, kalici):
    g, _ = _gonderici(durum, {"ok": False, "description": aciklama})
    with pytest.raises(GonderimHatasi) as e:
        g.gonder(Mesaj(str(SOHBET), "", "Deneme"))
    assert isinstance(e.value, AliciUlasilamaz) is kalici and aciklama in str(e.value)


@pytest.mark.parametrize("hata", [httpx.ConnectError, httpx.ReadTimeout, None])
def test_jeton_gunlukte_ve_hatada_gorunmez(caplog, hata):
    caplog.set_level(logging.INFO)
    g, _ = _gonderici(404, {"ok": False, "description": f"Not Found {JETON}"}, hata)
    with pytest.raises(GonderimHatasi) as e:
        g.gonder(Mesaj(str(SOHBET), "", "Deneme"))
    assert e.value.__cause__ is None and e.value.__context__ is None
    _gonderici()[0].gonder(Mesaj(str(SOHBET), "", "Deneme"))
    ayar = Yapilandirma(telegram_bot_token=JETON)
    for metin in (str(e.value), repr(g), repr(ayar), caplog.text):
        assert JETON not in metin


def test_uzun_mesaj_satir_sonundan_bolunur():
    satirlar = [f"{i}. madde " + "x" * 90 for i in range(100)]
    parcalar = parcala("\n".join(satirlar))
    assert len(parcalar) > 1 and all(len(p) <= EN_UZUN for p in parcalar)
    assert "\n".join(parcalar).split("\n") == satirlar
    assert parcala("y" * (EN_UZUN + 1)) == ["y" * EN_UZUN, "y"] and parcala("kısa") == ["kısa"]


def test_secim_envden():
    gercek = Yapilandirma(bildirim_telegram="telegram", telegram_bot_token=JETON, telegram_bot_adi="@uydurma_bot")
    assert isinstance(telegram_gondericisi(gercek), TelegramGonderici) and telegram_hazir(gercek)
    assert telegram_adresi(gercek) == "https://t.me/uydurma_bot"
    assert isinstance(telegram_gondericisi(), SahteTelegram) and ".invalid/" in telegram_adresi()
    jetonsuz = Yapilandirma(bildirim_telegram="telegram", telegram_bot_token="", telegram_bot_adi="uydurma_bot")
    assert not telegram_hazir(jetonsuz)
    with pytest.raises(GonderimHatasi):
        telegram_gondericisi(jetonsuz).gonder(Mesaj("1", "", "Deneme"))
    with pytest.raises(ValueError):
        telegram_gondericisi(Yapilandirma(bildirim_telegram="baska"))


def test_jetonsuz_gercek_telegramda_kod_verilmez(monkeypatch):
    c = istemci_ac(1)
    monkeypatch.setattr(yapilandirma(), "bildirim_telegram", "telegram")
    assert c.get("/api/ben").json()["telegram"]["kullanilabilir"] is False
    assert c.post("/api/ben/telegram/kod").status_code == 409


# --- geliştirme uçları ve deneme komutu ---------------------------------------------------------------


def test_sahte_telegram_ucu_yalnizca_sahtede(monkeypatch):
    c = istemci_ac(1)
    cevap = c.post("/api/gelistirme/telegram", json={"chat_id": SOHBET, "metin": f"/start {kod_al(c)}"})
    assert cevap.json()["mesajlar"] == [bagla.BAGLANDI]
    monkeypatch.setattr(yapilandirma(), "bildirim_telegram", "telegram")
    assert c.post("/api/gelistirme/telegram", json={"chat_id": SOHBET}).status_code == 404
    assert c.get(f"/api/gelistirme/telegram/{SOHBET}").status_code == 404


def test_deneme_komutu(db):
    c = istemci_ac(1)
    assert telegram_deneme.calistir("yok@ornek.test")[0] == 1
    kod, yazi = telegram_deneme.calistir("ogrenci1@ornek.test")
    assert kod == 1 and "bağlı değil" in yazi
    telegram_bagla(c, SOHBET)
    kod, yazi = telegram_deneme.calistir("ogrenci1@ornek.test")
    assert kod == 0 and "sahte" in yazi
    assert [m.metin for m in GIDENLER["telegram"]].count(telegram_deneme.METIN) == 1
    ENGELLEYENLER.add(str(SOHBET))
    assert telegram_deneme.calistir("ogrenci1@ornek.test")[0] == 1 and sohbeti(db) is None
