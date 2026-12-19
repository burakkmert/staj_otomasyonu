"""İmza ve kaşeye ikinci bakış, e-posta ayıklama ve --yeniden. Hiçbiri internete çıkmaz."""

import base64
import io
import json

import httpx
import pytest
from PIL import Image

from app.ek1_bicim import eposta_ayikla
from app.okuma import ikinci_bakis
from app.okuma.alanlar import BELGELER, EK1, EK2
from app.okuma.ikinci_bakis import KUTULAR, TALIMAT, iki_bakisla_oku, kutular, parcalar
from app.okuma.kontrol import BICIM_TUTMUYOR, alani_degerlendir, isaret_degerlendir
from app.okuma.sahte import SahteOkuyucu, beklenenden_cevap, ornek_form_cevaplayici
from app.okuma.temel import Belge, GunlukSinirDoldu, OkumaHatasi, ServisHatasi
from app.okuma_denemesi.__main__ import (
    denemeyi_calistir,
    main,
    onceki_okumalar,
    yeniden_okunacaklari_cikar,
)
from app.okuma_denemesi.karsilastirma import DOGRU, karsilastir
from tests.test_basvuru import (  # noqa: F401  (_hazirlik: testin ortak hazırlığı)
    FORMLAR, _form, _hazirlik, detay, ornek_basvuru,
)
from tests.test_ek1_denetim import HOCA, OGRENCI, madde, sonuc
from tests.test_okuma import PDF, gemini, gemini_cevabi
from tests.test_olcutler import BEKLENEN, dogru_okuma, hazir_db, oku  # noqa: F401
from tests.test_olcutler import dene

ORNEK = ornek_form_cevaplayici(FORMLAR)


def belge(ad: str) -> Belge:
    return Belge.dosyadan(FORMLAR / ad)


def ikinci(**farkli):
    """İkinci bakış her kutuyu dolu görür; verilen işaretler farklıdır. gorunmuyor: kutunun adı."""
    gorunmuyor = farkli.pop("gorunmuyor", None)

    def cevapla(_, tanim):
        return {
            k.anahtar: {"gorulen": "", "yazi_gorunuyor": "hayir" if k.anahtar == gorunmuyor else "evet",
                        **{a: farkli.get(a, "var") for a, _ in k.isaretler}}
            for k in kutular(tanim)
        }
    return cevapla


# --- karar ------------------------------------------------------------------------


@pytest.mark.parametrize("ilk, iki, beklenen", [
    ("var", "var", "var"), ("yok", "yok", "yok"),
    ("var", "yok", "emin_degil"), ("yok", "var", "emin_degil"),
    ("var", "emin_degil", "emin_degil"), ("emin_degil", "var", "emin_degil"),
])
def test_iki_okuma_uyusmazsa_emin_degil(ilk, iki, beklenen):
    veri = {"isaretler": {"ogrenci_imzasi": ilk}, "ikinci_bakis": {"isaretler": {"ogrenci_imzasi": iki}}}
    assert isaret_degerlendir("ogrenci_imzasi", veri, EK1) == beklenen


def test_ikinci_bakis_yapilmamis_eski_okuma_degismez():
    assert isaret_degerlendir("ogrenci_imzasi", {"isaretler": {"ogrenci_imzasi": "var"}}, EK1) == "var"


def test_uyusmazlik_hocaya_duser_ikisi_de_yok_derse_ogrenciye(_hazirlik):
    """20'deki hata: ilk okuma "var", ikinci "yok". Başvuru hocaya işaretli gider."""
    d = detay(*ornek_basvuru("01", SahteOkuyucu(ORNEK, ikinci=ikinci(ogrenci_imzasi="yok"))))
    assert sonuc(d, 25) == HOCA and madde(d, 25)["dikkat"]
    assert d["durum"] == "onay_bekliyor"                     # öğrenciyi engellemez
    assert d["belgeler"]["EK-1"]["isaretler"]["ogrenci_imzasi"]["okunan"] == "var"     # ilk okuma saklanır
    d = detay(*ornek_basvuru("06", SahteOkuyucu(ORNEK, ikinci=ikinci(isyeri_kasesi="yok"))))
    assert sonuc(d, 24) == OGRENCI


def test_kutunun_yazisi_gorunmuyorsa_emin_degil():
    """Kaymış fotoğraf: parçada kutu yok; modelin "var" demesine bakılmaz."""
    okuyucu = SahteOkuyucu(ORNEK, ikinci=ikinci(gorunmuyor="ogrenci_kutusu"))
    veri = iki_bakisla_oku(okuyucu, belge("EK-1_01_hatasiz_ucretsiz.pdf"), EK1).veri
    assert veri["ikinci_bakis"]["isaretler"] == {
        "isyeri_imzasi": "var", "isyeri_kasesi": "var", "ogrenci_imzasi": "emin_degil"}


# --- akış -------------------------------------------------------------------------


def test_okunamayan_belgede_ikinci_istek_gitmez():
    okuyucu = SahteOkuyucu(ORNEK)
    veri = iki_bakisla_oku(okuyucu, belge("EK-1_08_bulanik_fotograf.jpg"), EK1).veri
    assert okuyucu.ikinci_bakilanlar == [] and "ikinci_bakis" not in veri


@pytest.mark.parametrize("hata", [ServisHatasi("503"), GunlukSinirDoldu("doldu")])
def test_servis_hatasinda_belge_sonra_okunur(hata):
    def ikinci_hata(*_):
        raise hata
    with pytest.raises(type(hata)):
        iki_bakisla_oku(SahteOkuyucu(ORNEK, ikinci=ikinci_hata), belge("EK-1_01_hatasiz_ucretsiz.pdf"), EK1)


def test_bozuk_cevapta_isaretler_emin_degil_belge_okunmus_kalir():
    okuyucu = SahteOkuyucu(ORNEK, ikinci=lambda *_: {"baska": 1})
    veri = iki_bakisla_oku(okuyucu, belge("EK-1_01_hatasiz_ucretsiz.pdf"), EK1).veri
    assert set(veri["ikinci_bakis"]["isaretler"].values()) == {"emin_degil"}


# --- kırpma -----------------------------------------------------------------------


def _murekkep(jpeg: bytes) -> float:
    """Mavi (elle atılmış) piksellerin oranı; matbu yazı siyahtır."""
    g = Image.open(io.BytesIO(jpeg)).convert("RGB").resize((400, 120))
    mavi = sum(b - r > 50 for r, _, b in g.getdata())
    return mavi / (400 * 120)


def test_her_belgenin_imza_ve_kaseleri_bir_kutuda():
    for tur, tanim in BELGELER.items():
        bakilan = [a for k in KUTULAR[tur] for a, _ in k.isaretler]
        assert sorted(bakilan) == sorted(a.anahtar for a in tanim.isaretler if a.anahtar != "komisyon_onayi")


def test_parcalar_dogru_kutuyu_gosterir():
    """Dolu öğrenci kutusunda imza kadar mürekkep fazlası var; boş katkı kutusunda hiç yok."""
    dolu = dict((k.anahtar, j) for k, j in parcalar(belge("EK-1_01_hatasiz_ucretsiz.pdf"), EK1))
    bos = dict((k.anahtar, j) for k, j in parcalar(belge("EK-1_20_ogrenci_imzasi_yok.pdf"), EK1))
    assert _murekkep(dolu["ogrenci_kutusu"]) > _murekkep(bos["ogrenci_kutusu"]) * 1.5
    ek2 = dict((k.anahtar, j) for k, j in parcalar(belge("EK-2_12_katki_kutusu_bos.pdf"), EK2))
    assert _murekkep(ek2["katki_talebi_kutusu"]) < 0.0005 < _murekkep(ek2["alt_firma_kutusu"])
    assert all(Image.open(io.BytesIO(j)).width >= 1200 for j in ek2.values())


def test_fotograf_da_kirpilir_bozuk_dosya_hata_verir():
    assert len(parcalar(belge("EK-1_08_bulanik_fotograf.jpg"), EK1)) == 2
    with pytest.raises(OkumaHatasi, match="kırpılamadı"):
        parcalar(PDF, EK1)


# --- Gemini isteği ------------------------------------------------------------------


def test_gemini_ikinci_istekte_yalnizca_parcalar_gider():
    istekler = []

    def isleyici(istek):
        istekler.append(json.loads(istek.content))
        veri = (beklenenden_cevap(_form("01"), EK1) if len(istekler) == 1
                else ikinci(ogrenci_imzasi="yok")(None, EK1))
        return httpx.Response(200, json=gemini_cevabi(veri))

    s = iki_bakisla_oku(gemini(isleyici), belge("EK-1_01_hatasiz_ucretsiz.pdf"), EK1)
    assert s.veri["ikinci_bakis"]["isaretler"]["ogrenci_imzasi"] == "yok"
    assert (s.giris_token, s.cikis_token) == (2000, 400)              # iki isteğin toplamı
    assert len(istekler) == 2
    govde = istekler[1]
    assert [p["type"] for p in govde["input"]] == ["text", "image"] * 2
    assert all(p["resolution"] == "high" for p in govde["input"] if p["type"] == "image")
    assert base64.b64decode(govde["input"][1]["data"])[:2] == b"\xff\xd8"
    # İlk okumanın cevabı, dosya adı ve okunan bilgiler gitmez
    yazi = govde["system_instruction"] + "".join(p.get("text", "") for p in govde["input"])
    assert "EK-1_01" not in yazi and "Deniz" not in yazi and "ilk okuma" not in yazi.lower()


def test_talimat_bos_kutuyu_tarif_eder():
    assert "Boş kutuda yalnızca" in TALIMAT and 'imza "yok"' in TALIMAT and "tablo çizgileri" in TALIMAT


# --- e-posta ----------------------------------------------------------------------


@pytest.mark.parametrize("okunan, adres", [
    ("ogrenci15@ornek.test / 0555 000 00 15", "ogrenci15@ornek.test"),          # 16'daki hata
    ("ogrenci15@ornek.test/0555 000 00 15", "ogrenci15@ornek.test"),
    ("0555 000 00 15 - ogrenci15@ornek.test", "ogrenci15@ornek.test"),
    ("E-posta: a.b@ornek.test, Tel: 0266 000 00 10", "a.b@ornek.test"),
    ("ogrenci15@ornek.test", "ogrenci15@ornek.test"),
    ("ali@gmail", "ali@gmail"), ("ornek.test", "ornek.test"),                   # formun hatası: 8, 49 bakar
    ("a@ornek.test / b@ornek.test", None),                                      # hangisi belli değil
    ("ali veli@ornek.test", None),                                              # adresin parçası olabilir
    ("ogrenci15@ornek.test0555 000 00 15", None),                               # yapışmış, ayrılamıyor
    ("ogrenci15 / 0555 000 00 15", None),
])
def test_eposta_ayikla(okunan, adres):
    assert eposta_ayikla(okunan) == adres


def test_eposta_alani_ayiklanir_ham_deger_saklanir():
    a = alani_degerlendir("eposta", {"durum": "dolu", "deger": "a@ornek.test / 0555 000 00 15", "emin": "evet"})
    assert a.emin and a.deger == a.ek3_degeri == "a@ornek.test" and a.model_degeri.endswith("15")
    a = alani_degerlendir("isyeri_eposta", {"durum": "dolu", "deger": "a@x.test / b@x.test", "emin": "evet"})
    assert not a.emin and a.neden == BICIM_TUTMUYOR


def test_16_eposta_denemede_dogru_sayilir(hazir_db):  # noqa: F811
    veriler = dogru_okuma()
    oku(veriler, "16")["alanlar"]["eposta"]["deger"] = "ogrenci15@ornek.test / 0555 000 00 15"
    form = next(f for f in BEKLENEN if f["vaka"] == "16" and f["belge"] == "EK-1")
    kalem = next(k for k in karsilastir(form, veriler[form["dosya"]], EK1).kalemler if k.anahtar == "eposta")
    assert kalem.sonuc == DOGRU and kalem.bicim_farki
    assert dene(hazir_db, veriler)["16"].maddeler == {}


# --- deneme: rapor ve --yeniden -------------------------------------------------------


def test_20_uyusmazlikla_yakalanir_ve_raporda_gorunur(hazir_db, tmp_path):  # noqa: F811
    """İlk okuma 20'de olmayan imzaya "var" der; ikinci bakış "yok" der."""
    yirmi = belge("EK-1_20_ogrenci_imzasi_yok.pdf").icerik

    def ilk(b, tanim):
        cevap = ORNEK(b, tanim)
        if b.icerik == yirmi:
            cevap["isaretler"]["ogrenci_imzasi"] = "var"
            cevap["isaret_incelemeleri"]["ogrenci_imzasi"] = {
                "islak": "evet", "duz_zemin": "yok", "keskin_kenar": "hayir"}
        return cevap

    def iki(b, tanim):
        dogru = ORNEK(b, tanim)["isaretler"]
        return ikinci(**dogru)(b, tanim)

    _, rapor = denemeyi_calistir(SahteOkuyucu(ilk, ikinci=iki), FORMLAR, tmp_path, 0, yaz=lambda _: None, db=hazir_db)
    metin = rapor.read_text(encoding="utf-8")
    assert "14 / 14 yakalandı" in metin and "25. madde (hocaya)" in metin
    assert "İki okuma uyuşmadı (hocaya düşer): 1" in metin
    assert "boşuna hocaya düşen): 0" in metin and "kaçan): 0" in metin
    assert "| EK-1_20_ogrenci_imzasi_yok.pdf | ogrenci_imzasi | yok | var | yok |" in metin


def test_yeniden_yalnizca_istenen_formlari_okur(tmp_path):
    denemeyi_calistir(SahteOkuyucu(ORNEK), FORMLAR, tmp_path / "ilk", 0, yaz=lambda _: None)
    onceki = yeniden_okunacaklari_cikar(onceki_okumalar(tmp_path / "ilk", "sahte"), BEKLENEN, "16, 20")
    okuyucu = SahteOkuyucu(ORNEK)
    sonuclar, _ = denemeyi_calistir(okuyucu, FORMLAR, tmp_path / "iki", 0, yaz=lambda _: None, onceki=onceki)
    assert len(okuyucu.okunanlar) == len(okuyucu.ikinci_bakilanlar) == 3       # EK-1_16, EK-2_16, EK-1_20
    assert len(sonuclar) == 24


def test_yeniden_yanlis_kullanim():
    with pytest.raises(SystemExit, match="99"):
        yeniden_okunacaklari_cikar({}, BEKLENEN, "16,99")
    with pytest.raises(SystemExit):
        main(["--yeniden", "16"])


def test_onbellek_anahtari_ikinci_bakisla_degisir(monkeypatch):
    from app.okuma_isi import onbellek_anahtari

    once = onbellek_anahtari("x", EK1, SahteOkuyucu())
    monkeypatch.setattr(ikinci_bakis, "TALIMAT", "başka")
    assert onbellek_anahtari("x", EK1, SahteOkuyucu()) != once
