"""Sunucusuz yayın (Vercel; docs/vercel.md): Blob'a doğrudan yükleme, depolama katmanı, istekte okuma,
günlük iş (Cron), Telegram webhook, veritabanı ayarları.

İnternete çıkmaz: Vercel Blob yerine bellekte duran taklit bir istemci kullanılır (vercel.blob.sync'in
kullanılan işlevleriyle aynı imzalar). Bütün veriler uydurmadır.
"""

import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from sqlalchemy import select

from app import depolama, okuma_isi, saat, yukleme_izni
from app.modeller import Belge, KaynakBelge, OkumaDurumu
from app.yapilandirma import Yapilandirma, yapilandirma
from tests.test_basvuru import (  # noqa: F401
    FORMLAR, ORNEKLER, _hazirlik, _ornek_cevabi, basvur, girileni_yaz, istemci_ac, okuyucu,
)
from tests.test_hoca import baskan

EK1_01 = ORNEKLER["01"][0]


# --- Vercel Blob taklidi -------------------------------------------------------------------------


class BlobNotFoundError(Exception):
    """vercel.blob'daki hatayla aynı ad (BlobDepo hatayı adından tanır)."""


class _Sonuc:
    def __init__(self, body: bytes):
        self.body = body


class _Kayit:
    def __init__(self, pathname: str, uploaded_at: datetime):
        self.pathname, self.uploaded_at = pathname, uploaded_at


class _Akis:
    def __init__(self, icerik: bytes):
        self.icerik = icerik
        self.kapandi = False

    def __enter__(self):
        return iter([self.icerik[i:i + 1000] for i in range(0, len(self.icerik), 1000)])

    def __exit__(self, *_):
        self.kapandi = True


class SahteBlob:
    def __init__(self):
        self.dosyalar: dict[str, bytes] = {}
        self.zamanlar: dict[str, datetime] = {}
        self.erisimler: set[str] = set()

    def put_blob(self, pathname, body, *, access, content_type=None, add_random_suffix=False,
                 allow_overwrite=False, **_):
        self.erisimler.add(access)
        assert not add_random_suffix
        if pathname in self.dosyalar and not allow_overwrite:
            raise RuntimeError("var")
        self.dosyalar[pathname] = bytes(body)
        self.zamanlar[pathname] = saat.simdi()

    def get_blob(self, pathname, *, access):
        self.erisimler.add(access)
        if pathname not in self.dosyalar:
            raise BlobNotFoundError(pathname)
        return _Sonuc(self.dosyalar[pathname])

    def stream_blob(self, pathname, *, access):
        self.erisimler.add(access)
        if pathname not in self.dosyalar:
            raise BlobNotFoundError(pathname)
        return _Akis(self.dosyalar[pathname])

    def delete_blob(self, pathname):
        for ad in [pathname] if isinstance(pathname, str) else pathname:
            if ad not in self.dosyalar:
                raise BlobNotFoundError(ad)
            del self.dosyalar[ad]

    def query_blobs(self, prefix=None):
        return [_Kayit(ad, self.zamanlar[ad]) for ad in list(self.dosyalar) if ad.startswith(prefix or "")]


@pytest.fixture
def blob(monkeypatch):
    sahte = SahteBlob()
    monkeypatch.setattr(yapilandirma(), "depolama", "blob")
    depolama.ayarla(depolama.BlobDepo(sahte))
    yield sahte
    depolama.ayarla(None)


@pytest.fixture
def istekte(monkeypatch, okuyucu):
    """ARKA_PLAN=istek: okuma ve gönderim isteğin içinde (Vercel)."""
    monkeypatch.setattr(yapilandirma(), "arka_plan", "istek")
    monkeypatch.setattr(okuma_isi, "okuyucu_olustur", lambda: okuyucu)


def _ogrenci_basvurusu():
    c = istemci_ac(1)
    bid = basvur(c, ORNEKLER["01"][2]).json()["id"]
    pdf = (FORMLAR / EK1_01).read_bytes()
    girileni_yaz(bid, "EK-1", _ornek_cevabi(pdf, "EK-1"))
    return c, bid, pdf


def _blobdan_yukle(c, blob, govde: dict, icerik: bytes, ozgun_ad="form.pdf", ad=""):
    hazir = c.post("/api/yukleme/hazirla", json=govde)
    assert hazir.status_code == 200, hazir.text
    izin = hazir.json()
    blob.put_blob(izin["yol"], icerik, access="private")         # tarayıcının yaptığı
    return izin, c.post("/api/yukleme/tamamla", json={"fis": izin["fis"], "ozgun_ad": ozgun_ad, "ad": ad})


# --- depolama katmanı ------------------------------------------------------------------------------


def test_yerel_depo_kok_disina_cikmaz(tmp_path):
    d = depolama.YerelDepo(tmp_path)
    d.yaz("belgeler/a.pdf", b"%PDF-1")
    assert d.oku("belgeler/a.pdf") == b"%PDF-1" and b"".join(d.akis("belgeler/a.pdf")) == b"%PDF-1"
    for kotu in ("../x", "/etc/passwd", "belgeler/../../x", ""):
        with pytest.raises(depolama.DosyaYok):
            d.oku(kotu)
    d.sil("belgeler/a.pdf")
    with pytest.raises(depolama.DosyaYok):
        d.oku("belgeler/a.pdf")


def test_blob_depo_ozel_erisimle_yazar_okur_siler():
    sahte = SahteBlob()
    d = depolama.BlobDepo(sahte)
    d.yaz("belgeler/a.pdf", b"%PDF-1", "application/pdf")
    assert d.oku("belgeler/a.pdf") == b"%PDF-1" and b"".join(d.akis("belgeler/a.pdf")) == b"%PDF-1"
    assert sahte.erisimler == {"private"}                     # herkese açık bağlantı yok
    d.sil("belgeler/a.pdf")
    d.sil("belgeler/a.pdf")                                   # olmayanı silmek hata değil
    with pytest.raises(depolama.DosyaYok):
        d.oku("belgeler/a.pdf")
    with pytest.raises(depolama.DosyaYok):
        d.akis("../a.pdf")


def test_varsayilan_depo_yerel_ve_veri_klasorunu_izler(monkeypatch, tmp_path):
    assert yapilandirma().depolama == "yerel"
    monkeypatch.setattr(yapilandirma(), "veri_klasoru", str(tmp_path))
    d = depolama.depo()
    assert isinstance(d, depolama.YerelDepo) and d.kok == tmp_path


# --- yükleme izni (fiş) ---------------------------------------------------------------------------


def test_fis_imzali_suresi_ve_sahibi_denetlenir():
    fis, metin = yukleme_izni.olustur(7, "belge", 3, "EK-1", 1000, simdi=1000)
    assert fis.yol.startswith("gelen/") and yukleme_izni.coz(metin, 7, simdi=1001).basvuru_id == 3
    with pytest.raises(yukleme_izni.FisHatasi, match="bu hesaba"):
        yukleme_izni.coz(metin, 8, simdi=1001)
    with pytest.raises(yukleme_izni.FisHatasi, match="süresi"):
        yukleme_izni.coz(metin, 7, simdi=fis.bitis + yukleme_izni.TAMAMLAMA_PAYI_SN + 1)
    govde, imza = metin.split(".")
    with pytest.raises(yukleme_izni.FisHatasi):
        yukleme_izni.coz(govde + "." + "0" * len(imza), 7, simdi=1001)
    # Gövdesi değiştirilmiş fiş (ör. daha büyük sınır) imzayla tutmaz
    sahte_fis, sahte_metin = yukleme_izni.olustur(7, "belge", 3, "EK-1", 10 ** 9, simdi=1000)
    with pytest.raises(yukleme_izni.FisHatasi):
        yukleme_izni.coz(sahte_metin.split(".")[0] + "." + imza, 7, simdi=1001)


def test_yerelde_blob_yuklemesi_kapali_ve_yontem_form():
    c, bid, _ = _ogrenci_basvurusu()
    assert c.get("/api/yukleme/yontem").json() == {"yontem": "form"}
    r = c.post("/api/yukleme/hazirla", json={"hedef": "belge", "basvuru_id": bid, "tur": "EK-1"})
    assert r.status_code == 409


# --- Blob'a doğrudan yükleme ---------------------------------------------------------------------


def test_belge_blobdan_gelir_denetlenir_saklanir_gecici_silinir(blob, db):
    c, bid, pdf = _ogrenci_basvurusu()
    assert c.get("/api/yukleme/yontem").json() == {"yontem": "blob"}
    izin, cevap = _blobdan_yukle(c, blob, {"hedef": "belge", "basvuru_id": bid, "tur": "ek-1"}, pdf)
    assert izin["en_cok_bayt"] == 10 * 1024 * 1024
    assert cevap.status_code == 202, cevap.text
    belge = db.get(Belge, cevap.json()["belge"]["id"])
    assert belge.ozgun_ad == "form.pdf" and belge.form_kimligi is not None
    assert izin["yol"] not in blob.dosyalar                          # geçici dosya silindi
    assert blob.dosyalar[belge.dosya_adi] == pdf and belge.dosya_adi.startswith("belgeler/")
    # Sahibi belgeyi arka uç üzerinden (akışla) açar; erişim kaydı yazılır
    acilis = c.get(f"/api/belgeler/{belge.id}/dosya")
    assert acilis.status_code == 200 and acilis.content == pdf
    assert acilis.headers["cache-control"] == "private, no-store"
    # Başka öğrenci açamaz
    assert istemci_ac(2).get(f"/api/belgeler/{belge.id}/dosya").status_code == 404


def test_fis_baska_hesapta_ya_da_tekrar_kullanilamaz(blob):
    c, bid, pdf = _ogrenci_basvurusu()
    izin = c.post("/api/yukleme/hazirla", json={"hedef": "belge", "basvuru_id": bid, "tur": "EK-1"}).json()
    blob.put_blob(izin["yol"], pdf, access="private")
    baska = istemci_ac(2)
    assert baska.post("/api/yukleme/tamamla", json={"fis": izin["fis"]}).status_code in (403, 404)
    assert c.post("/api/yukleme/tamamla", json={"fis": izin["fis"]}).status_code == 202
    # İkinci kez: geçici dosya artık yok
    assert c.post("/api/yukleme/tamamla", json={"fis": izin["fis"]}).status_code == 404


def test_blobda_sinir_ve_tur_denetimi_bugunku_gibi(blob, monkeypatch):
    c, bid, _ = _ogrenci_basvurusu()
    hazir = c.post("/api/yukleme/hazirla", json={"hedef": "belge", "basvuru_id": bid, "tur": "EK-1"}).json()
    blob.put_blob(hazir["yol"], b"%PDF-" + b"0" * (hazir["en_cok_bayt"]), access="private")
    r = c.post("/api/yukleme/tamamla", json={"fis": hazir["fis"]})
    assert r.status_code == 413 and hazir["yol"] not in blob.dosyalar
    # Adı .pdf olan program dosyası (içerik imzası PDF değil) reddedilir
    _, r = _blobdan_yukle(c, blob, {"hedef": "belge", "basvuru_id": bid, "tur": "EK-1"}, b"MZ\x90\x00program")
    assert r.status_code == 415
    assert not [a for a in blob.dosyalar if a.startswith("belgeler/")]


def test_izin_is_kuralina_bakar(blob):
    c, bid, _ = _ogrenci_basvurusu()
    # Öğrenci sicil fişi ya da kaynak belge yükleyemez; olmayan başvuru da yok
    assert c.post("/api/yukleme/hazirla", json={"hedef": "sicil", "basvuru_id": bid}).status_code == 403
    assert c.post("/api/yukleme/hazirla", json={"hedef": "kaynak"}).status_code == 403
    assert c.post("/api/yukleme/hazirla", json={"hedef": "belge", "basvuru_id": 999, "tur": "EK-1"}).status_code == 404
    assert c.post("/api/yukleme/hazirla", json={"hedef": "baska"}).status_code == 422
    # Başka öğrencinin başvurusuna izin yok
    assert istemci_ac(2).post("/api/yukleme/hazirla",
                              json={"hedef": "belge", "basvuru_id": bid, "tur": "EK-1"}).status_code == 404


def test_kaynak_belge_blobdan(blob, db):
    h = baskan()
    from tests.test_sohbet import YONERGE

    metin = YONERGE.encode()
    izin, r = _blobdan_yukle(h, blob, {"hedef": "kaynak"}, metin, ozgun_ad="yonerge.md", ad="Yönerge")
    assert r.status_code == 202, r.text
    kayit = db.scalar(select(KaynakBelge))
    assert kayit.ad == "Yönerge" and blob.dosyalar[kayit.dosya_yolu] == metin
    assert izin["yol"] not in blob.dosyalar
    assert h.delete(f"/api/hoca/kaynaklar/{kayit.id}").status_code == 200
    assert kayit.dosya_yolu not in blob.dosyalar


# --- istekte okuma (ARKA_PLAN=istek) -----------------------------------------------------------


def test_istekte_belge_yuklemede_okunur(blob, istekte, db):
    c, bid, pdf = _ogrenci_basvurusu()
    _, r = _blobdan_yukle(c, blob, {"hedef": "belge", "basvuru_id": bid, "tur": "EK-1"}, pdf)
    assert r.status_code == 202 and r.json()["belge"]["okuma_durumu"] == OkumaDurumu.okundu.value


def test_istekte_form_yuklemesi_de_okunur(istekte):
    c, bid, pdf = _ogrenci_basvurusu()
    r = c.post(f"/api/basvurular/{bid}/belgeler/EK-1", files={"dosya": ("f.pdf", pdf, "application/pdf")})
    assert r.status_code == 202 and r.json()["belge"]["okuma_durumu"] == OkumaDurumu.okundu.value


def test_zamanlayici_kipinde_yukleme_okumaz():
    c, bid, pdf = _ogrenci_basvurusu()
    r = c.post(f"/api/basvurular/{bid}/belgeler/EK-1", files={"dosya": ("f.pdf", pdf, "application/pdf")})
    assert r.json()["belge"]["okuma_durumu"] == OkumaDurumu.sirada.value


def test_kesilen_okuma_yeniden_siraya_girer(istekte, db):
    c, bid, pdf = _ogrenci_basvurusu()
    r = c.post(f"/api/basvurular/{bid}/belgeler/EK-1", files={"dosya": ("f.pdf", pdf, "application/pdf")})
    belge = db.get(Belge, r.json()["belge"]["id"])
    belge.okuma_durumu = OkumaDurumu.okunuyor.value                 # okurken süre doldu
    belge.sonraki_deneme = saat.simdi() + timedelta(minutes=5)
    db.commit()
    assert okuma_isi.kesilenleri_kurtar() == 0                      # henüz kesilmiş sayılmaz
    belge.sonraki_deneme = saat.simdi() - timedelta(minutes=1)
    db.commit()
    assert okuma_isi.kesilenleri_kurtar() == 1
    db.refresh(belge)
    assert belge.okuma_durumu == OkumaDurumu.sirada.value


# --- günlük iş (Vercel Cron) ----------------------------------------------------------------------


def test_gunluk_is_korumali(istemci, monkeypatch):
    assert istemci.get("/api/zamanlanmis/gunluk").status_code == 404        # CRON_SECRET yoksa kapalı
    from pydantic import SecretStr

    monkeypatch.setattr(yapilandirma(), "cron_secret", SecretStr("c" * 32))
    assert istemci.get("/api/zamanlanmis/gunluk").status_code == 401
    assert istemci.get("/api/zamanlanmis/gunluk", headers={"Authorization": "Bearer yanlis"}).status_code == 401
    r = istemci.get("/api/zamanlanmis/gunluk", headers={"Authorization": "Bearer " + "c" * 32})
    assert r.status_code == 200 and {"bildirim", "okunan", "kesilen_okuma"} <= set(r.json())


def test_gunluk_is_bekleyen_okumalari_okur_eski_gecicileri_siler(blob, db, monkeypatch, okuyucu):
    from app.sunucusuz_api import gunluk_is

    c, bid, pdf = _ogrenci_basvurusu()
    r = c.post(f"/api/basvurular/{bid}/belgeler/EK-1", files={"dosya": ("f.pdf", pdf, "application/pdf")})
    belge = db.get(Belge, r.json()["belge"]["id"])
    assert belge.okuma_durumu == OkumaDurumu.sirada.value             # ör. kota yüzünden bekliyor
    monkeypatch.setattr(yapilandirma(), "arka_plan", "istek")
    monkeypatch.setattr(okuma_isi, "okuyucu_olustur", lambda: okuyucu)
    blob.put_blob("gelen/eski", b"x", access="private")
    blob.zamanlar["gelen/eski"] = saat.simdi() - timedelta(days=2)
    blob.put_blob("gelen/yeni", b"x", access="private")
    sonuc = gunluk_is()
    assert sonuc["okunan"] == 1 and sonuc["silinen_gecici"] == 1
    assert "gelen/yeni" in blob.dosyalar and "gelen/eski" not in blob.dosyalar
    db.refresh(belge)
    assert belge.okuma_durumu == OkumaDurumu.okundu.value


def test_gunluk_is_sure_dolunca_yeni_belgeye_baslamaz(okuyucu):
    assert okuma_isi.bekleyenleri_isle(okuyucu=okuyucu, son_an=saat.simdi() - timedelta(seconds=1)) == 0


# --- Telegram webhook ----------------------------------------------------------------------------


def test_telegram_webhook_gizli_basligi_ister(istemci, monkeypatch):
    from pydantic import SecretStr

    from app.bildirim import telegram_yoklama

    gelen = []
    monkeypatch.setattr(telegram_yoklama, "isle", lambda _g, olay: gelen.append(olay))
    olay = {"update_id": 1, "message": {"text": "/start"}}
    assert istemci.post("/api/telegram/webhook", json=olay).status_code == 404   # yoklama kipinde kapalı
    monkeypatch.setattr(yapilandirma(), "telegram_yontemi", "webhook")
    monkeypatch.setattr(yapilandirma(), "telegram_webhook_gizli", SecretStr("t" * 24))
    assert istemci.post("/api/telegram/webhook", json=olay).status_code == 401
    assert istemci.post("/api/telegram/webhook", json=olay,
                        headers={"X-Telegram-Bot-Api-Secret-Token": "yanlis"}).status_code == 401
    r = istemci.post("/api/telegram/webhook", json=olay, headers={"X-Telegram-Bot-Api-Secret-Token": "t" * 24})
    assert r.status_code == 200 and gelen == [olay]


def test_telegram_webhook_islenemeyen_olayda_yine_200(istemci, monkeypatch):
    from pydantic import SecretStr

    from app.bildirim import telegram_yoklama

    def bozuk(*_):
        raise ValueError("bozuk")

    monkeypatch.setattr(telegram_yoklama, "isle", bozuk)
    monkeypatch.setattr(yapilandirma(), "telegram_yontemi", "webhook")
    monkeypatch.setattr(yapilandirma(), "telegram_webhook_gizli", SecretStr("t" * 24))
    r = istemci.post("/api/telegram/webhook", json={"update_id": 2},
                     headers={"X-Telegram-Bot-Api-Secret-Token": "t" * 24})
    assert r.status_code == 200


def test_webhook_kipinde_yoklama_baslamaz(monkeypatch):
    from app.bildirim import telegram_yoklama

    monkeypatch.setattr(telegram_yoklama, "telegram_gercek_mi", lambda: True)
    monkeypatch.setattr(yapilandirma(), "telegram_yontemi", "webhook")
    telegram_yoklama.baslat()
    assert telegram_yoklama._is is None


# --- veritabanı ve ayarlar ---------------------------------------------------------------------


@pytest.mark.parametrize("adres", ["postgres://k:s@ep-x-pooler.neon.tech/db?sslmode=require",
                                   "postgresql://k:s@ep-x-pooler.neon.tech/db?sslmode=require"])
def test_neon_adresine_surucu_eklenir(adres):
    a = Yapilandirma(jwt_gizli_anahtar="x", database_url=adres, _env_file=None)
    assert a.database_url == "postgresql+psycopg://k:s@ep-x-pooler.neon.tech/db?sslmode=require"


def test_havuzsuz_motor():
    from sqlalchemy.pool import NullPool

    from app.veritabani import motor_olustur

    motor = motor_olustur("postgresql+psycopg://k:s@localhost/db", havuz=False)
    assert isinstance(motor.pool, NullPool)
    assert not isinstance(motor_olustur("postgresql+psycopg://k:s@localhost/db", havuz=True).pool, NullPool)


def test_istek_kipinde_zamanlayicilar_baslamaz(monkeypatch):
    from app.bildirim import zamanlayici as bz

    monkeypatch.setattr(yapilandirma(), "arka_plan", "istek")
    monkeypatch.setattr(yapilandirma(), "okuma_zamanlayici", True)
    monkeypatch.setattr(yapilandirma(), "bildirim_zamanlayici", True)
    okuma_isi.zamanlayiciyi_baslat()
    bz.baslat()
    assert okuma_isi._zamanlayici is None and bz._zamanlayici is None


def test_fis_suresi_ayardan(monkeypatch):
    monkeypatch.setattr(yapilandirma(), "yukleme_izni_dk", 1)
    fis, _ = yukleme_izni.olustur(1, "kaynak", None, None, 10, simdi=time.time())
    assert fis.bitis - time.time() <= 61
    assert datetime.fromtimestamp(fis.bitis, timezone.utc) > datetime.now(timezone.utc)


# Fişin biçimi sabit kalmalı: tarayıcıda yarım kalmış yüklemelerin fişi sürüm değişince de çözülür
ORNEK_FIS = ("eyJ5IjoiZ2VsZW4vYWJhYmFiYWJhYmFiYWJhYmFiYWJhYmFiYWJhYmFiYWIiLCJrIjoxLCJoIjoiYmVsZ2UiLCJiIjozLCJ0IjoiRUstMSIsIm0iOjEwNDg1NzYwLCJzIjoyMDAwfQ.97d1f43e96344eb80538d4148fe0efc42ed061e7deb072dca63d8a93529dfa69")


def test_fis_bicimi_sabit(monkeypatch):
    monkeypatch.setattr(yapilandirma(), "jwt_gizli_anahtar", "uydurma-gizli-anahtar-yalnizca-test")
    monkeypatch.setattr(yapilandirma(), "yukleme_izni_dk", 0)
    monkeypatch.setattr(yukleme_izni, "gecici_ad", lambda: "gelen/" + "ab" * 16)
    assert yukleme_izni.olustur(1, "belge", 3, "EK-1", 10 * 1024 * 1024, simdi=2000)[1] == ORNEK_FIS


# --- Blob istemci yükleme jetonu (POST /api/yukleme/jeton) ----------------------------------------
# @vercel/blob/client upload() bu uca {type, payload:{pathname, clientPayload, multipart}} gönderir ve
# {clientToken} bekler. Jeton biçimi kütüphaneye karşı frontend/testler/blob_jeton.test.ts'te denetlenir.

OKUMA_YAZMA = "vercel_blob_rw_UydurmaDepo1_uydurmagizlideger0123456789"
ORNEK_JETON = (
    "vercel_blob_client_UydurmaDepo1_Njg4NDRiNDgzY2RiZTg2ZTY5YTE5YThlZmQ4ODQwZGM5OWJiZjg5NGE0Y2Y1YjE4MDY4ODU2ZmFjYmJlNGMxOS5leUpoYkd4dmQyVmtRMjl1ZEdWdWRGUjVjR1Z6SWpwYkltRndjR3hwWTJGMGFXOXVMM0JrWmlJc0ltbHRZV2RsTDJwd1pXY2lMQ0pwYldGblpTOXdibWNpWFN3aWJXRjRhVzExYlZOcGVtVkpia0o1ZEdWeklqb3hNRFE0TlRjMk1Dd2lZV1JrVW1GdVpHOXRVM1ZtWm1sNElqcG1ZV3h6WlN3aVlXeHNiM2RQZG1WeWQzSnBkR1VpT21aaGJITmxMQ0oyWVd4cFpGVnVkR2xzSWpveU1EQXdNREF3TURBd0xDSndZWFJvYm1GdFpTSTZJbWRsYkdWdUwyRmlZV0poWW1GaVlXSmhZbUZpWVdKaFltRmlZV0poWW1GaVlXSmhZbUZpSW4wPQ=="
)


def test_jeton_bicimi_kutuphaneyle_ayni():
    assert yukleme_izni.istemci_jetonu(OKUMA_YAZMA, "gelen/" + "ab" * 16, yukleme_izni.TURLER["belge"],
                                       10 * 1024 * 1024, 2_000_000_000) == ORNEK_JETON
    for kotu in ("", "baska_bir_deger", "vercel_blob_rw__x"):
        with pytest.raises(yukleme_izni.JetonHatasi):
            yukleme_izni.istemci_jetonu(kotu, "gelen/a", ["text/plain"], 1, 1)


def _jeton_yuku(jeton: str) -> dict:
    import base64 as b64
    import json as js

    ic = b64.b64decode(jeton.split("_", 4)[4]).decode()
    return js.loads(b64.b64decode(ic.split(".", 1)[1]))


def _jeton_iste(c, yol, fis, tur="blob.generate-client-token"):
    return c.post("/api/yukleme/jeton", json={"type": tur,
                                              "payload": {"pathname": yol, "clientPayload": fis, "multipart": False}})


def test_jeton_fisteki_ad_sinir_ve_turlerle_verilir(blob, monkeypatch):
    from pydantic import SecretStr

    monkeypatch.setattr(yapilandirma(), "blob_read_write_token", SecretStr(OKUMA_YAZMA))
    c, bid, _ = _ogrenci_basvurusu()
    izin = c.post("/api/yukleme/hazirla", json={"hedef": "belge", "basvuru_id": bid, "tur": "EK-1"}).json()
    r = _jeton_iste(c, izin["yol"], izin["fis"])
    assert r.status_code == 200, r.text
    assert r.json()["type"] == "blob.generate-client-token"
    jeton = r.json()["clientToken"]
    assert jeton.startswith("vercel_blob_client_UydurmaDepo1_") and "uydurmagizli" not in jeton
    yuk = _jeton_yuku(jeton)
    assert yuk["pathname"] == izin["yol"] and yuk["maximumSizeInBytes"] == izin["en_cok_bayt"]
    assert yuk["allowedContentTypes"] == ["application/pdf", "image/jpeg", "image/png"]
    assert yuk["addRandomSuffix"] is False and yuk["allowOverwrite"] is False
    assert yuk["validUntil"] <= (time.time() + yapilandirma().yukleme_izni_dk * 60 + 1) * 1000
    # Başka ad, başka hesap, bozuk fiş, bilinmeyen istek türü, oturumsuz istek
    assert _jeton_iste(c, "gelen/" + "0" * 32, izin["fis"]).status_code == 403
    assert _jeton_iste(c, "belgeler/x.pdf", izin["fis"]).status_code == 403
    assert _jeton_iste(istemci_ac(2), izin["yol"], izin["fis"]).status_code == 403
    assert _jeton_iste(c, izin["yol"], izin["fis"][:-2] + "00").status_code == 403
    assert _jeton_iste(c, izin["yol"], None).status_code == 403
    assert _jeton_iste(c, izin["yol"], izin["fis"], tur="blob.upload-completed").status_code == 400
    c.cookies.clear()
    assert _jeton_iste(c, izin["yol"], izin["fis"]).status_code == 401


def test_jeton_suresi_dolmus_fise_verilmez(blob, monkeypatch):
    from pydantic import SecretStr

    monkeypatch.setattr(yapilandirma(), "blob_read_write_token", SecretStr(OKUMA_YAZMA))
    c, bid, _ = _ogrenci_basvurusu()
    izin = c.post("/api/yukleme/hazirla", json={"hedef": "belge", "basvuru_id": bid, "tur": "EK-1"}).json()
    gercek = time.time
    monkeypatch.setattr(yukleme_izni.time, "time", lambda: gercek() + yapilandirma().yukleme_izni_dk * 60 + 5)
    assert _jeton_iste(c, izin["yol"], izin["fis"]).status_code == 403


def test_jeton_depo_bagli_degilse_503_yerelde_409(blob, monkeypatch, caplog):
    c, bid, _ = _ogrenci_basvurusu()
    izin = c.post("/api/yukleme/hazirla", json={"hedef": "belge", "basvuru_id": bid, "tur": "EK-1"}).json()
    r = _jeton_iste(c, izin["yol"], izin["fis"])
    assert r.status_code == 503 and "BLOB_READ_WRITE_TOKEN" in caplog.text
    monkeypatch.setattr(yapilandirma(), "depolama", "yerel")
    assert _jeton_iste(c, izin["yol"], izin["fis"]).status_code == 409


def test_uretim_denetimi_vercel_ayarlarini_ister():
    from app.uretim_denetimi import denetle

    def mesajlar(**ayar):
        return " ".join(m for _, m in denetle(Yapilandirma(jwt_gizli_anahtar="x" * 40, _env_file=None, **ayar)))

    docker = mesajlar()
    assert "CRON_SECRET" not in docker and "VERITABANI_HAVUZU" not in docker and "PDF_URETICI" not in docker
    vercel = mesajlar(arka_plan="istek", depolama="blob", telegram_yontemi="webhook")
    assert "CRON_SECRET" in vercel and "VERITABANI_HAVUZU" in vercel and "TELEGRAM_WEBHOOK_GIZLI" in vercel
    tam = mesajlar(arka_plan="istek", depolama="blob", veritabani_havuzu=False, cron_secret="c" * 32,
                   pdf_uretici="bindirme")
    assert "CRON_SECRET" not in tam and "VERITABANI_HAVUZU" not in tam
    assert "BLOB_READ_WRITE_TOKEN" in tam and "BLOB_READ_WRITE_TOKEN" not in docker
    assert "BLOB_READ_WRITE_TOKEN" not in mesajlar(depolama="blob", blob_read_write_token=OKUMA_YAZMA)
    assert "DEPOLAMA" in mesajlar(depolama="s3")


# --- Vercel bağımlılıkları (kökteki requirements.txt) --------------------------------------------

KOK_GEREKSINIMLER = Path("/vercel_requirements.txt")   # docker-compose.yml bağlar
# Kökte fazladan bulunabilecekler: vercel-blob (yalnız Vercel) ve psycopg[binary] ekinin açılmış hâli
YALNIZ_VERCEL = {"vercel-blob", "psycopg-binary"}


def _paket_adlari(metin: str) -> set[str]:
    import re

    adlar = set()
    for satir in metin.splitlines():
        satir = satir.split("#", 1)[0].strip()
        if satir:
            adlar.add(re.split(r"[\[<>=!~;\s]", satir, 1)[0].lower().replace("_", "-"))
    return adlar


@pytest.mark.skipif(not KOK_GEREKSINIMLER.exists(), reason="kökteki requirements.txt bağlı değil")
def test_vercel_gereksinimleri_backend_ile_ayni():
    """Vercel kökteki düz listeyi kullanır, Docker backend/requirements.txt'i: ikisi ayrışmasın."""
    from packaging.requirements import Requirement

    kok = KOK_GEREKSINIMLER.read_bytes()
    assert kok.isascii(), "Vercel ASCII dışı karakteri ayrıştıramıyor"
    satirlar = [s.strip() for s in kok.decode().splitlines() if s.strip()]
    for satir in satirlar:
        assert not satir.startswith(("-", "#")), satir          # -r, -e, --index-url, yorum yok
        istek = Requirement(satir)
        assert not istek.extras and istek.marker is None and not istek.url, satir
        assert all(s.operator in ("==", ">=", "<") and "*" not in s.version for s in istek.specifier), satir
    backend = _paket_adlari((Path(__file__).parents[1] / "requirements.txt").read_text(encoding="utf-8"))
    assert _paket_adlari(kok.decode()) == backend | YALNIZ_VERCEL
