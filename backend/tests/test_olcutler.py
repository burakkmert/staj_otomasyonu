"""20 uydurma form ve okuma ölçütleri (yol_haritası 12. bölüm), sahte okuyucuyla ve internetsiz."""

import copy
import json
from pathlib import Path

import pytest
from sqlalchemy import func, select

from app import veritabani_sifirla
from app.baslangic_verisi import UYDURMA_OGRENCILER, yukle
from app.belge_dosyasi import ozet
from app.dogrulama import iban_gecerli, tc_gecerli
from app.modeller import Basvuru
from app.okuma.alanlar import BELGELER
from app.okuma.sahte import SahteOkuyucu, beklenenden_cevap, ornek_form_cevaplayici
from app.okuma.temel import GunlukSinirDoldu, ServisHatasi
from app.okuma_denemesi.__main__ import denemeyi_calistir, onceki_okumalar
from app.okuma_denemesi.karsilastirma import degerler_ayni, karsilastir
from app.okuma_denemesi.olcutler import emin_ama_yanlis_alanlar, olcut_raporu, vakalari_dene

FORMLAR = Path("/ornek_formlar")
if not (FORMLAR / "beklenen.json").exists():
    pytest.skip("ornek_formlar bağlı değil", allow_module_level=True)

BEKLENEN = json.loads((FORMLAR / "beklenen.json").read_text(encoding="utf-8"))["formlar"]
VAKALAR = [f for f in BEKLENEN if f["belge"] != "EK-2"]


@pytest.fixture
def hazir_db(db):
    yukle(db)
    db.commit()
    return db


def dogru_okuma() -> dict[str, dict]:
    return {f["dosya"]: beklenenden_cevap(f, BELGELER[f["belge"]]) for f in BEKLENEN}


def dene(db, veriler) -> dict:
    return {v.vaka: v for v in vakalari_dene(db, BEKLENEN, veriler, FORMLAR)}


def oku(veriler: dict, vaka: str, belge: str = "EK-1") -> dict:
    return veriler[next(f["dosya"] for f in BEKLENEN if f["vaka"] == vaka and f["belge"] == belge)]


def alan(deger: str | None, emin: str = "evet") -> dict:
    return {"durum": "dolu" if deger else "bos", "deger": deger, "emin": emin}


# --- formlar ----------------------------------------------------------------------


def test_yirmi_form_ve_gruplari():
    gruplar = [f["grup"] for f in VAKALAR]
    assert [gruplar.count(g) for g in ("hatasiz", "bos_normal", "hatali")] == [3, 3, 14]
    assert [f["vaka"] for f in VAKALAR if f["grup"] is None] == ["09"]     # 21. dosya, ölçüte girmez


def test_dosyalar_var_ve_icerikleri_farkli():
    """Sahte okuyucu formu içeriğinden tanır; iki dosya aynı olursa yanlış form okunmuş sayılır."""
    ozetler = [ozet((FORMLAR / f["dosya"]).read_bytes()) for f in BEKLENEN]
    assert len(set(ozetler)) == len(BEKLENEN) == 24


def test_formdaki_kisi_hesapla_ayni():
    hesaplar = {eposta: (ad, no, telefon) for eposta, ad, no, telefon in UYDURMA_OGRENCILER}
    for f in VAKALAR:
        a = {k: v["deger"] for k, v in f["alanlar"].items()}
        if f["belge"] == "EK-1":                      # EK-1A'da başvuru açılmaz
            assert f["basvuru"]["ogrenci"] == a["eposta"]
        assert hesaplar[a["eposta"]] == (a["ad_soyad"], a["ogrenci_no"], a["telefon"])
        assert len(a["ogrenci_no"]) == 12


def test_numara_hatasi_yalnizca_kendi_formunda():
    assert [f["vaka"] for f in VAKALAR if not tc_gecerli(f["alanlar"]["tc_kimlik_no"]["deger"])] == ["13"]
    ibanlar = {f["vaka"]: f["alanlar"]["iban"]["deger"] for f in BEKLENEN if f["belge"] == "EK-2"}
    assert [v for v, i in ibanlar.items() if i and not iban_gecerli(i)] == ["16"]


# --- ölçütler: doğru okuma ----------------------------------------------------------


def test_dogru_okumada_uc_olcut_tutar(hazir_db, tmp_path):
    okuyucu = SahteOkuyucu(ornek_form_cevaplayici(FORMLAR))
    _, rapor = denemeyi_calistir(okuyucu, FORMLAR, tmp_path, 0, yaz=lambda _: None, db=hazir_db)
    metin = rapor.read_text(encoding="utf-8")
    assert metin.count("**TUTTU**") == 3
    assert "14 / 14 yakalandı" in metin and "3 / 3 form mesajsız" in metin


def test_her_hatali_formda_tek_hata(hazir_db):
    """Hatalı formda beklenen madde (ya da sarı alan) dışında hiçbir şey bulunmaz."""
    sonuclar = dene(hazir_db, dogru_okuma())
    for f in VAKALAR:
        if f["grup"] is None or f["belge"] == "EK-1A":
            continue
        v, beklenen = sonuclar[f["vaka"]], f.get("yakalanma", {})
        assert set(v.maddeler) <= set(beklenen.get("maddeler", [])) | ({29} if f["vaka"] == "12" else set()), v
        assert set(v.sari_alanlar) <= set(beklenen.get("sari_alanlar", [])), v
        if f["grup"] == "hatali":
            assert v.yakalandi, v
        else:
            assert v.mesaj_satirlari == [], v


# --- ölçütler: kötü okuma fark edilir ------------------------------------------------


def test_yanlis_okunan_bitis_hatayi_gizlerse_yakalanmaz(hazir_db):
    """Model 05'teki yanlış bitişi "düzelterek" okursa hata kaçar; 1. ve 3. ölçüt bunu gösterir."""
    veriler = dogru_okuma()
    oku(veriler, "05")["alanlar"]["staj_bitis"] = alan("02.08.2027")
    v = dene(hazir_db, veriler)
    assert v["05"].yakalandi is False
    sonuclar = [karsilastir(f, veriler[f["dosya"]], BELGELER[f["belge"]]) for f in BEKLENEN]
    assert [(d, k.anahtar) for d, k in emin_ama_yanlis_alanlar(sonuclar)] == [
        ("EK-1_05_bitis_tarihi_yanlis.pdf", "staj_bitis")]
    metin = "\n".join(olcut_raporu(sonuclar, list(v.values())))
    assert metin.count("**TUTMADI**") == 2 and "13 / 14 yakalandı" in metin


def test_emin_olunmayan_yanlis_birinci_olcute_girmez():
    f = next(f for f in BEKLENEN if f["vaka"] == "05")
    veri = beklenenden_cevap(f, BELGELER["EK-1"])
    veri["alanlar"]["staj_bitis"] = alan("02.08.2027", emin="hayir")
    veri["alanlar"]["staj_turu_gun_sayisi"] = alan("Yaz stajı 1 - 20 iş günü")      # yazım farkı, gün doğru
    assert emin_ama_yanlis_alanlar([karsilastir(f, veri, BELGELER["EK-1"])]) == []
    veri["alanlar"]["staj_turu_gun_sayisi"] = alan("Yaz stajı 1, 30 iş günü")
    assert [k.anahtar for _, k in emin_ama_yanlis_alanlar([karsilastir(f, veri, BELGELER["EK-1"])])] == [
        "staj_turu_gun_sayisi"]


def test_bos_kalmasi_normal_formda_mesaj_ikinci_olcutu_bozar(hazir_db):
    veriler = dogru_okuma()
    oku(veriler, "03")["alanlar"]["calisan_sayisi"] = alan(None)
    v = dene(hazir_db, veriler)
    assert v["03"].mesaj_satirlari
    assert "2 / 3 form mesajsız" in "\n".join(olcut_raporu([], list(v.values())))


def test_net_gorulemeyen_kase_hocaya_duser(hazir_db):
    veriler = dogru_okuma()
    oku(veriler, "06")["isaretler"]["isyeri_kasesi"] = "emin_degil"
    v = dene(hazir_db, veriler)["06"]
    assert v.yakalandi and v.neden == "24. madde (hocaya)"


@pytest.mark.parametrize("vaka, anahtar, madde", [
    ("07", "ucret_aliyor_mu", 26), ("14", "ucret_aliyor_mu", 26), ("15", "muhendis_sayisi_alani", 51),
])
def test_net_okunamayan_zorunlu_alan_hocaya_duser(hazir_db, vaka, anahtar, madde):
    """Alan EK-3'te olmadığı için sarı görünmez; hata kaçmaz, başvuru hocaya düşer."""
    veriler = dogru_okuma()
    oku(veriler, vaka)["alanlar"][anahtar]["emin"] = "hayir"
    v = dene(hazir_db, veriler)[vaka]
    assert v.yakalandi and v.maddeler == {madde: "hocaya_duser"}
    assert v.mesaj_satirlari == [] and v.sari_alanlar == []


@pytest.mark.parametrize("gunler, emin, yakalanir", [
    ("Pazartesi, Çarşamba", "evet", True), ("Pazartesi, Çarşamba, Cuma", "hayir", True),
    ("Pazartesi, Çarşamba, Cuma", "evet", False),
])
def test_donem_ici_isaretli_gun(hazir_db, gunler, emin, yakalanir):
    veriler = dogru_okuma()
    oku(veriler, "19", "EK-1A")["alanlar"]["staj_gunleri"] = alan(gunler, emin)
    v = dene(hazir_db, veriler)["19"]
    assert v.yakalandi is yakalanir and v.basvuru_acildi is False


def test_gunler_yazim_farki():
    assert degerler_ayni("Pazartesi, Salı", "PAZARTESİ - SALI", "gunler") == (True, True)
    assert degerler_ayni("Pazartesi, Salı", "Pazartesi", "gunler")[0] is False


def test_okunmayan_form_varsa_olcut_tuttu_denmez(hazir_db):
    veriler = dogru_okuma()
    del veriler["EK-2_16_iban_hatali.pdf"]
    v = dene(hazir_db, veriler)
    assert v["16"].okundu is False
    metin = "\n".join(olcut_raporu([], list(v.values())))
    assert metin.count("**EKSİK**") == 2 and "13 / 14 yakalandı" in metin


# --- yarım kalan denemeyi sürdürme ---------------------------------------------------


def test_yarim_kalan_deneme_surdurulur(hazir_db, tmp_path):
    """Günlük sınır dolunca kalan formlar sonra okunur; okunanlar için yeniden istek gönderilmez."""
    dogru = ornek_form_cevaplayici(FORMLAR)
    sayac = {"n": 0}

    def sinirli(belge, tanim):
        sayac["n"] += 1
        if sayac["n"] == 3:
            raise ServisHatasi("503")
        if sayac["n"] > 5:
            raise GunlukSinirDoldu("Günlük sınır doldu.")
        return dogru(belge, tanim)

    ilk = tmp_path / "ilk"
    _, rapor = denemeyi_calistir(SahteOkuyucu(sinirli), FORMLAR, ilk, 0, yaz=lambda _: None,
                                 tekrar_komutu="... --tekrar ilk", db=hazir_db)
    metin = rapor.read_text(encoding="utf-8")
    assert "--tekrar ilk" in metin and "**TUTTU**" not in metin

    onceki = onceki_okumalar(ilk, "sahte")
    assert len(onceki) == 4
    # Form bu arada değiştiyse eski okuma kullanılmaz.
    onceki["EK-1_01_hatasiz_ucretsiz.pdf"]["ozet"] = "eski"
    okuyucu = SahteOkuyucu(dogru)
    sonuclar, _ = denemeyi_calistir(okuyucu, FORMLAR, tmp_path / "ikinci", 0, yaz=lambda _: None, onceki=onceki)
    assert len(okuyucu.okunanlar) == 24 - 3
    assert len(sonuclar) == 24 and not any(s.hata for s in sonuclar)
    with pytest.raises(SystemExit):
        onceki_okumalar(ilk, "baska-model")


def test_okuma_cevaplari_degistirilmez(hazir_db):
    veriler = dogru_okuma()
    kopya = copy.deepcopy(veriler)
    dene(hazir_db, veriler)
    assert veriler == kopya
    assert hazir_db.scalar(select(func.count()).select_from(Basvuru)) == 18      # EK-1A'da başvuru açılmaz


def test_yalnizca_izinli_veritabani_sifirlanir():
    for ad in ("staj", "staj_test", "postgres"):
        with pytest.raises(ValueError):
            veritabani_sifirla.sifirla(ad)
