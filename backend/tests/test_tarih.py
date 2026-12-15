"""Tarih hesabı testleri.

Beklenen değerler docs/yol_haritası.md 12. bölümden, docs/güncel_ayarlar.md 3. bölümdeki
tablodan ve kullanıcının eklediği testlerden gelir. Bu testler veritabanı gerektirmez.
"""

from datetime import date

import pytest

from app.takvim_verisi import TAM_TATILLER_2027, YARIM_GUNLER_2027
from app.tarih import (
    CARSAMBA,
    HAFTA_ICI,
    HAFTA_ICI_VE_CUMARTESI,
    PAZARTESI,
    SALI,
    Takvim,
    TakvimEksikHatasi,
    basvuru_donemi_oner,
    basvuru_zamani_kontrol,
    bitis_hesapla,
    donem_ici_baslangic_kontrol,
    en_erken_baslangic,
    okunur_tarih,
    son_teslim,
    yaz_baslangic_kontrol,
)

BUTUNLEME_SON = date(2027, 7, 2)
DONEM = (date(2027, 5, 24), date(2027, 6, 14))


@pytest.fixture
def takvim() -> Takvim:
    return Takvim(
        tam_tatiller=frozenset(g for g, _ in TAM_TATILLER_2027),
        yarim_gunler=frozenset(g for g, _ in YARIM_GUNLER_2027),
        girilen_yillar=frozenset({2027}),
    )


# --- Yol haritası 12. bölüm: tarih testleri ---------------------------------


def test_5_temmuz_baslangic_bitis_2_agustos(takvim):
    assert bitis_hesapla(date(2027, 7, 5), takvim) == date(2027, 8, 2)


def test_5_temmuz_cumartesi_calisiliyor_bitis_28_temmuz(takvim):
    assert bitis_hesapla(date(2027, 7, 5), takvim, HAFTA_ICI_VE_CUMARTESI) == date(2027, 7, 28)


def test_9_agustos_baslangic_bitis_6_eylul_ve_donem_ayni(takvim):
    assert bitis_hesapla(date(2027, 8, 9), takvim) == date(2027, 9, 6)
    # Başvuru dönemi başlangıca değil, bütünlemeye göre hesaplanır; herkes için aynıdır.
    assert basvuru_donemi_oner(en_erken_baslangic(BUTUNLEME_SON), takvim) == DONEM


def test_28_haziran_bütünleme_haftası_basvuru_durur(takvim):
    sonuc = yaz_baslangic_kontrol(date(2027, 6, 28), BUTUNLEME_SON, takvim)
    assert sonuc.basvuru_durur
    assert "butunleme_bitmedi" in sonuc.kodlar()
    assert "5 Temmuz 2027 Pazartesi" in sonuc.sorunlar[0].mesaj


def test_6_temmuz_sali_izin_yok_basvuru_durur(takvim):
    sonuc = yaz_baslangic_kontrol(date(2027, 7, 6), BUTUNLEME_SON, takvim, hoca_izni=False)
    assert sonuc.basvuru_durur
    assert sonuc.kodlar() == {"izin_gerekli"}


def test_6_temmuz_sali_izin_var_bitis_3_agustos(takvim):
    sonuc = yaz_baslangic_kontrol(date(2027, 7, 6), BUTUNLEME_SON, takvim, hoca_izni=True)
    assert sonuc.uygun
    assert bitis_hesapla(date(2027, 7, 6), takvim) == date(2027, 8, 3)


def test_30_agustos_resmi_tatil_basvuru_durur(takvim):
    sonuc = yaz_baslangic_kontrol(date(2027, 8, 30), BUTUNLEME_SON, takvim)
    assert sonuc.basvuru_durur
    assert sonuc.kodlar() == {"is_gunu_degil"}
    assert sonuc.sorunlar[0].uygun_ilk_gun == date(2027, 9, 6)


def test_butunleme_2_temmuz_onerilen_donem_24_mayis_14_haziran(takvim):
    en_erken = en_erken_baslangic(BUTUNLEME_SON)
    assert en_erken == date(2027, 7, 5)
    assert basvuru_donemi_oner(en_erken, takvim) == DONEM


def test_14_haziranda_gonderim_kabul(takvim):
    assert basvuru_zamani_kontrol(date(2027, 6, 14), *DONEM).uygun


def test_15_haziranda_gonderim_izinsiz_durur(takvim):
    sonuc = basvuru_zamani_kontrol(date(2027, 6, 15), *DONEM)
    assert sonuc.basvuru_durur
    assert sonuc.kodlar() == {"donem_kapali"}


def test_15_haziranda_gonderim_ozel_izinle_kabul(takvim):
    assert basvuru_zamani_kontrol(date(2027, 6, 15), *DONEM, ozel_izin=True).uygun


# --- güncel_ayarlar 3. bölüm: aynı dönemde başvuranların tarihleri ----------


@pytest.mark.parametrize(
    "baslangic, bitis, cumartesili_bitis, teslim",
    [
        (date(2027, 7, 5), date(2027, 8, 2), date(2027, 7, 28), date(2027, 10, 2)),
        (date(2027, 7, 12), date(2027, 8, 9), date(2027, 8, 4), date(2027, 10, 9)),
        (date(2027, 7, 19), date(2027, 8, 13), date(2027, 8, 10), date(2027, 10, 13)),
        (date(2027, 7, 26), date(2027, 8, 20), date(2027, 8, 17), date(2027, 10, 20)),
        (date(2027, 8, 2), date(2027, 8, 27), date(2027, 8, 24), date(2027, 10, 27)),
        (date(2027, 8, 9), date(2027, 9, 6), date(2027, 9, 1), date(2027, 11, 6)),
    ],
)
def test_guncel_ayarlar_tarih_tablosu(takvim, baslangic, bitis, cumartesili_bitis, teslim):
    assert bitis_hesapla(baslangic, takvim) == bitis
    assert bitis_hesapla(baslangic, takvim, HAFTA_ICI_VE_CUMARTESI) == cumartesili_bitis
    assert son_teslim(bitis) == teslim


def test_basvuru_kapanisi_baslangictan_21_takvim_gunu_once(takvim):
    _, kapanis = basvuru_donemi_oner(date(2027, 7, 5), takvim)
    assert (date(2027, 7, 5) - kapanis).days == 21


# --- Kullanıcının eklediği testler ------------------------------------------


def test_25_ekim_hafta_ici_bitis_23_kasim(takvim):
    # 28 Ekim yarım gün, 29 Ekim resmi tatil: ikisi de sayılmaz.
    assert bitis_hesapla(date(2027, 10, 25), takvim, HAFTA_ICI) == date(2027, 11, 23)


def test_ek1a_1_mart_pazartesi_sali_carsamba_bitis_20_nisan(takvim):
    gunler = frozenset({PAZARTESI, SALI, CARSAMBA})
    assert bitis_hesapla(date(2027, 3, 1), takvim, gunler) == date(2027, 4, 20)


def test_ek1a_isaretli_cumartesi_sayilir(takvim):
    # Pzt-Salı-Çarş-Cmt işaretli, 1 Mart'tan 4 gün: 1, 2, 3 ve 6 Mart (cumartesi).
    gunler = frozenset({PAZARTESI, SALI, CARSAMBA, 5})
    assert bitis_hesapla(date(2027, 3, 1), takvim, gunler, gun_sayisi=4) == date(2027, 3, 6)
    # Cumartesi işaretli değilse 6 Mart sayılmaz; sıradaki gün 8 Mart yarım gün, 9-10 tatil.
    gunler = frozenset({PAZARTESI, SALI, CARSAMBA})
    assert bitis_hesapla(date(2027, 3, 1), takvim, gunler, gun_sayisi=4) == date(2027, 3, 15)


@pytest.mark.parametrize("baslangic", [date(2027, 7, 1), date(2027, 6, 29)])
def test_hoca_izni_olsa_bile_butunleme_bitmeden_baslayamaz(takvim, baslangic):
    sonuc = yaz_baslangic_kontrol(baslangic, BUTUNLEME_SON, takvim, hoca_izni=True)
    assert sonuc.basvuru_durur
    assert "butunleme_bitmedi" in sonuc.kodlar()


@pytest.mark.parametrize("baslangic", [date(2027, 7, 10), date(2027, 7, 11)])
def test_hoca_izni_olsa_bile_hafta_sonu_yaz_staji_baslayamaz(takvim, baslangic):
    sonuc = yaz_baslangic_kontrol(baslangic, BUTUNLEME_SON, takvim, hoca_izni=True)
    assert sonuc.basvuru_durur
    assert sonuc.kodlar() == {"hafta_sonu"}


# --- Ek kontroller -----------------------------------------------------------


def test_donem_ici_butunleme_kuralinin_disinda(takvim):
    assert donem_ici_baslangic_kontrol(date(2027, 3, 1), takvim, HAFTA_ICI).uygun
    assert donem_ici_baslangic_kontrol(date(2027, 3, 2), takvim, HAFTA_ICI).kodlar() == {"izin_gerekli"}
    assert donem_ici_baslangic_kontrol(date(2027, 3, 2), takvim, HAFTA_ICI, hoca_izni=True).uygun


# --- Başlangıç, o stajda iş günü sayılan bir gün olmalı ----------------------


@pytest.mark.parametrize("izin, uygun_gun", [(False, date(2027, 3, 15)), (True, date(2027, 3, 12))])
def test_8_mart_yarim_gun_izinle_de_reddedilir(takvim, izin, uygun_gun):
    sonuc = donem_ici_baslangic_kontrol(date(2027, 3, 8), takvim, HAFTA_ICI, hoca_izni=izin)
    assert sonuc.basvuru_durur
    assert sonuc.kodlar() == {"is_gunu_degil"}
    # İzinsiz: ilk çalışılan pazartesi. İzinli: ilk iş günü (9-11 Mart bayram).
    assert sonuc.sorunlar[0].uygun_ilk_gun == uygun_gun
    assert okunur_tarih(uygun_gun) in sonuc.sorunlar[0].mesaj


@pytest.mark.parametrize("izin", [False, True])
def test_9_mart_resmi_tatil_izinle_de_reddedilir(takvim, izin):
    # 9 Mart 2027 Ramazan Bayramı (9-11 Mart). Kural gereği izinle de kabul edilmez.
    sonuc = donem_ici_baslangic_kontrol(date(2027, 3, 9), takvim, HAFTA_ICI, hoca_izni=izin)
    assert sonuc.kodlar() == {"is_gunu_degil"}


def test_salı_izinsiz_reddedilir_izinle_gecer(takvim):
    izinsiz = donem_ici_baslangic_kontrol(date(2027, 3, 16), takvim, HAFTA_ICI)
    assert izinsiz.kodlar() == {"izin_gerekli"}
    assert izinsiz.sorunlar[0].uygun_ilk_gun == date(2027, 3, 22)
    assert donem_ici_baslangic_kontrol(date(2027, 3, 16), takvim, HAFTA_ICI, hoca_izni=True).uygun


def test_ek1a_isaretsiz_gun_izinle_de_reddedilir(takvim):
    gunler = frozenset({PAZARTESI, SALI, CARSAMBA})
    # 4 Mart perşembe işaretli değil. Sonraki uygun gün: 5 Mart cuma işaretsiz,
    # 8 Mart yarım gün, 9-10 Mart bayram, 15 Mart pazartesi.
    sonuc = donem_ici_baslangic_kontrol(date(2027, 3, 4), takvim, gunler, hoca_izni=True)
    assert sonuc.kodlar() == {"is_gunu_degil"}
    assert sonuc.sorunlar[0].uygun_ilk_gun == date(2027, 3, 15)


def test_yaz_cumartesi_calisilsa_da_cumartesi_baslanamaz(takvim):
    sonuc = yaz_baslangic_kontrol(
        date(2027, 7, 10), BUTUNLEME_SON, takvim, hoca_izni=True, sayilan_gunler=HAFTA_ICI_VE_CUMARTESI
    )
    assert sonuc.kodlar() == {"hafta_sonu"}
    assert sonuc.sorunlar[0].uygun_ilk_gun == date(2027, 7, 12)


def test_yaz_tatile_denk_gelen_izinli_gun_reddedilir(takvim):
    # 15 Temmuz 2027 perşembe resmi tatil.
    sonuc = yaz_baslangic_kontrol(date(2027, 7, 15), BUTUNLEME_SON, takvim, hoca_izni=True)
    assert sonuc.kodlar() == {"is_gunu_degil"}
    assert sonuc.sorunlar[0].uygun_ilk_gun == date(2027, 7, 16)


def test_tatili_girilmemis_yil_hesaplanmaz(takvim):
    # 14 Aralık 2027'den 20 gün 2028'e taşar; 2028 tatilleri girilmedi.
    with pytest.raises(TakvimEksikHatasi) as hata:
        bitis_hesapla(date(2027, 12, 13), takvim)
    assert hata.value.yil == 2028


def test_son_teslim_ay_sonu_tasmasi():
    assert son_teslim(date(2027, 12, 31)) == date(2028, 2, 29)
