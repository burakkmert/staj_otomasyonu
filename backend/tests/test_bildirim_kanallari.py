"""Bildirim kanalları (6. aşama; hoca_kararlari 9. bölüm): e-posta (günlük, SMTP, deneme düğmesi),
bu cihazda bildirim (web push), komisyon için Telegram, büroya SGK listesi hatırlatması.

Hiçbir şey dışarı gitmez: e-posta ve Telegram sahte, push sahte; gerçek push şifrelemesi yerelde
çözülerek denenir."""

import logging
import struct
from datetime import date

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from sqlalchemy import select

from app import saat
from app.bildirim import gonderim, kurallar, metinler, push
from app.bildirim.saglayici import eposta_gondericisi
from app.bildirim.saglayici import sahte as sahte_saglayici
from app.bildirim.saglayici.gunluk import GunlukGonderici
from app.bildirim.saglayici.sahte import GIDENLER, HATALI_KANALLAR
from app.bildirim.saglayici.smtp import SmtpGonderici
from app.bildirim.saglayici.temel import Mesaj
from app.modeller import Basvuru, BasvuruDurumu, Bildirim, Kullanici, PushAboneligi
from app.sohbet import cevapla
from app.yapilandirma import Yapilandirma
from tests.test_basvuru import _hazirlik, istemci_ac, okuyucu  # noqa: F401
from tests.test_hoca import baskan, buro, danisman, gonderilmis, uye
from tests.test_telegram import kod_al, yaz

ADRES = "https://push.ornek.test/abonelik/1"


@pytest.fixture(autouse=True)
def _push_temiz():
    push.sifirla()
    yield
    push.sifirla()


def _tarayici_anahtari():
    ozel = ec.generate_private_key(ec.SECP256R1())
    return ozel, push.b64_yaz(push._genel_bayt(ozel.public_key())), push.b64_yaz(b"0123456789abcdef")


def _coz(govde: bytes, ozel: ec.EllipticCurvePrivateKey, auth: bytes) -> bytes:
    """RFC 8291'in tarayıcı tarafı: testte gövdeyi çözer."""
    tuz, boy, idlen = govde[:16], struct.unpack("!L", govde[16:20])[0], govde[20]
    as_genel, sifreli = govde[21:21 + idlen], govde[21 + idlen:]
    assert boy == 4096 and idlen == 65
    ua_genel = push._genel_bayt(ozel.public_key())
    ortak = ozel.exchange(ec.ECDH(), ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), as_genel))
    ikm = push._hkdf(auth, ortak, b"WebPush: info\x00" + ua_genel + as_genel, 32)
    cek = push._hkdf(tuz, ikm, b"Content-Encoding: aes128gcm\x00", 16)
    nonce = push._hkdf(tuz, ikm, b"Content-Encoding: nonce\x00", 12)
    duz = AESGCM(cek).decrypt(nonce, sifreli, None)
    assert duz.endswith(b"\x02")
    return duz[:-1]


def _kullanici(db, eposta: str) -> Kullanici:
    db.expire_all()
    return db.scalar(select(Kullanici).where(Kullanici.eposta == eposta))


# --- web push: şifreleme ve imza ------------------------------------------------------------


def test_push_sifrelemesi_tarayici_tarafinda_cozulur():
    ozel, p256dh, auth = _tarayici_anahtari()
    govde = push.sifrele('{"baslik": "Deneme"}'.encode(), p256dh, auth)
    assert _coz(govde, ozel, b"0123456789abcdef") == '{"baslik": "Deneme"}'.encode()
    # Her gönderimde tuz ve geçici anahtar değişir
    assert push.sifrele(b"x", p256dh, auth)[:16] != push.sifrele(b"x", p256dh, auth)[:16]


def test_vapid_jetonu_genel_anahtarla_dogrulanir():
    genel, gizli = push.anahtar_cifti_uret()
    baslik = push.vapid_basligi("https://fcm.ornek.test/gonder/abc", gizli, genel, "mailto:komisyon@ornek.test")
    jeton = baslik.split("t=")[1].split(",")[0]
    assert baslik.endswith(f"k={genel}")
    anahtar = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), push.b64_coz(genel))
    talepler = jwt.decode(jeton, anahtar, algorithms=["ES256"], audience="https://fcm.ornek.test")
    assert talepler["sub"] == "mailto:komisyon@ornek.test"


def test_anahtarsiz_webpush_kapali():
    ayar = Yapilandirma(bildirim_push="webpush", vapid_genel_anahtar="", _env_file=None)
    assert push.kip(ayar) == push.KAPALI and push.genel_anahtar(ayar) is None
    genel, gizli = push.anahtar_cifti_uret()
    ayar = Yapilandirma(bildirim_push="webpush", vapid_genel_anahtar=genel, vapid_gizli_anahtar=gizli, _env_file=None)
    assert push.kip(ayar) == push.WEBPUSH and push.genel_anahtar(ayar) == genel
    with pytest.raises(ValueError):
        push.kip(Yapilandirma(bildirim_push="whatsapp", _env_file=None))


def test_gercek_gonderim_sifreli_ve_imzali_gider(db):
    """httpx sahte taşıyıcıyla: istek başlıkları ve gövde doğru; 410 gelen abonelik silinir."""
    import httpx

    genel, gizli = push.anahtar_cifti_uret()
    ayar = Yapilandirma(bildirim_push="webpush", vapid_genel_anahtar=genel, vapid_gizli_anahtar=gizli, _env_file=None)
    ozel, p256dh, auth = _tarayici_anahtari()
    istemci_ac(1)                                       # hesap ilk girişte açılır
    k = _kullanici(db, "ogrenci1@ornek.test")
    push.abone_ol(db, k, ADRES, p256dh, auth)
    push.abone_ol(db, k, "https://push.ornek.test/abonelik/olu", p256dh, auth)
    gelenler = []

    def tasiyici(istek: httpx.Request) -> httpx.Response:
        gelenler.append(istek)
        return httpx.Response(410 if istek.url.path.endswith("olu") else 201)

    with httpx.Client(transport=httpx.MockTransport(tasiyici)) as istemci:
        sayi = push.gonder(db, k, push.PushMesaji("Staj başvurunuz onaylandı", "/basvurum"), ayar, istemci)
    assert sayi == 1
    istek = gelenler[0]
    assert istek.headers["Content-Encoding"] == "aes128gcm" and istek.headers["TTL"] == "86400"
    assert istek.headers["Authorization"].startswith("vapid t=")
    yuk = _coz(istek.content, ozel, b"0123456789abcdef").decode()
    assert '"baslik": "Staj başvurunuz onaylandı"' in yuk and '"/basvurum"' in yuk
    db.flush()
    kalan = db.scalars(select(PushAboneligi.endpoint).where(PushAboneligi.kullanici_id == k.id)).all()
    assert kalan == [ADRES]


# --- web push: uç noktalar ve gönderim -------------------------------------------------------


def test_abone_ol_kaldir_ve_dene():
    ozel, p256dh, auth = _tarayici_anahtari()
    c = istemci_ac(1)
    durum = c.get("/api/ben/push").json()
    assert durum["acik"] is True and durum["genel_anahtar"] and durum["abonelik"] == 0
    assert c.post("/api/ben/push", json={"endpoint": ADRES, "p256dh": p256dh, "auth": auth}).json()["abonelik"] == 1
    # Aynı cihaz ikinci kez abone olursa sayı artmaz
    assert c.post("/api/ben/push", json={"endpoint": ADRES, "p256dh": p256dh, "auth": auth}).json()["abonelik"] == 1
    assert c.post("/api/ben/push/dene").json() == {"gonderilen": 1}
    assert push.GIDENLER[-1][1]["baslik"] == "Deneme bildirimi"
    assert c.post("/api/ben/push/kaldir", json={"endpoint": ADRES}).json()["abonelik"] == 0


@pytest.mark.parametrize("govde", [
    {"endpoint": "http://push.ornek.test/x", "p256dh": "AAAA", "auth": "AAAA"},
    {"endpoint": ADRES, "p256dh": "kisa", "auth": "kisa"},
])
def test_gecersiz_abonelik_reddedilir(govde):
    assert istemci_ac(1).post("/api/ben/push", json=govde).status_code == 422


def test_girissiz_push_ucu_kapali():
    from fastapi.testclient import TestClient

    from app.main import app
    assert TestClient(app).get("/api/ben/push").status_code == 401


def test_giden_mesaj_cihaza_yalnizca_konuyla_bildirilir(okuyucu, db):
    _, p256dh, auth = _tarayici_anahtari()
    c, bid = gonderilmis("01", okuyucu)
    c.post("/api/ben/push", json={"endpoint": ADRES, "p256dh": p256dh, "auth": auth})
    baskan().post(f"/api/hoca/basvurular/{bid}/karar", json={"karar": "onayla"})
    gonderim.bekleyenleri_gonder(db)
    adres, yuk = push.GIDENLER[-1]
    konu = GIDENLER["eposta"][-1].konu
    assert adres == ADRES and yuk["baslik"] == konu and yuk["adres"] == "/basvurum"
    assert yuk["metin"] == "Ayrıntılar için sisteme giriş yapın."     # mesajın metni gitmez


def test_olu_abonelik_silinir_mesaj_yine_gider(okuyucu, db):
    _, p256dh, auth = _tarayici_anahtari()
    c, bid = gonderilmis("01", okuyucu)
    c.post("/api/ben/push", json={"endpoint": ADRES, "p256dh": p256dh, "auth": auth})
    push.OLU_ADRESLER.add(ADRES)
    baskan().post(f"/api/hoca/basvurular/{bid}/karar", json={"karar": "onayla"})
    gonderim.bekleyenleri_gonder(db)
    db.expire_all()
    assert db.scalars(select(PushAboneligi)).all() == []
    assert db.scalars(select(Bildirim).where(Bildirim.basvuru_id == bid)).all()[-1].durum == gonderim.GONDERILDI


# --- e-posta ----------------------------------------------------------------------------------


def test_eposta_gondericisi_secimi():
    assert isinstance(eposta_gondericisi(Yapilandirma(bildirim_eposta="gunluk", _env_file=None)), GunlukGonderici)
    # SMTP seçili ama sunucu yoksa e-posta gönderilmez, günlüğe yazılır
    assert isinstance(eposta_gondericisi(Yapilandirma(bildirim_eposta="smtp", smtp_sunucu=" ", _env_file=None)),
                      GunlukGonderici)
    smtp = eposta_gondericisi(Yapilandirma(bildirim_eposta="smtp", smtp_sunucu="smtp.ornek.test", smtp_port=465,
                                           smtp_ssl=True, smtp_sifre="gizli-parola", _env_file=None))
    assert isinstance(smtp, SmtpGonderici) and smtp.ssl and "gizli-parola" not in repr(smtp)
    with pytest.raises(ValueError):
        eposta_gondericisi(Yapilandirma(bildirim_eposta="whatsapp", _env_file=None))


def test_gunluk_gonderici_terminale_yazar(caplog):
    with caplog.at_level(logging.INFO, logger="uvicorn.error"):
        GunlukGonderici().gonder(Mesaj("ogrenci@ornek.test", "Deneme konusu", "Deneme metni"))
    assert "E-POSTA GÖNDERİLMEDİ" in caplog.text and "Deneme konusu" in caplog.text and "ogrenci@ornek.test" in caplog.text


def test_smtp_ssl_ile_baglanir(monkeypatch):
    import smtplib
    acilan = []

    class Sahte:
        def __init__(self, sunucu, port, timeout):
            acilan.append((type(self).__name__, sunucu, port))

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def starttls(self):
            acilan.append("starttls")

        def login(self, k, s):
            acilan.append(("login", k))

        def send_message(self, e):
            acilan.append(("gonder", e["To"], e["Subject"]))

    class SSL(Sahte):
        pass

    monkeypatch.setattr(smtplib, "SMTP", Sahte)
    monkeypatch.setattr(smtplib, "SMTP_SSL", SSL)
    SmtpGonderici("smtp.ornek.test", 465, "Komisyon <k@ornek.test>", "k@ornek.test", "parola", ssl=True).gonder(
        Mesaj("a@ornek.test", "Konu", "Metin"))
    assert acilan == [("SSL", "smtp.ornek.test", 465), ("login", "k@ornek.test"), ("gonder", "a@ornek.test", "Konu")]


def test_test_epostasi_baskana_gider():
    GIDENLER["eposta"].clear()
    cevap = baskan().post("/api/yonetim/test-eposta").json()
    assert cevap["gonderildi"] is True and cevap["alici"] == "baskan@ornek.test"
    assert GIDENLER["eposta"][-1].alici == "baskan@ornek.test"
    assert GIDENLER["eposta"][-1].konu == "Staj Yönetim Sistemi: deneme e-postası"
    assert "http" not in GIDENLER["eposta"][-1].metin


def test_test_epostasi_hatayi_soyler():
    HATALI_KANALLAR.add("eposta")
    cevap = baskan().post("/api/yonetim/test-eposta").json()
    assert cevap["gonderildi"] is False and "hata verdi" in cevap["mesaj"]


@pytest.mark.parametrize("istemci", [uye, danisman, buro])
def test_test_epostasi_yalnizca_baskan(istemci):
    assert istemci().post("/api/yonetim/test-eposta").status_code == 403


def test_whatsapp_kalkti():
    assert set(GIDENLER) == {"eposta", "telegram"}
    assert not hasattr(Yapilandirma(_env_file=None), "bildirim_whatsapp")
    assert not hasattr(Kullanici, "whatsapp_izni")
    assert "whatsapp" not in gonderim.KANAL_ADLARI


# --- komisyon için Telegram -------------------------------------------------------------------


def test_komisyon_telegrami_baglar_ve_soru_bildirimi_telegramdan_gider(db):
    b = baskan()
    assert b.get("/api/ben").json()["telegram"]["kullanilabilir"] is True
    assert yaz(7000000101, f"/start {kod_al(b)}") is not None
    assert b.get("/api/ben").json()["telegram"]["bagli"] is True
    GIDENLER["telegram"].clear()
    cevapla.sor(db, "Staj yerinde yemek ücreti verilir mi?", None)
    db.commit()
    gonderim.bekleyenleri_gonder(db)
    telegramdan = [m for m in GIDENLER["telegram"] if m.konu]
    assert [m.alici for m in telegramdan] == ["7000000101"]
    assert telegramdan[0].konu == "Yeni öğrenci sorusu"


@pytest.mark.parametrize("istemci", [danisman, buro])
def test_danisman_ve_buro_telegram_baglayamaz(istemci):
    assert istemci().post("/api/ben/telegram/kod").status_code == 403


# --- büroya SGK listesi hatırlatması -----------------------------------------------------------


def _onayli(okuyucu, no: str) -> int:
    _, bid = gonderilmis(no, okuyucu)
    assert baskan().post(f"/api/hoca/basvurular/{bid}/karar", json={"karar": "onayla"}).status_code == 200
    return bid


def test_sgk_listesi_son_gunu_buroya_bir_kez_yazilir(okuyucu, db):
    bid = _onayli(okuyucu, "01")                         # 5 Temmuz 2027 Pazartesi: liste son günü 30 Haziran
    saat.bugunu_ayarla(date(2027, 6, 27))
    assert kurallar.tur_calistir(db)["sgk_listesi"] == 0
    saat.bugunu_ayarla(date(2027, 6, 28))
    assert kurallar.tur_calistir(db)["sgk_listesi"] == 1
    saat.bugunu_ayarla(date(2027, 6, 29))
    assert kurallar.tur_calistir(db)["sgk_listesi"] == 0
    gonderim.bekleyenleri_gonder(db)
    m = [x for x in GIDENLER["eposta"] if x.konu.startswith("SGK listesi")][-1]
    assert m.alici == "buro@ornek.test" and m.konu == "SGK listesi son günü: 30 Haziran 2027"
    basvuru = db.get(Basvuru, bid)
    assert basvuru.ogrenci.ad_soyad in m.metin and basvuru.ogrenci.ogrenci_no in m.metin
    assert "5 Temmuz 2027" in m.metin and m.metin.endswith("/hoca/toplu-islem")


def test_sgk_girisi_yapilmissa_hatirlatma_yok(okuyucu, db):
    bid = _onayli(okuyucu, "01")
    db.get(Basvuru, bid).durum = BasvuruDurumu.stajda.value
    db.commit()
    saat.bugunu_ayarla(date(2027, 6, 29))
    assert kurallar.tur_calistir(db)["sgk_listesi"] == 0


def test_sgk_listesi_metni():
    konu, metin = metinler.sgk_listesi("Büro Görevlisi", date(2027, 6, 30),
                                       [("Deniz Uydurma", "202313709001", date(2027, 7, 5))])
    assert konu == "SGK listesi son günü: 30 Haziran 2027"
    assert metin.startswith("Sayın Büro Görevlisi,")
    assert "- Deniz Uydurma (202313709001), staj başlangıcı 5 Temmuz 2027" in metin


def test_sahte_kanallar_sifirlanir():
    GIDENLER["eposta"].append(Mesaj("a", "b", "c"))
    sahte_saglayici.sifirla()
    assert GIDENLER == {"eposta": [], "telegram": []}
