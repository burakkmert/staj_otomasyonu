"""Tarih hesabı testleri.

Beklenen değerler docs/yol_haritası.md 12. bölümden, docs/güncel_ayarlar.md 3. bölümdeki
tablodan ve kullanıcının eklediği testlerden gelir. 23 Aralık 2026 kararlarıyla (hoca_kararlari.md):
pazartesi dışı başlangıç izin istemez, sebep ister ve başvuruyu durdurmaz; başvuru dönemi 1 Haziran -
15 Temmuz ilan edilir (sistem bir gün daha açık); özel izin yoktur; teslim süresi 30 gündür.
Bu testler veritabanı gerektirmez.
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
    basvuru_acik_mi,
    basvuru_zamani_kontrol,
    bitis_hesapla,
    donem_ici_baslangic_kontrol,
    en_erken_baslangic,
    gec_basvuru_mu,
    okunur_tarih,
    sgk_son_gun,
    son_teslim,
    yaz_baslangic_kontrol,
)

BUTUNLEME_SON = date(2027, 7, 2)
DONEM = (date(2027, 6, 1), date(2027, 7, 15))
GUZ_2027 = date(2027, 9, 27)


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


def test_9_agustos_baslangic_bitis_6_eylul(takvim):
    assert bitis_hesapla(date(2027, 8, 9), takvim) == date(2027, 9, 6)


def test_28_haziran_bütünleme_haftası_basvuru_durur(takvim):
    sonuc = yaz_baslangic_kontrol(date(2027, 6, 28), BUTUNLEME_SON, takvim)
    assert sonuc.basvuru_durur
    assert "butunleme_bitmedi" in sonuc.kodlar()
    assert "5 Temmuz 2027 Pazartesi" in sonuc.sorunlar[0].mesaj


def test_6_temmuz_sali_uyari_verir_basvuru_durmaz(takvim):
    # Önceden hoca izni kalktı: pazartesi dışı gün uyarı ve sebep ister, kararı komisyon verir.
    sonuc = yaz_baslangic_kontrol(date(2027, 7, 6), BUTUNLEME_SON, takvim)
    assert sonuc.kodlar() == {"pazartesi_degil"}
    assert not sonuc.basvuru_durur
    assert "Sebebini yazman gerekiyor" in sonuc.sorunlar[0].mesaj
    assert bitis_hesapla(date(2027, 7, 6), takvim) == date(2027, 8, 3)


def test_30_agustos_resmi_tatil_basvuru_durur(takvim):
    sonuc = yaz_baslangic_kontrol(date(2027, 8, 30), BUTUNLEME_SON, takvim)
    assert sonuc.basvuru_durur
    assert sonuc.kodlar() == {"is_gunu_degil"}
    assert sonuc.sorunlar[0].uygun_ilk_gun == date(2027, 9, 6)


def test_butunleme_2_temmuz_en_erken_5_temmuz():
    assert en_erken_baslangic(BUTUNLEME_SON) == date(2027, 7, 5)


@pytest.mark.parametrize("gun, acik", [
    (date(2027, 5, 31), False),
    (date(2027, 6, 1), True),
    (date(2027, 7, 15), True),
    (date(2027, 7, 16), True),      # ilan edilen son günden sonra bir gün daha açık
    (date(2027, 7, 17), False),     # 17 Temmuz 00:00'da kapanır
])
def test_yaz_donemi_1_haziran_15_temmuz_ek_bir_gun(gun, acik):
    assert basvuru_acik_mi(gun, *DONEM, ek_gun=1) is acik
    assert basvuru_zamani_kontrol(gun, *DONEM, ek_gun=1).uygun is acik


def test_donem_disi_gonderim_durur_ozel_izin_yok():
    sonuc = basvuru_zamani_kontrol(date(2027, 7, 17), *DONEM, ek_gun=1)
    assert sonuc.basvuru_durur
    assert sonuc.kodlar() == {"donem_kapali"}
    assert "gönderilemez" in sonuc.sorunlar[0].mesaj


def test_donem_tarihleri_girilmediyse_kapali():
    assert not basvuru_acik_mi(date(2027, 6, 1), None, None)


# --- 10 gün kuralı (54. madde) ve SGK listesi --------------------------------


@pytest.mark.parametrize("yukleme, gec", [
    (date(2027, 6, 25), False),     # 5 Temmuz'dan 10 gün önce
    (date(2027, 6, 26), True),      # 9 gün önce: geç başvuru
    (date(2027, 7, 5), True),
])
def test_ek1_en_az_10_gun_once_yuklenmeli(yukleme, gec):
    assert gec_basvuru_mu(yukleme, date(2027, 7, 5), 10) is gec


@pytest.mark.parametrize("baslangic, son", [
    (date(2027, 7, 5), date(2027, 6, 30)),      # pazartesi: önceki çarşamba
    (date(2027, 7, 6), date(2027, 6, 30)),      # salı: aynı haftanın pazartesisinden önceki çarşamba
    (date(2027, 7, 9), date(2027, 6, 30)),
    (date(2027, 7, 12), date(2027, 7, 7)),
])
def test_sgk_listesi_son_gunu_onceki_carsamba(baslangic, son):
    assert sgk_son_gun(baslangic) == son
    assert son.weekday() == CARSAMBA


# --- güncel_ayarlar 3. bölüm: aynı dönemde başvuranların tarihleri ----------


@pytest.mark.parametrize(
    "baslangic, bitis, cumartesili_bitis",
    [
        (date(2027, 7, 5), date(2027, 8, 2), date(2027, 7, 28)),
        (date(2027, 7, 12), date(2027, 8, 9), date(2027, 8, 4)),
        (date(2027, 7, 19), date(2027, 8, 13), date(2027, 8, 10)),
        (date(2027, 7, 26), date(2027, 8, 20), date(2027, 8, 17)),
        (date(2027, 8, 2), date(2027, 8, 27), date(2027, 8, 24)),
        (date(2027, 8, 9), date(2027, 9, 6), date(2027, 9, 1)),
    ],
)
def test_guncel_ayarlar_tarih_tablosu(takvim, baslangic, bitis, cumartesili_bitis):
    assert bitis_hesapla(baslangic, takvim) == bitis
    assert bitis_hesapla(baslangic, takvim, HAFTA_ICI_VE_CUMARTESI) == cumartesili_bitis


def test_yaz_staji_teslimi_guz_yariyilindan_30_gun_sonra():
    # Yaz stajında bitiş günü fark etmez; süre güz yarıyılının başladığı günden sayılır.
    assert son_teslim(GUZ_2027) == date(2027, 10, 27)
    assert son_teslim(GUZ_2027, 45) == date(2027, 11, 11)


def test_donem_ici_teslim_bitisten_30_gun_sonra():
    assert son_teslim(date(2027, 4, 20)) == date(2027, 5, 20)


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
def test_pazartesi_disi_gun_de_butunleme_bitmeden_baslayamaz(takvim, baslangic):
    sonuc = yaz_baslangic_kontrol(baslangic, BUTUNLEME_SON, takvim)
    assert sonuc.basvuru_durur
    assert "butunleme_bitmedi" in sonuc.kodlar()


@pytest.mark.parametrize("baslangic", [date(2027, 7, 10), date(2027, 7, 11)])
def test_yaz_staji_hafta_sonu_baslayamaz(takvim, baslangic):
    sonuc = yaz_baslangic_kontrol(baslangic, BUTUNLEME_SON, takvim)
    assert sonuc.basvuru_durur
    assert sonuc.kodlar() == {"hafta_sonu"}


# --- Ek kontroller -----------------------------------------------------------


def test_donem_ici_butunleme_kuralinin_disinda(takvim):
    assert donem_ici_baslangic_kontrol(date(2027, 3, 1), takvim, HAFTA_ICI).uygun
    sali = donem_ici_baslangic_kontrol(date(2027, 3, 2), takvim, HAFTA_ICI)
    assert sali.kodlar() == {"pazartesi_degil"} and not sali.basvuru_durur


# --- Başlangıç, o stajda iş günü sayılan bir gün olmalı ----------------------


def test_8_mart_yarim_gun_reddedilir_pazartesi_onerilir(takvim):
    # 8 Mart pazartesi yarım gün; seçilen gün pazartesi olduğu için öneri de ilk çalışılan pazartesi.
    sonuc = donem_ici_baslangic_kontrol(date(2027, 3, 8), takvim, HAFTA_ICI)
    assert sonuc.basvuru_durur
    assert sonuc.kodlar() == {"is_gunu_degil"}
    assert sonuc.sorunlar[0].uygun_ilk_gun == date(2027, 3, 15)
    assert okunur_tarih(date(2027, 3, 15)) in sonuc.sorunlar[0].mesaj


def test_9_mart_resmi_tatil_reddedilir_ilk_is_gunu_onerilir(takvim):
    # 9 Mart 2027 Ramazan Bayramı (9-11 Mart). Salı seçildiği için ilk iş günü (12 Mart) önerilir.
    sonuc = donem_ici_baslangic_kontrol(date(2027, 3, 9), takvim, HAFTA_ICI)
    assert sonuc.kodlar() == {"is_gunu_degil"}
    assert sonuc.sorunlar[0].uygun_ilk_gun == date(2027, 3, 12)


def test_sali_uyari_verir_durdurmaz(takvim):
    sonuc = donem_ici_baslangic_kontrol(date(2027, 3, 16), takvim, HAFTA_ICI)
    assert sonuc.kodlar() == {"pazartesi_degil"}
    assert not sonuc.basvuru_durur


def test_ek1a_isaretsiz_gun_izinle_de_reddedilir(takvim):
    gunler = frozenset({PAZARTESI, SALI, CARSAMBA})
    # 4 Mart perşembe işaretli değil. Sonraki uygun gün: 5 Mart cuma işaretsiz,
    # 8 Mart yarım gün, 9-10 Mart bayram, 15 Mart pazartesi.
    sonuc = donem_ici_baslangic_kontrol(date(2027, 3, 4), takvim, gunler)
    assert sonuc.kodlar() == {"is_gunu_degil"}
    assert sonuc.sorunlar[0].uygun_ilk_gun == date(2027, 3, 15)


def test_yaz_cumartesi_calisilsa_da_cumartesi_baslanamaz(takvim):
    sonuc = yaz_baslangic_kontrol(
        date(2027, 7, 10), BUTUNLEME_SON, takvim, sayilan_gunler=HAFTA_ICI_VE_CUMARTESI
    )
    assert sonuc.kodlar() == {"hafta_sonu"}
    assert sonuc.sorunlar[0].uygun_ilk_gun == date(2027, 7, 12)


def test_yaz_tatile_denk_gelen_gun_reddedilir(takvim):
    # 15 Temmuz 2027 perşembe resmi tatil.
    sonuc = yaz_baslangic_kontrol(date(2027, 7, 15), BUTUNLEME_SON, takvim)
    assert sonuc.kodlar() == {"is_gunu_degil"}
    assert sonuc.sorunlar[0].uygun_ilk_gun == date(2027, 7, 16)


def test_tatili_girilmemis_yil_hesaplanmaz(takvim):
    # 14 Aralık 2027'den 20 gün 2028'e taşar; 2028 tatilleri girilmedi.
    with pytest.raises(TakvimEksikHatasi) as hata:
        bitis_hesapla(date(2027, 12, 13), takvim)
    assert hata.value.yil == 2028
