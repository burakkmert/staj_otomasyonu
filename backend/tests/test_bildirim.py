"""Bildirim (app.bildirim): güncel_ayarlar 10. ve 12. bölüm, 19 Aralık 2026 kararları.

Sahte göndericiyle çalışır: e-posta ve Telegram hiçbir yere gitmez, bellekte tutulur.
"Bugün" saat.bugunu_ayarla ile ilerletilir; zamanlayıcının turu elle çalıştırılır.
"""

import json
from datetime import date, timedelta

import pytest
from sqlalchemy import select

from app import giris, saat
from app.baslangic_verisi import UYDURMA_OGRENCILER
from app.bildirim import gonderim, kurallar, metinler
from app.bildirim.eksikler import deger_iceriyor, eksik_listesi
from app.bildirim.saglayici import GonderimHatasi, Mesaj
from app.bildirim.saglayici.sahte import ENGELLEYENLER, GIDENLER, HATALI_KANALLAR
from app.bildirim.saglayici.smtp import SmtpGonderici
from app.modeller import Basvuru, Bildirim
from app import okuma_isi
from app.okuma.alanlar import EK1
from app.okuma.sahte import SahteOkuyucu, beklenenden_cevap
from tests.test_basvuru import (  # noqa: F401
    FORMLAR, _form, _hazirlik, detay, guz_ekle, istemci_ac, okuyucu, onayla_gonder, ornek_basvuru, yukle_dosya,
)
from tests.test_hoca import baskan, gonderilmis, uye
from tests.test_panel import kaydet, onizle
from tests.test_telegram import telegram_bagla

GIRIS_KONUSU = "Staj Yönetim Sistemi giriş kodunuz"
SOHBET = 7000000004        # uydurma Telegram sohbet numarası (32 bite sığmaz)


@pytest.fixture(autouse=True)
def _yeniden_giris(monkeypatch):
    # Testler aynı hesaba birkaç kez girer; yeni kod için 60 saniye beklenmesin.
    monkeypatch.setattr(giris, "YENI_KOD_BEKLEME", timedelta(0))


def gun(ay: int, gun_: int) -> date:
    return date(2027, ay, gun_)


def tur(db, bugun: date | None = None, simdi=None) -> dict:
    """Zamanlayıcının bir turu: kurallar, sonra gönderim."""
    if bugun is not None:
        saat.bugunu_ayarla(bugun)
    db.expire_all()
    sonuc = kurallar.tur_calistir(db, simdi=simdi)
    gonderim.bekleyenleri_gonder(db)
    return sonuc


def mesajlar(db, bid: int) -> list[Bildirim]:
    db.expire_all()
    return db.scalars(select(Bildirim).where(Bildirim.basvuru_id == bid).order_by(Bildirim.id)).all()


def giden(kanal: str = "eposta") -> list[Mesaj]:
    # Konusuz mesajlar botun bağlama cevaplarıdır, bildirim değildir. Büroya giden SGK listesi
    # hatırlatması test_bildirim_kanallari.py'de denenir.
    return [m for m in GIDENLER[kanal] if m.konu and m.konu != GIRIS_KONUSU and not m.konu.startswith("SGK listesi")]


def cikis(c, db) -> None:
    assert c.post("/api/giris/cikis").status_code == 200
    gonderim.bekleyenleri_gonder(db)


def donem_id() -> int:
    return baskan().get("/api/yonetim/panel").json()["donem"]["id"]


# --- metinler ---------------------------------------------------------------------------


@pytest.mark.parametrize("yil, yonelme, bulunma", [
    (2027, "ye", "de"), (2026, "ya", "da"), (2020, "ye", "de"), (2030, "a", "da"), (2000, "e", "de"),
    (2024, "e", "te"), (2029, "a", "da"),
])
def test_tarih_ekleri(yil, yonelme, bulunma):
    assert metinler.tarihe(date(yil, 10, 2)) == f"2 Ekim {yil}'{yonelme}"
    assert metinler.tarihte(date(yil, 7, 5)) == f"5 Temmuz {yil}'{bulunma}"


def test_aralik_yaz():
    assert metinler.aralik_yaz(gun(7, 5), gun(8, 2)) == "5 Temmuz – 2 Ağustos 2027"
    assert metinler.aralik_yaz(date(2026, 12, 28), gun(1, 22)) == "28 Aralık 2026 – 22 Ocak 2027"


def test_deger_iceriyor():
    degerler = {"2027-07-30", "H", "Çınaraltı Yazılım Ltd. Şti."}
    from app.bildirim.eksikler import _tarih_bicimleri
    for d in list(degerler):
        degerler |= _tarih_bicimleri(d)
    assert deger_iceriyor("Bitiş 30.07.2027 yazılmış", degerler)
    assert deger_iceriyor("Bitiş 30 Temmuz yazılmış", degerler)
    assert deger_iceriyor("Cevap (H) olmalı", degerler)
    assert deger_iceriyor("çınaraltı yazılım ltd. şti. kaşesi", degerler)
    assert not deger_iceriyor("EK-1'de şu alanlar boş: Doğum tarihi.", degerler)
    assert not deger_iceriyor("Hafta içi", degerler)          # "H" tam sözcük değil


# --- giriş kodu ---------------------------------------------------------------------------


def test_giris_kodu_epostayla_gider_kod_kaydedilmez(db, monkeypatch):
    monkeypatch.setattr(giris, "KOD_GECERLILIK", timedelta(minutes=15))
    istemci_ac(1)
    m = GIDENLER["eposta"][0]
    assert m.alici == "ogrenci1@ornek.test" and m.konu == GIRIS_KONUSU
    assert "123456" in m.metin and "15 dakika geçerli" in m.metin
    kayit = db.scalars(select(Bildirim).where(Bildirim.tur == "giris_kodu")).one()
    assert kayit.durum == "gonderildi" and "123456" not in kayit.metin


def test_giris_kodu_gonderilemezse_de_giris_devam_eder(db):
    HATALI_KANALLAR.add("eposta")
    istemci_ac(1)                                   # kod terminalde; e2e'deki sabit kod da çalışır
    kayit = db.scalars(select(Bildirim).where(Bildirim.tur == "giris_kodu")).one()
    assert kayit.durum == "hata"
    HATALI_KANALLAR.clear()
    gonderim.bekleyenleri_gonder(db)                # giriş kodu yeniden gönderilmez (kod kayıtta yok)
    assert GIDENLER["eposta"] == []


# --- eksikle çıkma ---------------------------------------------------------------------------


def test_cikis_yapinca_butun_eksikler_tek_mesajda_gider(okuyucu, db):
    c, bid = ornek_basvuru("04", okuyucu)            # doğum tarihi boş
    ekran = {k["no"]: k["mesaj"] for k in detay(c, bid)["kontroller"]}
    cikis(c, db)
    assert len(giden()) == 1
    m = giden()[0]
    assert m.alici == "ogrenci4@ornek.test" and m.konu == "Staj başvurunuzda eksik var"
    assert m.metin.startswith("Sayın Barış Hayalioğlu,")
    assert "Başvurunuzda şunlar henüz tamam değil:" in m.metin
    assert f"• {ekran[4]}" in m.metin                  # öğrencinin ekranda gördüğü yazı
    assert "• EK-3'ü okuyup onay kutusunu işaretlemelisiniz." in m.metin
    assert "http://localhost:5173/basvurum" in m.metin
    assert "(4)" not in m.metin and "4. madde" not in m.metin       # numara öğrenciye görünmez
    kayit = mesajlar(db, bid)[0]
    assert kayit.tur == "eksik" and 4 in kayit.ayrinti["maddeler"]   # numara kayıtta
    # Yeniden çıkınca aynı mesaj ikinci kez gitmez
    c2 = istemci_ac(4)
    cikis(c2, db)
    assert len(giden()) == 1


def test_okunan_degeri_iceren_yazi_yerine_degersiz_sorun(okuyucu, db):
    c, bid = ornek_basvuru("05", okuyucu)            # bitiş 30 Temmuz yazılmış
    ekran = {k["no"]: k["mesaj"] for k in detay(c, bid)["kontroller"]}
    cikis(c, db)
    metin = giden()[0].metin
    assert ekran[17] not in metin
    assert "• EK-1'deki bitiş tarihi, başlama tarihi ve gün sayısıyla uyuşmuyor." in metin
    assert "30" not in metin.split("tamam değil:")[1].split("Eksikleri")[0]


def test_ekrandayken_gitmez_30_dakika_sonra_gider(okuyucu, db):
    _, bid = ornek_basvuru("04", okuyucu)
    simdi = saat.simdi()
    assert tur(db, simdi=simdi)["eksik"] == 0
    assert tur(db, simdi=simdi + timedelta(minutes=29))["eksik"] == 0
    assert tur(db, simdi=simdi + timedelta(minutes=31))["eksik"] == 1
    assert tur(db, simdi=simdi + timedelta(minutes=60))["eksik"] == 0      # bir kez
    assert [m.tur for m in mesajlar(db, bid)] == ["eksik"]


def test_eksigi_olmayan_basvuruya_mesaj_gitmez(okuyucu, db):
    c, bid = ornek_basvuru("01", okuyucu)
    assert c.post(f"/api/basvurular/{bid}/onay").status_code == 200   # hatasız form, kutu da işaretli
    cikis(c, db)
    assert giden() == []


def test_belgesiz_taslaga_mesaj_gitmez(db):
    c = istemci_ac(1)
    bid = c.post("/api/basvurular", json={"staj_turu": "yaz", "kacinci_staj": 1, "baslangic": "2027-07-05",
                                          "cumartesi": False}).json()["id"]
    cikis(c, db)
    assert mesajlar(db, bid) == [] and giden() == []


# --- hatırlatmalar ---------------------------------------------------------------------------


def test_iki_gunde_bir_uc_hatirlatma_sonra_hocaya_duser(okuyucu, db):
    c, bid = ornek_basvuru("04", okuyucu)
    cikis(c, db)                                      # 1 Haziran: ilk mesaj
    b = baskan()

    def dikkat():
        satir = next(s for s in b.get("/api/hoca/basvurular?sekme=ogrencide").json()["basvurular"] if s["id"] == bid)
        return satir["dikkat"]

    assert tur(db, gun(6, 2))["hatirlatma"] == 0
    assert tur(db, gun(6, 3))["hatirlatma"] == 1
    assert tur(db, gun(6, 4))["hatirlatma"] == 0
    assert tur(db, gun(6, 5))["hatirlatma"] == 1
    assert tur(db, gun(6, 7))["hatirlatma"] == 1
    assert "3 hatırlatmaya rağmen eksik" not in dikkat()
    assert tur(db, gun(6, 9))["hatirlatma"] == 0      # en çok 3
    assert tur(db, gun(6, 13))["hatirlatma"] == 0
    assert [m.konu for m in giden()] == ["Staj başvurunuzda eksik var"] + [
        f"Hatırlatma ({n}/3): Staj başvurunuzda eksik var" for n in (1, 2, 3)]
    assert "3 hatırlatmaya rağmen eksik" in dikkat()
    db.expire_all()
    assert db.get(Basvuru, bid).durum == "eksik_var"   # durum değişmez


def test_hatirlatma_guncel_listeyi_tasir_sayac_sifirlanmaz(okuyucu, db):
    c, bid = ornek_basvuru("04", okuyucu)
    cikis(c, db)
    assert "Doğum tarihi" in giden()[0].metin
    # Öğrenci doğum tarihini formda girer, yeni formu indirip imzalatarak yükler
    c = istemci_ac(4)
    assert c.put(f"/api/basvurular/{bid}/formlar/EK-1",
                 json={"degerler": {"dogum_tarihi": "2005-03-14"}}).status_code == 200
    cevap = beklenenden_cevap(_form("04"), EK1)
    cevap["alanlar"]["dogum_tarihi"] = {"durum": "dolu", "deger": "14.03.2005", "emin": "evet"}
    assert yukle_dosya(c, bid, "EK-1", b"%PDF-1.4 imzali yeni form", girilen=cevap).status_code == 202
    okuma_isi.bekleyenleri_isle(okuyucu=SahteOkuyucu(lambda belge, tanim: cevap))
    tur(db, gun(6, 3))
    son = giden()[-1]
    assert son.konu == "Hatırlatma (1/3): Staj başvurunuzda eksik var"
    assert "Doğum tarihi" not in son.metin and "onay kutusunu" in son.metin


def test_aralik_ve_sayi_panelden(okuyucu, db):
    d = donem_id()
    h = baskan()
    assert kaydet(h, d, "ayar", "hatirlatma_araligi_gun", {"deger": 1}).status_code == 200
    assert kaydet(h, d, "ayar", "en_cok_hatirlatma", {"deger": 1}).status_code == 200
    c, bid = ornek_basvuru("04", okuyucu)
    cikis(c, db)
    assert tur(db, gun(6, 2))["hatirlatma"] == 1
    assert tur(db, gun(6, 3))["hatirlatma"] == 0
    assert giden()[-1].konu == "Hatırlatma (1/1): Staj başvurunuzda eksik var"


def test_pazartesi_disi_sebepli_basvuruda_gun_eksik_sayilmaz(okuyucu, db):
    # 23 Aralık 2026: önceden izin yok; sebep yazıldıysa 15. madde komisyona düşer, öğrenciye eksik değildir.
    from tests.test_basvuru import yukle_dosya
    from app import okuma_isi
    c = istemci_ac(4)
    bid = c.post("/api/basvurular", json={"staj_turu": "yaz", "kacinci_staj": 1, "baslangic": "2027-07-06",
                                          "cumartesi": False, "baslangic_sebebi": "İşyeri pazartesi kapalı."}).json()["id"]
    dosya = "EK-1_04_dogum_tarihi_bos.pdf"
    yukle_dosya(c, bid, "EK-1", (FORMLAR / dosya).read_bytes(), dosya)
    okuma_isi.bekleyenleri_isle(okuyucu=okuyucu)
    liste = eksik_listesi(db, db.get(Basvuru, bid))
    assert 15 not in liste.maddeler and liste.bilgi == []
    assert liste.var                                  # öğrencinin yapacakları da var
    cikis(c, db)
    assert "izin" not in giden()[0].metin.lower()


# --- hocanın kararı ---------------------------------------------------------------------------


def test_onay_mesaji(okuyucu, db):
    _, bid = gonderilmis("01", okuyucu)
    assert baskan().post(f"/api/hoca/basvurular/{bid}/karar", json={"karar": "onayla"}).status_code == 200
    gonderim.bekleyenleri_gonder(db)
    m = giden()[-1]
    assert m.konu == "Staj başvurunuz onaylandı"
    assert "2027 yaz stajı başvurunuzu (5 Temmuz – 2 Ağustos 2027) staj komisyonu onayladı" in m.metin
    assert "SGK girişiniz staj bürosu tarafından yapılacaktır" in m.metin


def test_duzeltme_mesaji_sonra_ayni_hatirlatma_duzeni(okuyucu, db):
    c, bid = gonderilmis("01", okuyucu)
    notu = "EK-1'deki işyeri adresini tam yaz."
    baskan().post(f"/api/hoca/basvurular/{bid}/karar", json={"karar": "duzeltme", "gerekce": notu})
    gonderim.bekleyenleri_gonder(db)
    assert giden()[-1].konu == "Staj başvurunuzda düzeltme istendi" and f"\"{notu}\"" in giden()[-1].metin
    cikis(c, db)                                      # ilk mesaj karar mesajıydı; yenisi gitmez
    assert len(giden()) == 1
    tur(db, gun(6, 3))
    son = giden()[-1]
    assert son.konu == "Hatırlatma (1/3): Staj başvurunuzda eksik var"
    assert f"Komisyon başkanının istediği düzeltme: \"{notu}\"" in son.metin


def test_ret_mesaji(okuyucu, db):
    _, bid = gonderilmis("01", okuyucu)
    baskan().post(f"/api/hoca/basvurular/{bid}/karar", json={"karar": "reddet", "gerekce": "Staj alanı uygun değil."})
    gonderim.bekleyenleri_gonder(db)
    m = giden()[-1]
    assert m.konu == "Staj başvurunuz reddedildi"
    assert "\"Staj alanı uygun değil.\"" in m.metin and "staj.komisyonu@ornek.test" in m.metin
    assert tur(db, gun(6, 10))["hatirlatma"] == 0     # reddedilen başvuruya hatırlatma yok


# --- panel değişikliği -------------------------------------------------------------------------


def test_panelden_eklenen_sart_mesaj_gonderir_sayac_bastan(okuyucu, db):
    h, d = baskan(), donem_id()
    assert kaydet(h, d, "ayar", "ek2", {"acik": False}).status_code == 200
    c, bid = ornek_basvuru("02", okuyucu)            # ücretli, EK-2 istenmedi
    assert onayla_gonder(c, bid).status_code == 200
    cikis(c, db)
    assert giden() == []                               # komisyonda: eksik yok
    assert onizle(h, d, "ayar", "ek2", {"acik": True}).json()["eksige_donen"] == 1
    assert mesajlar(db, bid) == []                     # önizleme mesaj yazmaz
    assert kaydet(h, d, "ayar", "ek2", {"acik": True}).status_code == 200
    gonderim.bekleyenleri_gonder(db)
    m = giden()[-1]
    assert m.konu == "Staj başvurunuzda yeni bir şart var"
    assert "Komisyon staj şartlarını değiştirdi ve başvurunuz \"Eksik var\" durumuna döndü." in m.metin
    assert "EK-2" in m.metin
    kayit = mesajlar(db, bid)[0]
    assert kayit.tur == "panel_eksik" and kayit.anahtar == f"eksik:{bid}:1:0"
    tur(db, gun(6, 3))
    assert giden()[-1].konu == "Hatırlatma (1/3): Staj başvurunuzda eksik var"


# --- takvim hatırlatmaları -------------------------------------------------------------------


def test_takvim_hatirlatmalari_bir_kez(okuyucu, db):
    guz_ekle(db)                                      # güz 27 Eylül: son teslim 30 gün sonra, 27 Ekim
    _, bid = gonderilmis("01", okuyucu)               # 5 Temmuz - 2 Ağustos
    assert tur(db, gun(6, 24))["takvim"] == 0
    assert tur(db, gun(6, 25))["takvim"] == 1          # 10 gün kala, onay yok
    assert giden()[-1].konu == "Staj başvurunuz henüz onaylanmadı"
    assert "Stajınız 5 Temmuz 2027'de başlıyor ancak başvurunuz henüz onaylanmadı" in giden()[-1].metin
    assert tur(db, gun(6, 26))["takvim"] == 0
    baskan().post(f"/api/hoca/basvurular/{bid}/karar", json={"karar": "onayla"})
    assert tur(db, gun(6, 27))["takvim"] == 0
    assert tur(db, gun(6, 28))["takvim"] == 1          # 7 gün kala: dilekçe
    assert "en az 5 gün önce dilekçeyle fakülteye bildirmeniz gerekir" in giden()[-1].metin
    assert tur(db, gun(7, 2))["takvim"] == 1           # 3 gün kala: SGK
    assert "SGK kaydınızın yapıldığını e-Devlet'ten kontrol ediniz" in giden()[-1].metin
    assert tur(db, gun(7, 3))["takvim"] == 0
    assert tur(db, gun(8, 1))["takvim"] == 0
    assert tur(db, gun(8, 2))["takvim"] == 1           # bitiş günü
    m = giden()[-1]
    assert "Stajınız bugün, 2 Ağustos 2027'de bitiyor." in m.metin
    assert "Staj defterinizi, vlog bağlantınızı ve sicil fişinizi 27 Ekim 2027'ye kadar teslim ediniz." in m.metin
    assert tur(db, gun(8, 3))["takvim"] == 0
    assert tur(db, gun(10, 16))["takvim"] == 0
    assert tur(db, gun(10, 17))["takvim"] == 1         # son teslimden 10 gün önce
    assert giden()[-1].metin.split("\n\n")[1].startswith("Teslime 10 gün kaldı.")
    assert tur(db, gun(10, 18))["takvim"] == 0
    turler = [m.tur for m in mesajlar(db, bid)]
    assert turler == ["hatirlatma_onay", "karar_onay", "hatirlatma_dilekce", "hatirlatma_sgk",
                      "hatirlatma_teslim", "hatirlatma_teslim"]


def test_onaylanmis_basvuruya_onay_hatirlatmasi_gitmez(okuyucu, db):
    _, bid = gonderilmis("01", okuyucu)
    baskan().post(f"/api/hoca/basvurular/{bid}/karar", json={"karar": "onayla"})
    tur(db, gun(6, 25))
    assert "hatirlatma_onay" not in [m.tur for m in mesajlar(db, bid)]


def test_cumartesi_stajinda_gercek_bitis_ve_son_teslim(okuyucu, db):
    guz_ekle(db)
    c, bid = ornek_basvuru("02", okuyucu, ek2=True)   # 12 Temmuz, cumartesi çalışılıyor
    assert onayla_gonder(c, bid).status_code == 200
    baskan().post(f"/api/hoca/basvurular/{bid}/karar", json={"karar": "onayla"})
    assert tur(db, gun(8, 4))["takvim"] == 1
    metin = giden()[-1].metin
    assert "Stajınız bugün, 4 Ağustos 2027'de bitiyor." in metin
    assert "27 Ekim 2027'ye kadar teslim ediniz" in metin        # yaz stajında güz yarıyılından 30 gün
    assert detay(c, bid)["son_teslim"] == "2027-10-27"


def test_kapali_sart_teslim_mesajina_yazilmaz(okuyucu, db):
    guz_ekle(db)
    h, d = baskan(), donem_id()
    _, bid = gonderilmis("01", okuyucu)
    h.post(f"/api/hoca/basvurular/{bid}/karar", json={"karar": "onayla"})
    assert kaydet(h, d, "ayar", "vlog", {"acik": False}).status_code == 200
    tur(db, gun(8, 2))
    metin = giden()[-1].metin
    assert "vlog" not in metin.lower() and "Staj defterinizi ve sicil fişinizi" in metin
    for sart in ("staj_defteri", "sicil_fisi"):
        assert kaydet(h, d, "ayar", sart, {"acik": False}).status_code == 200
    assert tur(db, gun(10, 17))["takvim"] == 0         # üçü de kapalı: mesaj yok


def test_takvim_gunleri_panelden(okuyucu, db):
    h, d = baskan(), donem_id()
    assert kaydet(h, d, "ayar", "hatirlatma_onay_gun_kala", {"deger": 12}).status_code == 200
    assert kaydet(h, d, "ayar", "dilekce_en_az_gun", {"deger": 6}).status_code == 200
    _, bid = gonderilmis("01", okuyucu)
    assert tur(db, gun(6, 23))["takvim"] == 1
    h.post(f"/api/hoca/basvurular/{bid}/karar", json={"karar": "onayla"})
    tur(db, gun(6, 28))
    assert "en az 6 gün önce" in giden()[-1].metin


# --- kanal ---------------------------------------------------------------------------------


def test_telegram_bagliysa_telegram(okuyucu, db):
    c, bid = ornek_basvuru("04", okuyucu)
    telegram_bagla(c, SOHBET)
    cikis(c, db)
    assert giden("eposta") == [] and len(giden("telegram")) == 1
    assert giden("telegram")[0].alici == str(SOHBET)
    assert mesajlar(db, bid)[0].kanal == "telegram"


def test_telegram_bagli_degilse_eposta(okuyucu, db):
    c, _ = ornek_basvuru("04", okuyucu)
    cikis(c, db)
    assert giden("telegram") == [] and len(giden("eposta")) == 1


def test_panelde_telegram_kapaliysa_eposta(okuyucu, db):
    assert kaydet(baskan(), donem_id(), "ayar", "telegram_bildirimi", {"acik": False}).status_code == 200
    c, _ = ornek_basvuru("04", okuyucu)
    telegram_bagla(c, SOHBET)
    cikis(c, db)
    assert giden("telegram") == [] and len(giden("eposta")) == 1


def test_telegram_gecici_hata_verirse_eposta_baglanti_kalir(okuyucu, db):
    c, bid = ornek_basvuru("04", okuyucu)
    telegram_bagla(c, SOHBET)
    HATALI_KANALLAR.add("telegram")
    c.post("/api/giris/cikis")
    gonderim.bekleyenleri_gonder(db)
    assert len(giden("eposta")) == 1
    kayit = mesajlar(db, bid)[0]
    assert kayit.kanal == "eposta" and kayit.durum == "gonderildi"
    assert kayit.ayrinti["yedek_kanal"] == "Telegram gönderilemedi, e-posta gitti"
    ogrenci = db.get(Basvuru, bid).ogrenci
    assert ogrenci.telegram_chat_id == SOHBET and ogrenci.telegram_koptu is False


def test_bot_engellenmisse_eposta_gider_baglanti_kalkar(okuyucu, db):
    c, bid = ornek_basvuru("04", okuyucu)
    telegram_bagla(c, SOHBET)
    ENGELLEYENLER.add(str(SOHBET))
    cikis(c, db)
    assert len(giden("eposta")) == 1 and mesajlar(db, bid)[0].kanal == "eposta"
    ogrenci = db.get(Basvuru, bid).ogrenci
    assert ogrenci.telegram_chat_id is None and ogrenci.telegram_koptu is True


@pytest.mark.parametrize("sebep", ["kaldirildi", "panelde_kapandi"])
def test_kuyruktaki_telegram_mesaji_son_duruma_gore_gider(okuyucu, db, sebep):
    c, bid = ornek_basvuru("04", okuyucu)
    telegram_bagla(c, SOHBET)
    HATALI_KANALLAR.update({"telegram", "eposta"})
    cikis(c, db)
    assert mesajlar(db, bid)[0].durum == "hata"
    HATALI_KANALLAR.clear()
    if sebep == "kaldirildi":
        assert istemci_ac(4).delete("/api/ben/telegram").status_code == 200
    else:
        assert kaydet(baskan(), donem_id(), "ayar", "telegram_bildirimi", {"acik": False}).status_code == 200
    db.expire_all()
    gonderim.bekleyenleri_gonder(db)
    assert giden("telegram") == [] and len(giden("eposta")) == 1
    kayit = mesajlar(db, bid)[0]
    assert kayit.kanal == "eposta" and "yedek_kanal" not in (kayit.ayrinti or {})


def test_gonderilemeyen_mesaj_kaybolmaz_yeniden_denenir(okuyucu, db):
    c, bid = ornek_basvuru("04", okuyucu)
    HATALI_KANALLAR.add("eposta")
    cikis(c, db)
    kayit = mesajlar(db, bid)[0]
    assert kayit.durum == "hata" and kayit.deneme == 1
    gonderim.bekleyenleri_gonder(db)
    assert mesajlar(db, bid)[0].deneme == 2
    HATALI_KANALLAR.clear()
    gonderim.bekleyenleri_gonder(db)
    kayit = mesajlar(db, bid)[0]
    assert kayit.durum == "gonderildi" and len(giden()) == 1
    gonderim.bekleyenleri_gonder(db)
    assert len(giden()) == 1                           # gönderilmiş mesaj yeniden gitmez


def test_en_cok_deneme_sonra_birakilir(okuyucu, db, monkeypatch):
    from app.yapilandirma import yapilandirma
    monkeypatch.setattr(yapilandirma(), "bildirim_en_cok_deneme", 2)
    c, bid = ornek_basvuru("04", okuyucu)
    HATALI_KANALLAR.add("eposta")
    cikis(c, db)
    gonderim.bekleyenleri_gonder(db)
    gonderim.bekleyenleri_gonder(db)
    assert mesajlar(db, bid)[0].deneme == 2


def test_smtp_baglanamazsa_gonderim_hatasi():
    g = SmtpGonderici("127.0.0.1", 1, "Staj Portalı <staj.komisyonu@ornek.test>", zaman_asimi=2)
    with pytest.raises(GonderimHatasi):
        g.gonder(Mesaj("ogrenci1@ornek.test", "Deneme", "Deneme"))
    assert "sifre" not in repr(SmtpGonderici("x", 1, "y", "kullanici", "gizli")).lower()


# --- gizli bilgiler -----------------------------------------------------------------------------


def _beklenen_degerler(alan: str) -> set[str]:
    beklenen = json.loads((FORMLAR / "beklenen.json").read_text(encoding="utf-8"))
    degerler = set()
    for f in beklenen["formlar"]:
        d = (f.get("alanlar", {}).get(alan) or {}).get("deger")
        if d:
            degerler |= {d, d.replace(" ", "")}
    return degerler


def test_hicbir_mesajda_tc_iban_telefon_yok(okuyucu, db):
    c2, b2 = ornek_basvuru("02", okuyucu, ek2=True)   # IBAN'lı EK-2
    telegram_bagla(c2, SOHBET)
    cikis(c2, db)
    for no in ("04", "05", "06", "07"):
        c, _ = ornek_basvuru(no, okuyucu)
        cikis(c, db)
    c1, b1 = gonderilmis("01", okuyucu)
    baskan().post(f"/api/hoca/basvurular/{b1}/karar", json={"karar": "reddet", "gerekce": "Alan uygun değil."})
    assert onayla_gonder(istemci_ac(2), b2).status_code == 200
    baskan().post(f"/api/hoca/basvurular/{b2}/karar", json={"karar": "onayla"})
    for g in (gun(6, 3), gun(6, 28), gun(7, 9), gun(8, 4)):
        tur(db, g)
    db.expire_all()
    metinler_ = [b.konu + "\n" + b.metin for b in db.scalars(select(Bildirim))]
    metinler_ += [m.konu + "\n" + m.metin for m in GIDENLER["eposta"] + GIDENLER["telegram"]]
    assert giden("telegram") and len(metinler_) > 10
    tc_ler, ibanlar = _beklenen_degerler("tc_kimlik_no"), _beklenen_degerler("iban")
    assert tc_ler and ibanlar
    telefonlar = {t for _, _, _, t in UYDURMA_OGRENCILER} | {t.replace(" ", "") for _, _, _, t in UYDURMA_OGRENCILER}
    for metin in metinler_:
        sade = metin.replace(" ", "")
        for gizli in tc_ler | ibanlar | telefonlar:
            assert gizli.replace(" ", "") not in sade, (gizli, metin)


# --- hoca ekranı ve uçlar ----------------------------------------------------------------------


def test_incelemede_giden_bildirimler(okuyucu, db):
    c, bid = ornek_basvuru("04", okuyucu)
    cikis(c, db)
    for h in (baskan(), uye()):                       # komisyonun iki üyesi de görür
        liste = h.get(f"/api/hoca/basvurular/{bid}").json()["bildirimler"]
        assert len(liste) == 1
        assert liste[0]["tur_metni"] == "Eksik mesajı" and liste[0]["kanal_metni"] == "E-posta"
        assert liste[0]["durum_metni"] == "Gönderildi" and "Doğum tarihi" in liste[0]["metin"]


def test_gelistirme_ucu_bir_tur_calistirir(okuyucu, db):
    _, bid = ornek_basvuru("04", okuyucu)
    ogrenci = db.get(Basvuru, bid).ogrenci
    ogrenci.son_islem = saat.simdi() - timedelta(hours=1)
    db.commit()
    cevap = istemci_ac(1).post("/api/gelistirme/bildirim-turu")
    assert cevap.status_code == 200 and cevap.json()["eksik"] == 1 and cevap.json()["gonderilen"] == 1
    assert len(giden()) == 1
