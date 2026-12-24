"""Başvurunun kontrolleri (docs/güncel_ayarlar.md 13. bölüm; şimdilik EK-1, EK-2 ve EK-3).

Kontroller geçerli değerler üzerinden çalışır (app.gecerli): öğrencinin düzeltmesi varsa o,
yoksa okunan değer. Her madde dört sonuçtan birini verir:

- gecti
- ogrenci_duzeltmeli: gönderimi engeller; öğrenci yeni belge yükler ya da
  "yanlış okunmuş" deyip doğrusunu yazar
- hocaya_duser: gönderimi engellemez; komisyon bakar. İki türlüdür:
  - rutin: her başvuruda bakılan (10: işyerinin alanı; 20: güz takvimi yoksa; 31: net asgari
    ücret girilmemişse). Tek başına "dikkat" işareti sayılmaz.
  - dikkat: bu başvuruya özgü (net olmayan kaşe, yurt dışı, katkı kutusu boş...). Başvuru
    hocaya dikkat işaretiyle gider; öğrencinin düzelttiği bilgiler de öyle.
- durur: gönderimi engeller; sabit kurallar ve başvuru dönemi düzeltmeyle aşılamaz

Sorun çıkınca sonucun ne olacağını maddenin "sorun olursa" ayarı belirler (panelden değişir).
Kapalı madde çalışmaz. Değeri belirsiz (sarı) olan alana bağlı madde, öğrenci alanı EK-3'te
yazana kadar çalışmaz. Net okunamayan zorunlu alan EK-3'te yoksa öğrenci onu sarı görmez; o zaman
başvuru hocaya dikkat işaretiyle gider (_net_okunamayan). Bu modül veritabanına yazmaz; yalnızca
sonuçları hesaplar.
"""

import re
from dataclasses import dataclass, field
from datetime import date

from app.dogrulama import iban_gecerli, tc_gecerli, vergi_no_gecerli
from app.ek1_bicim import (
    ad_soyad_gecerli,
    cep_telefonu_mu,
    dahili_mi,
    eh_coz,
    eposta_gecerli,
    numaralar,
    ogrenci_no_sorunu,
    tarih_bicimi_coz,
    telefon_gecerli,
    yetkili_adi_gecerli,
)
from app.gecerli import BELIRSIZ, BOS, DOLU, FARKLI, UYUM_BELIRSIZ, GecerliBelge
from app.sifreleme import gizle
from app.kontrol_listesi import DURUR, HOCAYA, MESAJ, SORU
from app.metin import ayni_metin, bolum_ayni, sade, tr_kucuk
from app.okuma_denemesi.karsilastirma import tarih_coz, tutar_coz
from app.tarih import (
    GUN_ADLARI,
    HAFTA_ICI,
    HAFTA_ICI_VE_CUMARTESI,
    Takvim,
    TakvimEksikHatasi,
    basvuru_acik_mi,
    bitis_hesapla,
    gec_basvuru_mu,
    okunur_tarih,
    yaz_baslangic_kontrol,
)

GECTI, OGRENCI, HOCA, DUR = "gecti", "ogrenci_duzeltmeli", "hocaya_duser", "durur"
_AGIRLIK = {GECTI: 0, HOCA: 1, OGRENCI: 2, DUR: 3}
ENGELLEYEN = {OGRENCI, DUR}

# Öğrencinin anlayacağı alan adları
ETIKETLER = {
    "dokuman_no": "Doküman no", "revizyon_no": "Revizyon no", "revizyon_tarihi": "Revizyon tarihi",
    "ilk_yayin_tarihi": "İlk yayın tarihi", "sayfa_no": "Sayfa no", "uyruk": "Uyruk",
    "tc_kimlik_no": "T.C. kimlik no", "ad_soyad": "Ad soyad", "dogum_tarihi": "Doğum tarihi",
    "ogrenci_no": "Öğrenci numarası", "onceki_stajlar": "Daha önce kabul edilen stajlar",
    "eposta": "E-posta", "telefon": "Telefon", "bolum": "Bölüm", "isyeri_adi": "İşyeri adı",
    "faaliyet_alani": "Faaliyet alanı", "isyeri_telefon": "İşyeri telefonu", "faks": "Faks",
    "isyeri_eposta": "İşyeri e-postası", "calisan_sayisi": "Çalışan sayısı",
    "muhendis_sayisi_alani": "Mühendis sayısı ve alanı", "yurt_disi": "Yurt dışı stajı mı",
    "staj_baslama": "Staj başlama tarihi", "staj_bitis": "Staj bitiş tarihi",
    "staj_turu_gun_sayisi": "Staj türü ve gün sayısı", "staj_adi": "Stajın adı",
    "gun_sayisi": "Gün sayısı", "cumartesi": "Cumartesi çalışılıyor mu",
    "ucret_aliyor_mu": "Ücret alıyor mu", "yetkili_ad": "Yetkilinin adı soyadı",
    "yetkili_unvan": "Yetkilinin unvanı", "yetkili_eposta": "Yetkilinin e-postası",
    "yetkili_telefon": "Yetkilinin telefonu", "ogrenci_onay_tarihi": "Öğrenci onay tarihi",
    "vergi_no": "Vergi numarası", "sgk_no": "SGK numarası", "vergi_dairesi": "Vergi dairesi",
    "firma_adi": "Firma adı", "firma_telefon": "Firma telefonu", "firma_faks": "Firma faksı",
    "firma_adresi": "Firma adresi", "banka_sube": "Banka ve şube", "iban": "IBAN",
    "ucret": "Ücret",
    "isyeri_imzasi": "İşyeri yetkilisinin imzası", "isyeri_kasesi": "İşyeri kaşesi",
    "ogrenci_imzasi": "Öğrencinin imzası", "komisyon_onayi": "Komisyon onayı",
    "ucret_talebi_ogrenci_imzasi": "Ücret talebi satırında öğrencinin imzası",
    "katki_talebi_firma_imza_kase": "Devlet katkısı satırında firma kaşesi ve imzası",
    "alt_ogrenci_imzasi": "Sayfa altında öğrencinin imzası",
    "alt_firma_imza_kase": "Sayfa altında firma kaşesi ve imzası",
    # Sicil fişi (app.staj_sonu)
    "isletme_adi": "İşletme adı", "not_devam": "Devam durumu", "not_sorumluluk": "Sorumluluk duygusu",
    "not_vaktinde": "İşi vaktinde ve tam yapma", "not_grup": "Grup çalışmasına yatkınlık",
    "not_gelistirme": "Kendisini geliştirme isteği", "amir_ad": "Amirin adı soyadı", "amir_unvan": "Amirin unvanı",
    "amir_imzasi": "Amirin imzası", "amir_kasesi": "Amirin kaşesi", "fotograf": "Fotoğraf",
    "ogrenci_isleri_muhru": "Öğrenci işleri mührü",
}

# Boş kalabilen alanlar (güncel_ayarlar 7. bölüm). Komisyon bölümü işaret olduğu için burada yok.
# Önceki staj: ikinci stajda 9 numaralı madde sorar. Uyruk: yalnızca TC 99 ile başlıyorsa gerekir (46).
EK1_BOS_KALABILIR = {"faks", "onceki_stajlar", "uyruk"}
EK2_BOS_KALABILIR = {"firma_faks"}
EK2_KATKI_YOKSA_BOS_KALABILIR = {"banka_sube", "iban"}
UST_BILGI = {"dokuman_no", "ilk_yayin_tarihi", "revizyon_no", "revizyon_tarihi", "sayfa_no"}
# Kaşe istisnası: bu alanların boşluğuna 4 değil, 48 ve 49 numaralı maddeler bakar.
# (Mühendis sayısı ve alanının boşluğuna da 4 değil, 51 bakar.)
KASE_ISTISNASI = {
    48: {"isyeri_telefon": "firma_bolumu", "yetkili_telefon": "yetkili_bolumu"},
    49: {"isyeri_eposta": "firma_bolumu", "yetkili_eposta": "yetkili_bolumu"},
}
# Net okunamayan zorunlu alanı hocaya düşüren madde. Burada olmayan alanlara EK-1'de 4, EK-2'de 28
# bakar. Sıradaki ilk açık madde geçerlidir; hepsi kapalıysa yine 4.
NET_OKUNAMAYAN_MADDESI = {
    "ucret_aliyor_mu": (26,),
    "muhendis_sayisi_alani": (51, 11),
    "ogrenci_onay_tarihi": (25,),
}
# İmza ve kaşe incelemesinde "yapıştırılmış" sayılan model cevapları
YAPISTIRILMIS_ISARETLERI = {
    ("islak", "hayir"): "ıslak değil",
    ("duz_zemin", "var"): "çevresinde düz renkli bir zemin var",
    ("keskin_kenar", "evet"): "kenarları keskin ya da çözünürlüğü belgeden farklı",
}

YENI_BELGE_YA_DA_DUZELT = (
    " Formu düzeltip yeniden yükleyin; formunuzda doğru yazıyorsa \"yanlış okunmuş\" deyip doğrusunu yazın."
)
# Yeni akışta (formlar sistemde doldurulur) aynı sorunun çözümü: bilgiyi sistemde düzeltip formu yeniden indirmek
FORMU_SISTEMDE_DUZELT = (
    " Bilgiyi Formlar ekranında düzeltin, formu yeniden indirip imzalatarak yükleyin."
)
YANLIS_OKUNMUS = "Formumda doğru yazıyor, yanlış okunmuş"
# Belge başka bir öğrencinin formu mu: bu iki alan birden tutmuyorsa (58. madde)
KIMLIK_ALANLARI = ("ad_soyad", "ogrenci_no")


def etiket(anahtar: str) -> str:
    return ETIKETLER.get(anahtar, anahtar)


@dataclass
class Bulgu:
    tip: str                      # "sorun" (maddenin ayarına göre) ya da "hocaya"
    mesaj: str
    alanlar: list[dict] = field(default_factory=list)
    duzeltilebilir: bool = True
    rutin: bool = False           # hocaya düşen bulgu her başvuruda bakılan türden mi


@dataclass
class MaddeSonucu:
    no: int
    sonuc: str
    mesaj: str | None
    alanlar: list[dict]
    duzeltilebilir: bool
    dikkat: bool = False          # hocaya düşen bulgulardan en az biri rutin değil


@dataclass
class Baglam:
    """Kontrollerin ihtiyaç duyduğu her şey. Veritabanından bir kez okunur."""

    kacinci_staj: int
    baslangic: date
    bitis: date
    cumartesi: bool
    hesap_ad: str | None
    hesap_no: str | None
    ek1: GecerliBelge | None
    ek2: GecerliBelge | None
    takvim: Takvim
    butunleme_son_gun: date | None
    guz_baslangic: date | None
    bugun: date
    acilis: date | None
    kapanis: date | None
    onceden_gonderildi: bool = False
    # Öğrencinin pazartesi dışı başlangıç için yazdığı sebep (15. madde; komisyon görür)
    baslangic_sebebi: str | None = None
    # İlan edilen son günden sonra sistemin açık kaldığı gün sayısı (18. madde)
    basvuru_ek_gun: int = 0
    cakisan_basvurular: list[tuple[date, date]] = field(default_factory=list)
    gun_sayisi: int = 20
    form_surumleri: dict = field(default_factory=dict)
    ek2_istenir_mi: bool = True
    net_asgari_ucret: float | None = None
    ucret_alt_sinir_yuzde: float = 30
    onay_kutusu_acik: bool = True
    gecerli_onay: bool = False
    teslim_en_az_gun: int = 10
    # Kapalı şart (vlog, EK-2 ...) yüzünden duran kontroller
    sartla_duran: frozenset[int] = frozenset()
    # PDF incelemesi, belge türüne göre: ayrı eklenmiş resim sayısı ve başka öğrencide de bulunanlar
    pdf_resimleri: dict[str, int] = field(default_factory=dict)
    tekrar_eden_resimler: dict[str, int] = field(default_factory=dict)
    # Bu başvurunun EK-3'ünde görünen alanlar: (belge, alan). Net okunamazlarsa orada sarı gelirler.
    ek3_alanlari: frozenset[tuple[str, str]] = frozenset()


class Kontrolcu:
    def __init__(self, b: Baglam, maddeler: dict, gonderim: bool = False):
        """maddeler: {no: KontrolMaddesi}; gonderim: True ise 33 numaralı madde de çalışır."""
        self.b = b
        self.maddeler = maddeler
        self.gonderim = gonderim
        self.bulgular: dict[int, list[Bulgu]] = {}
        self.calisan: set[int] = set()

    # --- yardımcılar ---------------------------------------------------------

    def _acik(self, no: int) -> bool:
        m = self.maddeler.get(no)
        if m is None or (not m.sabit and no in self.b.sartla_duran):
            return False
        return m.acik or m.sabit

    def _kapali(self, no: int) -> bool:
        return not self._acik(no)

    def _calisti(self, no: int) -> None:
        self.calisan.add(no)

    def _sorun(self, no: int, mesaj: str, alanlar=(), duzeltilebilir: bool = True) -> None:
        if any(gb is not None and gb.dogrulama for gb in (self.b.ek1, self.b.ek2)):
            mesaj = mesaj.replace(YENI_BELGE_YA_DA_DUZELT, FORMU_SISTEMDE_DUZELT)
        self._calisti(no)
        self.bulgular.setdefault(no, []).append(Bulgu("sorun", mesaj, list(alanlar), duzeltilebilir))

    def _hocaya(self, no: int, mesaj: str, alanlar=(), rutin: bool = False) -> None:
        self._calisti(no)
        self.bulgular.setdefault(no, []).append(Bulgu("hocaya", mesaj, list(alanlar), rutin=rutin))

    @staticmethod
    def _ref(belge: str, *anahtarlar: str) -> list[dict]:
        return [{"belge": belge, "alan": a} for a in anahtarlar]

    def sonuclar(self) -> list[MaddeSonucu]:
        cikti = []
        for no in sorted(self.calisan):
            madde = self.maddeler[no]
            varsayilan = {MESAJ: OGRENCI, SORU: OGRENCI, HOCAYA: HOCA, DURUR: DUR}[madde.sorun_olursa]
            if madde.sabit:
                varsayilan = DUR
            bulgular = self.bulgular.get(no, [])
            if not bulgular:
                cikti.append(MaddeSonucu(no, GECTI, None, [], True))
                continue
            sonuc = GECTI
            for b in bulgular:
                tip = HOCA if b.tip == "hocaya" else varsayilan
                if _AGIRLIK[tip] > _AGIRLIK[sonuc]:
                    sonuc = tip
            cikti.append(MaddeSonucu(
                no, sonuc, " ".join(b.mesaj for b in bulgular),
                [a for b in bulgular for a in b.alanlar],
                all(b.duzeltilebilir for b in bulgular),
                dikkat=sonuc == HOCA and any(b.tip == "hocaya" and not b.rutin for b in bulgular),
            ))
        return cikti

    # --- çalıştırma ----------------------------------------------------------

    def calistir(self) -> list[MaddeSonucu]:
        b = self.b
        adimlar = [
            (1, self.k1_2_form_surumu), (3, self.k3_okunuyor), (15, self.k15_pazartesi),
            (18, self.k18_donem), (19, self.k19_butunleme), (23, self.k23_cakisma),
        ]
        if b.ek1 and b.ek1.kullanilabilir:
            adimlar += [
                (4, self.k4_ek1_bos), (5, self.k5_tc), (6, self.k6_hesap), (7, self.k7_dogum),
                (8, self.k8_iletisim), (9, self.k9_onceki), (10, self.k10_alan), (11, self.k11_muhendis),
                (12, self.k12_muhendis_alani), (13, self.k13_yurt_disi), (14, self.k14_tarihler),
                (16, self.k16_gun_sayisi), (17, self.k17_bitis), (20, self.k20_guz),
                (24, self.k24_isyeri_imza), (25, self.k25_ogrenci_imza), (26, self.k26_ucret),
                (27, self.k27_ek2_var),
            ]
            if b.ek1.tur == "EK-1":
                adimlar += [
                    (44, self.k44_ogrenci_no), (45, self.k45_ad_soyad), (46, self.k46_uyruk),
                    (47, self.k47_cep), (48, self.k48_telefonlar), (49, self.k49_epostalar),
                    (50, self.k50_calisan), (51, self.k51_muhendis), (52, self.k52_eh),
                    (53, self.k53_yetkili), (54, self.k54_onay_tarihi), (55, self.k55_gun_sayisi),
                ]
        if b.ek2 and b.ek2.kullanilabilir and self._ucretli() is not False:
            adimlar += [
                (28, self.k28_ek2_bos), (29, self.k29_ek2_imza), (30, self.k30_ek2_ek1),
                (31, self.k31_ucret), (32, self.k32_iban_vergi),
            ]
        # Yeni akış: yüklenen belge sistemde girilen bilgilerle doğrulanır (58, 56, 57)
        if any(gb is not None and gb.dogrulama for gb in (b.ek1, b.ek2)):
            adimlar += [(58, self.k58_guncel_form), (56, self.k56_bilgiler_tutuyor), (57, self.k57_elle_degisiklik)]
        if self.gonderim:
            adimlar.append((33, self.k33_onay))
        for no, islev in adimlar:
            if no == 1 or self._acik(no):
                islev()
        return self.sonuclar()

    def _ucretli(self) -> bool | None:
        if not (self.b.ek1 and self.b.ek1.kullanilabilir):
            return None
        return eh_coz(self.b.ek1.deger("ucret_aliyor_mu"))

    # --- 1, 2: form sürümü --------------------------------------------------------

    def k1_2_form_surumu(self) -> None:
        for gb in (self.b.ek1, self.b.ek2):
            if not (gb and gb.kullanilabilir):
                continue
            beklenen = self.b.form_surumleri.get(gb.tur, {})
            dokuman = gb.deger("dokuman_no")
            if gb.durum("dokuman_no") == BELIRSIZ or not dokuman:
                continue
            bilinen = {sade(v["dokuman_no"]): tur for tur, v in self.b.form_surumleri.items()}
            tur = bilinen.get(sade(dokuman))
            if tur == gb.tur:
                if self._acik(2) and gb.tur in ("EK-1", "EK-1A"):
                    self._calisti(2)
                if not self._acik(1):
                    continue
                self._calisti(1)
                if gb.tur == "EK-1":
                    self._ek1_baslik_kutusu(gb)
                    continue
                rev, rev_tarih = gb.deger("revizyon_no"), gb.deger("revizyon_tarihi")
                eski = []
                if rev and gb.durum("revizyon_no") == DOLU and _rakam(rev) != _rakam(beklenen.get("revizyon_no")):
                    eski.append("revizyon_no")
                if rev_tarih and tarih_coz(rev_tarih) != tarih_coz(beklenen.get("revizyon_tarihi")):
                    eski.append("revizyon_tarihi")
                if eski:
                    tarih = tarih_coz(beklenen.get("revizyon_tarihi"))
                    self._sorun(1, (
                        f"{gb.tur} formunun eski sürümü kullanılmış. Güncel sürüm: {beklenen['dokuman_no']}, "
                        f"Rev. {beklenen['revizyon_no']}, {tarih.strftime('%d.%m.%Y') if tarih else ''}. "
                        "Güncel formu indirip doldurun ve yeniden yükleyin."
                    ), self._ref(gb.tur, *eski))
            elif tur is not None and gb.tur in ("EK-1", "EK-1A"):
                if self._acik(2):
                    self._sorun(2, (
                        f"Yüklediğiniz belge {tur} formu. Yaz stajında {gb.tur} yüklemelisiniz."
                    ), self._ref(gb.tur, "dokuman_no"))
            elif self._acik(1):
                ne = f"{tur} formu" if tur else f"tanınmayan bir form ({dokuman})"
                self._sorun(1, (
                    f"{gb.tur} yerine {ne} yüklenmiş. Güncel {gb.tur} formunu ({beklenen.get('dokuman_no')}) "
                    "doldurup yükleyin."
                ), self._ref(gb.tur, "dokuman_no"))

    def _ek1_baslik_kutusu(self, gb: GecerliBelge) -> None:
        """EK-1'de karar modelindir (denetim kuralları madde 25, "Modelle karar"); okunan beş alan
        mesaja yazılır, hoca görür."""
        okunan = ", ".join(
            f"{etiket(a)}: {gb.alanlar[a].okunan or 'boş'}"
            for a in ("dokuman_no", "ilk_yayin_tarihi", "revizyon_tarihi", "revizyon_no", "sayfa_no")
            if a in gb.alanlar
        )
        karar = gb.degerlendirmeler.get("baslik_kutusu_gecerli")
        if karar == "hayir":
            self._sorun(1, (
                f"EK-1'in başlık kutusu formun geçerli sürümlerinden birine uymuyor ({okunan}). Bölümün "
                "sitesindeki güncel EK-1 formunu indirip doldurun ve yeniden yükleyin."
            ), self._ref("EK-1", "revizyon_no", "revizyon_tarihi"), duzeltilebilir=False)
        elif karar != "evet":
            self._hocaya(1, f"EK-1'in başlık kutusu net değerlendirilemedi ({okunan}); komisyon bakar.",
                         self._ref("EK-1", "revizyon_no", "revizyon_tarihi"))

    # --- 3: belge okunuyor --------------------------------------------------------

    def k3_okunuyor(self) -> None:
        for gb in (self.b.ek1, self.b.ek2):
            if gb is None or gb.okunuyor is None and gb.okuma_durumu != "hata":
                continue
            self._calisti(3)
            if gb.okuma_durumu == "hata":
                self._sorun(3, f"{gb.tur} okunurken bir hata oldu. Belgeyi yeniden yükleyin.",
                            self._ref(gb.tur), duzeltilebilir=False)
            elif gb.okunuyor is False:
                self._sorun(3, (
                    f"{gb.tur} okunamadı. Belgenin tamamının göründüğü, net ve düz bir tarama "
                    "ya da PDF yükleyin."
                ), self._ref(gb.tur), duzeltilebilir=False)

    # --- EK-1 alanları ------------------------------------------------------------

    def _bos_alanlar(self, gb: GecerliBelge, haric: set[str]) -> list[str]:
        return [
            a.anahtar for a in gb.alanlar.values()
            if a.durum == BOS and a.anahtar not in haric and a.anahtar not in UST_BILGI
            and a.anahtar not in ("staj_adi", "gun_sayisi")
        ]

    def _net_okunamayan(self, no: int, gb: GecerliBelge, haric: set[str]) -> None:
        """EK-3'te olmayan zorunlu alan net okunamadıysa öğrenci onu sarı görmez; komisyon bakar.

        "no" maddesine düşen alanlar tek mesajda, adlarıyla yazılır."""
        alanlar = []
        for a in gb.alanlar.values():
            if a.durum != BELIRSIZ or a.anahtar in haric or a.anahtar in UST_BILGI:
                continue
            if (gb.tur, a.anahtar) in self.b.ek3_alanlari:
                continue
            if gb.tur == "EK-1" and a.anahtar == "staj_turu_gun_sayisi":
                continue            # EK-3'te iki parçası var: stajın adı ve gün sayısı
            genel = 28 if gb.tur == "EK-2" else 4
            ozel = NET_OKUNAMAYAN_MADDESI.get(a.anahtar, ()) if genel == 4 else ()
            if no == next((m for m in ozel if self._acik(m)), genel):
                alanlar.append(a.anahtar)
        if alanlar:
            self._hocaya(no, f"{gb.tur}'de net okunamadı: " + ", ".join(etiket(a) for a in alanlar) + "; komisyon bakar.",
                         self._ref(gb.tur, *alanlar))

    def k4_ek1_bos(self) -> None:
        self._calisti(4)
        self._net_okunamayan(4, self.b.ek1, EK1_BOS_KALABILIR)
        haric = set(EK1_BOS_KALABILIR)
        for no, alanlar in KASE_ISTISNASI.items():
            if self._acik(no):
                haric |= set(alanlar)
        if self._acik(51) or (self._acik(11) and self._muhendis_yok()):
            haric.add("muhendis_sayisi_alani")      # boşluğa 51, "yok" yazılmasına 11 bakar
        boslar = self._bos_alanlar(self.b.ek1, haric)
        if boslar:
            self._sorun(4, (
                "EK-1'de şu alanlar boş: " + ", ".join(etiket(a) for a in boslar) + "."
                + YENI_BELGE_YA_DA_DUZELT
            ), self._ref("EK-1", *boslar))

    def k5_tc(self) -> None:
        tc = self.b.ek1.deger("tc_kimlik_no")
        if not tc:
            return
        self._calisti(5)
        if not tc_gecerli(tc):
            self._sorun(5, "EK-1'deki T.C. kimlik numarası geçerli değil." + YENI_BELGE_YA_DA_DUZELT,
                        self._ref("EK-1", "tc_kimlik_no"))

    def k6_hesap(self) -> None:
        ek1 = self.b.ek1
        ad, no = ek1.deger("ad_soyad"), ek1.deger("ogrenci_no")
        if not ad and not no:
            return
        self._calisti(6)
        if ad and not ayni_metin(ad, self.b.hesap_ad):
            self._sorun(6, (
                f"EK-1'deki ad soyad ({ad}) hesabınızdaki adla ({self.b.hesap_ad}) aynı değil."
                + YENI_BELGE_YA_DA_DUZELT + " Hesabınızdaki ad yanlışsa komisyon başkanına başvurun."
            ), self._ref("EK-1", "ad_soyad"))
        if no and _rakam(no) != _rakam(self.b.hesap_no):
            self._sorun(6, (
                f"EK-1'deki öğrenci numarası ({no}) hesabınızdaki numarayla ({self.b.hesap_no}) aynı değil."
                + YENI_BELGE_YA_DA_DUZELT
            ), self._ref("EK-1", "ogrenci_no"))

    def k7_dogum(self) -> None:
        deger = self.b.ek1.deger("dogum_tarihi")
        if not deger:
            return
        self._calisti(7)
        gun = tarih_coz(deger)
        if gun is None or not (date(1900, 1, 1) < gun < self.b.bugun):
            self._sorun(7, f"EK-1'deki doğum tarihi ({deger}) geçerli bir tarih değil." + YENI_BELGE_YA_DA_DUZELT,
                        self._ref("EK-1", "dogum_tarihi"))

    def k8_iletisim(self) -> None:
        """Öğrenci e-postası ve faks; diğer numara ve adreslere, açıksalar 47, 48 ve 49 bakar."""
        ek1 = self.b.ek1
        hatali = []
        telefonlar = ["faks"] + (["telefon"] if self._kapali(47) else []) + (
            ["isyeri_telefon", "yetkili_telefon"] if self._kapali(48) else [])
        epostalar = ["eposta"] + (["isyeri_eposta", "yetkili_eposta"] if self._kapali(49) else [])
        for anahtar in telefonlar:
            if ek1.deger(anahtar):
                self._calisti(8)
                if not any(telefon_gecerli(n) for n in numaralar(ek1.deger(anahtar))):
                    hatali.append(anahtar)
        for anahtar in epostalar:
            if ek1.deger(anahtar):
                self._calisti(8)
                if not eposta_gecerli(ek1.deger(anahtar)):
                    hatali.append(anahtar)
        if hatali:
            self._sorun(8, (
                "EK-1'de biçimi yanlış: " + ", ".join(etiket(a) for a in hatali) + "." + YENI_BELGE_YA_DA_DUZELT
            ), self._ref("EK-1", *hatali))

    def k9_onceki(self) -> None:
        ek1 = self.b.ek1
        if ek1.durum("onceki_stajlar") == BELIRSIZ:
            if self.b.kacinci_staj >= 2:            # ikinci stajda zorunlu
                self._hocaya(9, f"EK-1'de net okunamadı: {etiket('onceki_stajlar')}; komisyon bakar.",
                             self._ref("EK-1", "onceki_stajlar"))
            return
        self._calisti(9)
        if self.b.kacinci_staj >= 2 and not ek1.deger("onceki_stajlar"):
            self._sorun(9, (
                "Bu sizin ikinci stajınız. EK-1'de daha önce kabul edilen stajınızın gün sayısı ve türü "
                "yazılmalı." + YENI_BELGE_YA_DA_DUZELT
            ), self._ref("EK-1", "onceki_stajlar"))

    def k10_alan(self) -> None:
        alan = self.b.ek1.deger("faaliyet_alani")
        if alan:
            self._hocaya(10, f"İşyerinin faaliyet alanına ({alan}) komisyon bakar.", self._ref("EK-1", "faaliyet_alani"),
                         rutin=True)

    def _muhendis_yazisi(self) -> str | None:
        alan = self.b.ek1.alanlar.get("muhendis_sayisi_alani")
        if alan is None:
            return None
        if not alan.deger and alan.durum == BOS and not alan.duzeltildi and sade(alan.okunan or "") == "yok":
            return alan.okunan           # "yok" boş sayılır, ama mühendis olmadığını da söyler
        return alan.deger

    def _muhendis_yok(self) -> bool:
        """Alanda mühendis olmadığı yazıyor mu: "0", "yok", "hayır"."""
        deger = self._muhendis_yazisi()
        if not deger:
            return False
        sayi = re.search(r"\d+", deger)
        return int(sayi.group()) == 0 if sayi else sade(deger) in ("yok", "hayır", "hayir")

    def k11_muhendis(self) -> None:
        self._net_okunamayan(11, self.b.ek1, EK1_BOS_KALABILIR)
        deger = self._muhendis_yazisi()
        if not deger:
            return
        self._calisti(11)
        if self._muhendis_yok():
            self._sorun(11, "İşyerinde mühendis yok. Staj yapılacak yerde en az bir bilgisayar ya da "
                            "yazılım mühendisi bulunmalı.", self._ref("EK-1", "muhendis_sayisi_alani"))
        elif not re.search(r"\d", deger):
            self._hocaya(11, f"Mühendis sayısı anlaşılamadı ({deger}); komisyon bakar.",
                         self._ref("EK-1", "muhendis_sayisi_alani"))

    def k12_muhendis_alani(self) -> None:
        deger = self.b.ek1.deger("muhendis_sayisi_alani")
        if not deger or not re.search(r"[1-9]", deger):
            return
        self._calisti(12)
        metin = sade(deger)
        if not any(k in metin for k in ("bilgisayar", "yazılım", "yazilim")):
            self._hocaya(12, f"Mühendisin alanı ({deger}) bilgisayar ya da yazılım değil; komisyon karar verir.",
                         self._ref("EK-1", "muhendis_sayisi_alani"))

    def k13_yurt_disi(self) -> None:
        deger = self.b.ek1.deger("yurt_disi")
        if not deger:
            return
        self._calisti(13)
        cevap = eh_coz(deger)
        if cevap is True:
            self._hocaya(13, "Yurt dışı stajı: SGK adımı atlanır, başvuruya komisyon bakar.", self._ref("EK-1", "yurt_disi"))
        elif cevap is None and self._kapali(52):      # açıksa biçime 52 bakar
            self._sorun(13, "EK-1'de yurt dışı sorusunun cevabı E ya da H olmalı." + YENI_BELGE_YA_DA_DUZELT,
                        self._ref("EK-1", "yurt_disi"))

    def _form_tarihleri(self) -> tuple[date | None, date | None]:
        ek1 = self.b.ek1
        return tarih_coz(ek1.deger("staj_baslama") or ""), tarih_coz(ek1.deger("staj_bitis") or "")

    def _form_cumartesi(self) -> bool | None:
        return eh_coz(self.b.ek1.deger("cumartesi"))

    def k14_tarihler(self) -> None:
        ek1 = self.b.ek1
        if BELIRSIZ in (ek1.durum("staj_baslama"), ek1.durum("staj_bitis")):
            return
        bas, bit = self._form_tarihleri()
        if not ek1.deger("staj_baslama") or not ek1.deger("staj_bitis"):
            return      # boşsa 4 numaralı madde söyler
        self._calisti(14)
        if bas is None or bit is None:
            self._sorun(14, "EK-1'deki staj tarihleri geçerli bir tarih değil." + YENI_BELGE_YA_DA_DUZELT,
                        self._ref("EK-1", "staj_baslama", "staj_bitis"))
            return
        if bit <= bas:
            self._sorun(14, "EK-1'de bitiş tarihi başlama tarihinden önce." + YENI_BELGE_YA_DA_DUZELT,
                        self._ref("EK-1", "staj_baslama", "staj_bitis"))
        if bas != self.b.baslangic:
            self._sorun(14, (
                f"EK-1'deki başlama tarihi ({okunur_tarih(bas)}) seçtiğiniz başlangıç gününden "
                f"({okunur_tarih(self.b.baslangic)}) farklı. Formu düzeltin ya da staj günlerini değiştirin."
            ), self._ref("EK-1", "staj_baslama"))
        cumartesi = self._form_cumartesi()
        if ek1.durum("cumartesi") == DOLU and cumartesi is not None and cumartesi != self.b.cumartesi:
            secim = "çalışılıyor" if self.b.cumartesi else "çalışılmıyor"
            self._sorun(14, (
                f"EK-1'deki cumartesi cevabı, staj günlerinde seçtiğinizle (cumartesi {secim}) aynı değil. "
                "Formu düzeltin ya da staj günlerini değiştirin."
            ), self._ref("EK-1", "cumartesi"))

    def k15_pazartesi(self) -> None:
        if self.b.butunleme_son_gun is None:
            return
        self._calisti(15)
        sayilan = HAFTA_ICI_VE_CUMARTESI if self.b.cumartesi else HAFTA_ICI
        try:
            sonuc = yaz_baslangic_kontrol(self.b.baslangic, self.b.butunleme_son_gun, self.b.takvim, sayilan)
        except TakvimEksikHatasi as e:
            self._sorun(15, str(e), duzeltilebilir=False)
            return
        for s in sonuc.sorunlar:
            if s.kod == "butunleme_bitmedi":
                continue          # 19 numaralı madde
            if s.kod != "pazartesi_degil":
                self._sorun(15, s.mesaj, duzeltilebilir=False)
                continue
            # Pazartesi dışı başlangıç: önceden izin yok; öğrenci sebep yazar, kararı komisyon verir.
            sebep = (self.b.baslangic_sebebi or "").strip()
            gun = GUN_ADLARI[self.b.baslangic.weekday()].lower()
            if not sebep:
                self._sorun(15, f"Staj {gun} başlıyor, pazartesi değil. Staj günleri ekranında sebebini yazın.",
                            duzeltilebilir=False)
            else:
                self._hocaya(15, f"Staj {gun} başlıyor, pazartesi değil. Öğrencinin yazdığı sebep: {sebep}")

    def k16_gun_sayisi(self) -> None:
        ek1 = self.b.ek1
        if ek1.tur == "EK-1" and self._acik(55):
            return              # EK-1'de aynı alana 55 bakar
        if ek1.durum("gun_sayisi") == BELIRSIZ or not ek1.deger("staj_turu_gun_sayisi") and not ek1.alanlar["gun_sayisi"].duzeltildi:
            return
        self._calisti(16)
        gun = _tamsayi(ek1.deger("gun_sayisi"))
        if gun != self.b.gun_sayisi:
            yazan = ek1.deger("gun_sayisi") or "yazılmamış"
            self._sorun(16, (
                f"EK-1'de gün sayısı {self.b.gun_sayisi} iş günü olmalı (formda: {yazan})." + YENI_BELGE_YA_DA_DUZELT
            ), self._ref("EK-1", "gun_sayisi"))

    def k17_bitis(self) -> None:
        ek1 = self.b.ek1
        if BELIRSIZ in (ek1.durum("staj_baslama"), ek1.durum("staj_bitis"), ek1.durum("cumartesi")):
            return
        bas, bit = self._form_tarihleri()
        cumartesi = self._form_cumartesi()
        if bas is None or bit is None or cumartesi is None:
            return
        self._calisti(17)
        try:
            dogru = bitis_hesapla(bas, self.b.takvim, HAFTA_ICI_VE_CUMARTESI if cumartesi else HAFTA_ICI,
                                  self.b.gun_sayisi)
        except TakvimEksikHatasi as e:
            self._sorun(17, str(e), duzeltilebilir=False)
            return
        if bit != dogru:
            self._sorun(17, (
                f"EK-1'deki bitiş tarihi ({okunur_tarih(bit)}) tutmuyor. {okunur_tarih(bas)} başlangıçla "
                f"{self.b.gun_sayisi} iş günü {okunur_tarih(dogru)} günü biter (resmi tatiller ve "
                "yarım günler sayılmaz)." + YENI_BELGE_YA_DA_DUZELT
            ), self._ref("EK-1", "staj_bitis"))

    def k18_donem(self) -> None:
        b = self.b
        if b.acilis is None or b.kapanis is None:
            return
        self._calisti(18)
        if b.onceden_gonderildi or basvuru_acik_mi(b.bugun, b.acilis, b.kapanis, b.basvuru_ek_gun):
            return
        donem = f"{okunur_tarih(b.acilis)} - {okunur_tarih(b.kapanis)}"
        if b.bugun < b.acilis:
            mesaj = f"Başvuru dönemi henüz açılmadı ({donem})."
        else:
            mesaj = f"Başvuru dönemi kapandı ({donem}). Dönem dışında başvuru gönderilemez."
        self._sorun(18, mesaj, duzeltilebilir=False)

    def k19_butunleme(self) -> None:
        if self.b.butunleme_son_gun is None:
            return
        self._calisti(19)
        if self.b.baslangic <= self.b.butunleme_son_gun:
            self._sorun(19, "Yaz stajı bahar bütünlemesi bitmeden başlayamaz.", duzeltilebilir=False)

    def k20_guz(self) -> None:
        self._calisti(20)
        if self.b.guz_baslangic is None:
            self._hocaya(20, "Güz döneminin başlangıcı takvimde yok; stajın güz derslerinden önce bitip "
                             "bitmediğine komisyon bakar.", rutin=True)
        elif self.b.bitis >= self.b.guz_baslangic:
            self._sorun(20, (
                f"Staj, güz dersleri başladıktan sonra ({okunur_tarih(self.b.guz_baslangic)}) bitiyor. Yaz stajı "
                "güz yarıyılı başlamadan bitmeli; staj günlerini değiştirin."
            ), duzeltilebilir=False)

    def k23_cakisma(self) -> None:
        self._calisti(23)
        for bas, bit in self.b.cakisan_basvurular:
            self._sorun(23, (
                f"Bu staj, {okunur_tarih(bas)} - {okunur_tarih(bit)} tarihli diğer stajınla çakışıyor."
            ), duzeltilebilir=False)

    def _imza(self, no: int, gb: GecerliBelge, anahtarlar: list[str], emin_degilse_hocaya: bool) -> None:
        for anahtar in anahtarlar:
            deger = gb.isaret(anahtar)
            if deger is None:
                continue
            self._calisti(no)
            if deger == "yok":
                self._sorun(no, (
                    f"{gb.tur}'de {tr_kucuk(etiket(anahtar))} yok. Eksiği tamamlatıp yeniden yükleyin; formunuzda "
                    "varsa \"formumda var\" deyin."
                ), self._ref(gb.tur, anahtar))
            elif deger == "emin_degil":
                if emin_degilse_hocaya:
                    self._hocaya(no, f"{gb.tur}'de {tr_kucuk(etiket(anahtar))} net görülemedi; komisyon bakar.",
                                 self._ref(gb.tur, anahtar))
                else:
                    self._sorun(no, (
                        f"{gb.tur}'de {tr_kucuk(etiket(anahtar))} net görülemedi. Formunuzda varsa "
                        "\"formumda var\" deyin; yoksa tamamlatıp yeniden yükleyin."
                    ), self._ref(gb.tur, anahtar))

    def _islak_mi(self, no: int, gb: GecerliBelge, anahtarlar: list[str]) -> None:
        """Islak mı, resim olarak yapıştırılmış mı? (denetim kuralları madde 19, 20, 22)

        Model: ıslaklık, düz renkli zemin, keskin kenar. Kod: PDF içinde ayrı eklenmiş resim ve
        aynı resmin başka öğrencinin belgesinde tekrarı. Model yapıştırılmış diyorsa öğrenci yeni
        belge yükler. Model emin değilse ya da PDF'de yapıştırılmış resim bulunduğu halde model
        hiçbir imza ya da kaşeyi yapıştırılmış bulmadıysa (resmin hangisi olduğu bilinemez) komisyon bakar.
        """
        bulundu = False
        for anahtar in anahtarlar:
            isaret = gb.isaretler.get(anahtar)
            if isaret is None or isaret.deger != "var" or isaret.duzeltildi:
                continue
            self._calisti(no)
            inceleme = gb.incelemeler.get(anahtar) or {}
            nedenler = [n for (soru, cevap), n in YAPISTIRILMIS_ISARETLERI.items() if inceleme.get(soru) == cevap]
            if nedenler:
                bulundu = True
                self._sorun(no, (
                    f"{gb.tur}'de {tr_kucuk(etiket(anahtar))} ıslak değil ya da resim olarak yapıştırılmış görünüyor "
                    f"({', '.join(nedenler)}). İmza ve kaşe kâğıda mürekkeple atılıp basılmış olmalı; "
                    "ıslak imzalı formu tarayıp yeniden yükleyin."
                ), self._ref(gb.tur, anahtar), duzeltilebilir=False)
            elif any(inceleme.get(soru) == "emin_degil" for soru in ("islak", "duz_zemin", "keskin_kenar")) \
                    or not inceleme:
                self._hocaya(no, (
                    f"{gb.tur}'de {tr_kucuk(etiket(anahtar))} ıslak mı, yapıştırılmış mı net anlaşılamadı; komisyon bakar."
                ), self._ref(gb.tur, anahtar))
        if bulundu or not any(gb.isaret(a) == "var" for a in anahtarlar):
            return
        resim = self.b.pdf_resimleri.get(gb.tur, 0)
        tekrar = self.b.tekrar_eden_resimler.get(gb.tur, 0)
        if tekrar:
            self._hocaya(no, (
                f"{gb.tur} PDF'inde ayrı eklenmiş {tekrar} resim başka bir öğrencinin belgesinde de birebir var; "
                "imza ya da kaşe yapıştırılmış olabilir, komisyon bakar."
            ), self._ref(gb.tur, *anahtarlar))
        elif resim:
            self._hocaya(no, (
                f"{gb.tur} PDF'inde ayrı eklenmiş {resim} resim var; imza ya da kaşe yapıştırılmış olabilir, komisyon bakar."
            ), self._ref(gb.tur, *anahtarlar))
        elif gb.belge.mime_turu == "application/pdf" and not gb.belge.pdf_incelendi:
            self._hocaya(no, f"{gb.tur} PDF'inin iç yapısı incelenemedi; imza ve kaşeye komisyon bakar.",
                         self._ref(gb.tur, *anahtarlar))

    def k24_isyeri_imza(self) -> None:
        self._imza(24, self.b.ek1, ["isyeri_imzasi", "isyeri_kasesi"], emin_degilse_hocaya=True)
        self._islak_mi(24, self.b.ek1, ["isyeri_imzasi", "isyeri_kasesi"])

    def k25_ogrenci_imza(self) -> None:
        self._imza(25, self.b.ek1, ["ogrenci_imzasi"], emin_degilse_hocaya=True)
        self._islak_mi(25, self.b.ek1, ["ogrenci_imzasi"])
        self._net_okunamayan(25, self.b.ek1, EK1_BOS_KALABILIR)
        if self.b.ek1.durum("ogrenci_onay_tarihi") == BOS:
            self._sorun(25, "EK-1'de öğrencinin onay tarihi boş." + YENI_BELGE_YA_DA_DUZELT,
                        self._ref("EK-1", "ogrenci_onay_tarihi"))

    def k26_ucret(self) -> None:
        if self.b.ek1.durum("ucret_aliyor_mu") == BELIRSIZ:
            self._net_okunamayan(26, self.b.ek1, EK1_BOS_KALABILIR)
            return
        self._calisti(26)
        if self._ucretli() is None and not (self.b.ek1.deger("ucret_aliyor_mu") and self._acik(52)):
            self._sorun(26, "EK-1'de \"Ücret alıyor mu?\" sorusu E ya da H olarak cevaplanmamış."
                            + YENI_BELGE_YA_DA_DUZELT, self._ref("EK-1", "ucret_aliyor_mu"))

    def k27_ek2_var(self) -> None:
        if not self.b.ek2_istenir_mi:
            return
        ucretli = self._ucretli()
        if ucretli is None:
            return
        self._calisti(27)
        if ucretli and self.b.ek2 is None:
            self._sorun(27, "EK-1'de ücret aldığınızı yazdığınız için EK-2 ücret formunu da yüklemelisiniz.",
                        self._ref("EK-2"), duzeltilebilir=False)

    # --- 44-55: EK-1 denetim kuralları ----------------------------------------------------
    # Kendi alanı boşsa çalışmazlar (boşluğa 4 bakar); kaşe istisnalı alanlar dışında.

    def k44_ogrenci_no(self) -> None:
        no = self.b.ek1.deger("ogrenci_no")
        if not no:
            return
        self._calisti(44)
        sorun = ogrenci_no_sorunu(no, self.b.bugun.year)
        if sorun:
            self._sorun(44, f"EK-1'deki öğrenci numarası ({no}) {sorun}." + YENI_BELGE_YA_DA_DUZELT,
                        self._ref("EK-1", "ogrenci_no"))

    def k45_ad_soyad(self) -> None:
        ad = self.b.ek1.deger("ad_soyad")
        if not ad:
            return
        self._calisti(45)
        if not ad_soyad_gecerli(ad):
            self._sorun(45, (
                f"EK-1'deki ad soyad ({ad}) yalnızca harf ve boşluktan oluşmalı; ad ve soyad en az ikişer harf."
                + YENI_BELGE_YA_DA_DUZELT
            ), self._ref("EK-1", "ad_soyad"))

    def k46_uyruk(self) -> None:
        ek1 = self.b.ek1
        tc = re.sub(r"\D", "", ek1.deger("tc_kimlik_no") or "")
        if not tc:
            return
        if ek1.durum("uyruk") == BELIRSIZ:
            if tc.startswith("99"):                 # yabancı kimlik numarasında zorunlu
                self._hocaya(46, f"EK-1'de net okunamadı: {etiket('uyruk')}; komisyon bakar.", self._ref("EK-1", "uyruk"))
            return
        self._calisti(46)
        if tc.startswith("99") and not ek1.deger("uyruk"):
            self._sorun(46, (
                "EK-1'deki kimlik numarası 99 ile başlıyor (yabancı kimlik numarası); uyruğunuz da yazılmalı."
                + YENI_BELGE_YA_DA_DUZELT
            ), self._ref("EK-1", "uyruk"))

    def k47_cep(self) -> None:
        telefon = self.b.ek1.deger("telefon")
        if not telefon:
            return
        self._calisti(47)
        if not cep_telefonu_mu(telefon):
            self._sorun(47, (
                f"EK-1'deki telefonunuz ({telefon}) cep telefonu olmalı: 5 ile başlayan 10 hane." + YENI_BELGE_YA_DA_DUZELT
            ), self._ref("EK-1", "telefon"))

    def _kasede_var(self, no: int, alan: str, bilgi: str) -> bool | None:
        """Kaşe istisnası: ilgili bölüme basılan kaşede bu bilgi yazıyor mu? None: emin değil."""
        bolum = self.b.ek1.kase_bolumleri.get(KASE_ISTISNASI[no][alan]) or {}
        if bolum.get("kase") == "var":
            return bool((bolum.get(bilgi) or "").strip())
        return None if bolum.get("kase") == "emin_degil" else False

    def _bos_ama_kasede(self, no: int, alan: str, bilgi: str) -> None:
        kasede = self._kasede_var(no, alan, bilgi)
        if kasede is None:
            self._hocaya(no, f"EK-1'de {tr_kucuk(etiket(alan))} boş; kaşede yazıp yazmadığı net görülemedi, komisyon bakar.",
                         self._ref("EK-1", alan))
        elif not kasede:
            self._sorun(no, (
                f"EK-1'de {tr_kucuk(etiket(alan))} boş, ilgili bölümdeki kaşede de yazmıyor." + YENI_BELGE_YA_DA_DUZELT
            ), self._ref("EK-1", alan))

    def k48_telefonlar(self) -> None:
        ek1 = self.b.ek1
        hatali = []
        for alan in ("isyeri_telefon", "yetkili_telefon"):
            if ek1.durum(alan) in (None, BELIRSIZ):
                continue
            self._calisti(48)
            deger = ek1.deger(alan)
            if not deger:
                self._bos_ama_kasede(48, alan, "telefon")
                continue
            parcalar = numaralar(deger)
            if any(telefon_gecerli(n) for n in parcalar):
                continue
            if alan == "yetkili_telefon" and any(dahili_mi(n) for n in parcalar) and self._firma_numarasi_var():
                continue        # firmanın numarası formda ya da kaşede yazılıysa dahili numara doğrudur
            hatali.append(alan)
        if hatali:
            self._sorun(48, (
                "EK-1'de telefon numarası biçime uymuyor (kısa ve dahili numara olmaz): "
                + ", ".join(etiket(a) for a in hatali) + "." + YENI_BELGE_YA_DA_DUZELT
            ), self._ref("EK-1", *hatali))

    def _firma_numarasi_var(self) -> bool:
        ek1 = self.b.ek1
        if any(telefon_gecerli(n) for n in numaralar(ek1.deger("isyeri_telefon"))):
            return True
        return any(
            telefon_gecerli((ek1.kase_bolumleri.get(b) or {}).get("telefon"))
            for b in ("firma_bolumu", "yetkili_bolumu")
            if (ek1.kase_bolumleri.get(b) or {}).get("kase") == "var"
        )

    def k49_epostalar(self) -> None:
        ek1 = self.b.ek1
        hatali = []
        for alan in ("isyeri_eposta", "yetkili_eposta"):
            if ek1.durum(alan) in (None, BELIRSIZ):
                continue
            self._calisti(49)
            deger = ek1.deger(alan)
            if not deger:
                self._bos_ama_kasede(49, alan, "eposta")
            elif not eposta_gecerli(deger):
                hatali.append(alan)
        if hatali:
            self._sorun(49, (
                "EK-1'de e-posta adresi biçime uymuyor: " + ", ".join(etiket(a) for a in hatali) + "."
                + YENI_BELGE_YA_DA_DUZELT
            ), self._ref("EK-1", *hatali))

    def _model_karari(self, no: int, alan: str, soru: str, yanlis_mesaj: str) -> None:
        """"Modelle karar" maddeleri: alan doluysa modelin cevabı kullanılır.

        Öğrenci alanı düzelttiyse modelin cevabı eski değere aittir; düzeltilen bilgiye zaten komisyon bakar.
        """
        a = self.b.ek1.alanlar.get(alan)
        if a is None or a.durum != DOLU or a.duzeltildi:
            return
        self._calisti(no)
        karar = self.b.ek1.degerlendirmeler.get(soru)
        if karar == "hayir":
            self._sorun(no, yanlis_mesaj.format(deger=a.deger) + YENI_BELGE_YA_DA_DUZELT, self._ref("EK-1", alan))
        elif karar != "evet":
            self._hocaya(no, f"EK-1'de {tr_kucuk(etiket(alan))} ({a.deger}) net değerlendirilemedi; komisyon bakar.",
                         self._ref("EK-1", alan))

    def k50_calisan(self) -> None:
        self._model_karari(50, "calisan_sayisi", "calisan_sayisi_gecerli",
                           "EK-1'deki çalışan sayısı ({deger}) sıfırdan büyük bir sayı olmalı.")

    def k51_muhendis(self) -> None:
        """Alan boşsa da bu madde söyler (4 değil). "0" ya da "yok" yazılmışsa yalnızca 11 çalışır."""
        if self._acik(11) and self._muhendis_yok():
            return
        self._net_okunamayan(51, self.b.ek1, EK1_BOS_KALABILIR)
        if self.b.ek1.durum("muhendis_sayisi_alani") == BOS:
            self._sorun(51, "EK-1'de mühendis sayısı ve alanı boş. İşyerindeki mühendis sayısı ve mühendislerin "
                            "alanı (bilgisayar, elektrik, makine...) yazılmalı." + YENI_BELGE_YA_DA_DUZELT,
                        self._ref("EK-1", "muhendis_sayisi_alani"))
            return
        self._model_karari(51, "muhendis_sayisi_alani", "muhendis_sayisi_ve_alani_gecerli",
                           "EK-1'de mühendis sayısı ({deger}) sıfırdan büyük olmalı ve mühendislerin alanı "
                           "(bilgisayar, elektrik, makine...) yazılmalı.")

    def k52_eh(self) -> None:
        ek1 = self.b.ek1
        hatali = []
        for alan in ("yurt_disi", "cumartesi", "ucret_aliyor_mu"):
            if ek1.durum(alan) != DOLU:
                continue
            self._calisti(52)
            if eh_coz(ek1.deger(alan)) is None:
                hatali.append(alan)
        if hatali:
            self._sorun(52, (
                "EK-1'de şu soruların cevabı E, H, Evet ya da Hayır olmalı: "
                + ", ".join(etiket(a) for a in hatali) + "." + YENI_BELGE_YA_DA_DUZELT
            ), self._ref("EK-1", *hatali))

    def k53_yetkili(self) -> None:
        ad = self.b.ek1.deger("yetkili_ad")
        if not ad:
            return          # boşsa ve unvan boşsa 4 numaralı madde söyler
        self._calisti(53)
        if not yetkili_adi_gecerli(ad):
            self._sorun(53, (
                f"EK-1'deki yetkili adı ({ad}) yalnızca harflerden oluşmalı (unvan ve 'H.' gibi baş harf olabilir)."
                + YENI_BELGE_YA_DA_DUZELT
            ), self._ref("EK-1", "yetkili_ad"))

    def k54_onay_tarihi(self) -> None:
        ek1 = self.b.ek1
        deger = ek1.deger("ogrenci_onay_tarihi")
        if not deger:
            return          # boşsa 25 numaralı madde söyler
        self._calisti(54)
        onay = tarih_bicimi_coz(deger)
        if onay is None:
            self._sorun(54, (
                f"EK-1'deki onay tarihi ({deger}) gün, ay, yıl sırasıyla yazılmış geçerli bir tarih olmalı "
                "(ör. 03.08.2026 ya da 3 Ağustos 2026)." + YENI_BELGE_YA_DA_DUZELT
            ), self._ref("EK-1", "ogrenci_onay_tarihi"))
        yukleme = ek1.belge.yukleme_gunu
        if yukleme is None:
            return
        if onay is not None and onay > yukleme:
            self._sorun(54, (
                f"EK-1'deki onay tarihi ({okunur_tarih(onay)}), formu yüklediğiniz günden ({okunur_tarih(yukleme)}) "
                "sonra olamaz." + YENI_BELGE_YA_DA_DUZELT
            ), self._ref("EK-1", "ogrenci_onay_tarihi"))
        baslangic = self._form_tarihleri()[0] or self.b.baslangic
        if gec_basvuru_mu(yukleme, baslangic, self.b.teslim_en_az_gun):
            # Geç başvuru engellenmez: başvuru komisyona işaretli düşer, kararı komisyon verir.
            self._hocaya(54, (
                f"Geç başvuru: EK-1 staj başlangıcından ({okunur_tarih(baslangic)}) en az {self.b.teslim_en_az_gun} "
                f"gün önce yüklenmeliydi; {okunur_tarih(yukleme)} günü yüklendi. Staj geçersiz sayılabilir."
            ), self._ref("EK-1"))

    def k55_gun_sayisi(self) -> None:
        ek1 = self.b.ek1
        if ek1.durum("gun_sayisi") == BELIRSIZ or not ek1.deger("staj_turu_gun_sayisi") \
                and not ek1.alanlar["gun_sayisi"].duzeltildi:
            return
        self._calisti(55)
        gun = _tamsayi(ek1.deger("gun_sayisi"))
        if gun != self.b.gun_sayisi:
            yazan = ek1.deger("staj_turu_gun_sayisi") or ek1.deger("gun_sayisi") or "yazılmamış"
            self._sorun(55, (
                f"EK-1'de \"Yapacağı Staj Türü ve Gün Sayısı\" alanında {self.b.gun_sayisi} gün yazmalı "
                f"(formda: {yazan})." + YENI_BELGE_YA_DA_DUZELT
            ), self._ref("EK-1", "gun_sayisi"))

    # --- EK-2 ---------------------------------------------------------------------

    def _katki_yok(self) -> bool:
        return self.b.ek2.isaret("katki_talebi_firma_imza_kase") == "yok"

    def k28_ek2_bos(self) -> None:
        self._calisti(28)
        haric = EK2_BOS_KALABILIR | (EK2_KATKI_YOKSA_BOS_KALABILIR if self._katki_yok() else set())
        self._net_okunamayan(28, self.b.ek2, haric)
        boslar = self._bos_alanlar(self.b.ek2, haric)
        if boslar:
            self._sorun(28, (
                "EK-2'de şu alanlar boş: " + ", ".join(etiket(a) for a in boslar) + "." + YENI_BELGE_YA_DA_DUZELT
            ), self._ref("EK-2", *boslar))

    def k29_ek2_imza(self) -> None:
        ek2 = self.b.ek2
        self._imza(29, ek2, ["ucret_talebi_ogrenci_imzasi", "alt_ogrenci_imzasi", "alt_firma_imza_kase"],
                   emin_degilse_hocaya=True)
        katki = ek2.isaret("katki_talebi_firma_imza_kase")
        if katki is None:
            return
        self._calisti(29)
        if katki == "yok":
            self._hocaya(29, "Firma devlet katkısı istemiyor (katkı kutusu boş); başvuru komisyona işaretli gider.",
                         self._ref("EK-2", "katki_talebi_firma_imza_kase"))
        elif katki == "emin_degil":
            self._hocaya(29, "EK-2'deki katkı kutusunda kaşe ve imza net görülemedi; komisyon bakar.",
                         self._ref("EK-2", "katki_talebi_firma_imza_kase"))

    def k30_ek2_ek1(self) -> None:
        ek1, ek2 = self.b.ek1, self.b.ek2
        karsilastirmalar = [
            ("ad_soyad", "ad_soyad", ayni_metin),
            ("tc_kimlik_no", "tc_kimlik_no", lambda a, b: _rakam(a) == _rakam(b)),
            ("dogum_tarihi", "dogum_tarihi", _ayni_tarih),
            ("ogrenci_no", "ogrenci_no", lambda a, b: _rakam(a) == _rakam(b)),
            ("bolum", "bolum", bolum_ayni),
            ("staj_baslama", "staj_baslama", _ayni_tarih),
            ("staj_bitis", "staj_bitis", _ayni_tarih),
            ("gun_sayisi", "gun_sayisi", lambda a, b: _tamsayi(a) == _tamsayi(b)),
            ("firma_adi", "isyeri_adi", ayni_metin),
            ("calisan_sayisi", "calisan_sayisi", lambda a, b: _tamsayi(a) == _tamsayi(b)),
        ]
        farkli = []
        for ek2_alan, ek1_alan, ayni in karsilastirmalar:
            a, b = ek2.deger(ek2_alan), ek1.deger(ek1_alan)
            if not a or not b:
                continue
            self._calisti(30)
            if not ayni(a, b):
                farkli.append(ek2_alan)
        if farkli:
            self._sorun(30, (
                "EK-2'deki şu bilgiler EK-1 ile aynı değil: " + ", ".join(etiket(a) for a in farkli) + "."
                + YENI_BELGE_YA_DA_DUZELT
            ), self._ref("EK-2", *farkli))

    def k31_ucret(self) -> None:
        ucret = self.b.ek2.deger("ucret")
        if not ucret:
            return
        self._calisti(31)
        if self.b.net_asgari_ucret is None:
            self._hocaya(31, "Net asgari ücret henüz girilmedi; ücrete komisyon bakar.", self._ref("EK-2", "ucret"),
                         rutin=True)
            return
        tutar = tutar_coz(ucret)
        sinir = self.b.net_asgari_ucret * self.b.ucret_alt_sinir_yuzde / 100
        if tutar is None:
            self._hocaya(31, f"Ücret ({ucret}) anlaşılamadı; komisyon bakar.", self._ref("EK-2", "ucret"))
        elif float(tutar) < sinir:
            self._hocaya(31, f"Ücret, net asgari ücretin %{self.b.ucret_alt_sinir_yuzde:g}'undan az; komisyon bakar.",
                         self._ref("EK-2", "ucret"))

    def k32_iban_vergi(self) -> None:
        ek2 = self.b.ek2
        hatali = []
        if ek2.deger("iban"):
            self._calisti(32)
            if not iban_gecerli(ek2.deger("iban")):
                hatali.append("iban")
        if ek2.deger("vergi_no"):
            self._calisti(32)
            if not vergi_no_gecerli(ek2.deger("vergi_no")):
                hatali.append("vergi_no")
        if hatali:
            self._sorun(32, "EK-2'de geçerli değil: " + ", ".join(etiket(a) for a in hatali) + "."
                        + YENI_BELGE_YA_DA_DUZELT, self._ref("EK-2", *hatali))

    # --- EK-3 ---------------------------------------------------------------------

    # --- 56, 57, 58: yüklenen belgenin doğrulanması (formlar sistemde doldurulur) -----------

    @staticmethod
    def _yaz(alan: str, deger: str | None) -> str:
        if not deger:
            return "boş"
        return {"E": "Evet", "H": "Hayır"}.get(deger.strip().upper(), gizle(alan, deger))

    def k58_guncel_form(self) -> None:
        """Belge bu başvurunun bugünkü bilgilerle indirilmiş formu mu? Bilgiler sonradan değiştiyse,
        belge başka öğrencinin formuysa (ad ve numara tutmuyor) ya da daha önce indirilmiş eski bir
        sürümün bilgilerini taşıyorsa geçersizdir; öğrenci yeni belge yükler."""
        self._baska_ya_da_eski: set[str] = set()
        for gb in (self.b.ek1, self.b.ek2):
            if gb is None or not gb.dogrulama:
                continue
            if gb.eski_surum:
                self._sorun(58, (
                    f"{gb.tur} formundaki bilgiler, belgeyi yükledikten sonra değişti; yüklediğiniz belge artık "
                    f"geçersiz. {gb.tur}'i yeniden indirip imzalatmanız ve yüklemeniz gerekiyor."
                ), self._ref(gb.tur), duzeltilebilir=False)
                self._baska_ya_da_eski.add(gb.tur)
                continue
            if not gb.kullanilabilir:
                continue
            self._calisti(58)
            farkli = {k: a for k, a in gb.alanlar.items() if a.uyum == FARKLI}
            kimlik = [k for k in KIMLIK_ALANLARI if k in gb.alanlar]
            if kimlik and all(k in farkli for k in kimlik):
                self._sorun(58, (
                    f"Yüklediğiniz {gb.tur} başka bir öğrencinin formu görünüyor: ad soyad ve öğrenci numarası "
                    "sizin bilgilerinizle tutmuyor. Kendi formunuzu indirip imzalatarak yükleyin."
                ), self._ref(gb.tur, *KIMLIK_ALANLARI), duzeltilebilir=False)
                self._baska_ya_da_eski.add(gb.tur)
                continue
            if not farkli:
                continue
            from app.okuma.alanlar import okunan_tanim
            from app.okuma_denemesi.karsilastirma import degerler_ayni

            turler = {a.anahtar: a.tur for a in okunan_tanim(gb.tur).alanlar}
            for surum, degerler in gb.onceki_surumler:
                if all(a.belgede is not None and (degerler.get(k) or "") and
                       degerler_ayni(degerler[k], a.belgede, turler.get(k, "metin"))[0] for k, a in farkli.items()):
                    self._sorun(58, (
                        f"Yüklediğiniz {gb.tur} eski bilgilerle indirilmiş bir form ({surum}. sürüm). Bilgileriniz "
                        f"sonradan değişti; güncel {gb.tur}'i indirip imzalatarak yükleyin."
                    ), self._ref(gb.tur, *farkli), duzeltilebilir=False)
                    self._baska_ya_da_eski.add(gb.tur)
                    break

    def k56_bilgiler_tutuyor(self) -> None:
        """Belgede yazanlar sistemde girilen bilgilerle aynı mı? Tutmayan ya da net okunamayan alan
        öğrenciye "Sistemde: X / Belgede: Y" diye gösterilir; öğrenci yeni belge yükler ya da
        "Formumda doğru yazıyor, yanlış okunmuş" der. İtiraz edilen alan komisyona işaretli düşer."""
        atla = getattr(self, "_baska_ya_da_eski", set())
        for gb in (self.b.ek1, self.b.ek2):
            if gb is None or not gb.dogrulama or not gb.kullanilabilir or gb.tur in atla:
                continue
            self._calisti(56)
            farkli = [a for a in gb.alanlar.values() if a.uyum == FARKLI and not a.itiraz]
            belirsiz = [a for a in gb.alanlar.values() if a.uyum == UYUM_BELIRSIZ and not a.itiraz]
            itirazli = [a for a in gb.alanlar.values() if a.itiraz]
            if farkli or belirsiz:
                parcalar = [f"{etiket(a.anahtar)} (sistemde: {self._yaz(a.anahtar, a.deger)}, belgede: "
                            f"{self._yaz(a.anahtar, a.belgede)})" for a in farkli]
                parcalar += [f"{etiket(a.anahtar)} (belgede net okunamadı)" for a in belirsiz]
                self._sorun(56, (
                    f"{gb.tur}'de yazanlar sistemde girdiğiniz bilgilerle tutmuyor: " + "; ".join(parcalar) + ". "
                    f"Formu sistemden yeniden indirip imzalatarak yükleyin; formunuzda doğru yazıyorsa "
                    f"\"{YANLIS_OKUNMUS}\" deyin."
                ), self._ref(gb.tur, *[a.anahtar for a in farkli + belirsiz]))
            if itirazli:
                self._hocaya(56, (
                    f"Öğrenci \"{YANLIS_OKUNMUS}\" dedi ({gb.tur}): " + "; ".join(
                        f"{etiket(a.anahtar)} (sistemde: {self._yaz(a.anahtar, a.deger)}, okunan: "
                        f"{self._yaz(a.anahtar, a.belgede) if a.uyum == FARKLI else 'net okunamadı'})"
                        for a in itirazli) + ". Belgeye bakılmalı."
                ), self._ref(gb.tur, *[a.anahtar for a in itirazli]))

    def k57_elle_degisiklik(self) -> None:
        """Elle değiştirilmiş ya da üstü çizilmiş alan her zaman komisyona işaretli düşer."""
        atla = getattr(self, "_baska_ya_da_eski", set())
        for gb in (self.b.ek1, self.b.ek2):
            if gb is None or not gb.dogrulama or not gb.kullanilabilir or gb.tur in atla:
                continue
            self._calisti(57)
            elle = [a for a in gb.alanlar.values() if a.elle == "evet"]
            belki = [a for a in gb.alanlar.values() if a.elle == "emin_degil"]
            if elle:
                self._hocaya(57, (
                    f"{gb.tur}'de elle değiştirilmiş ya da üstü çizilmiş alan: " + "; ".join(
                        f"{etiket(a.anahtar)} (sistemde: {self._yaz(a.anahtar, a.deger)}, belgede: "
                        f"{self._yaz(a.anahtar, a.belgede or a.deger)})" for a in elle) + ". Komisyon bakar."
                ), self._ref(gb.tur, *[a.anahtar for a in elle]))
            if belki:
                self._hocaya(57, (
                    f"{gb.tur}'de elle değiştirilmiş olabilir: " + ", ".join(etiket(a.anahtar) for a in belki)
                    + "; komisyon bakar."
                ), self._ref(gb.tur, *[a.anahtar for a in belki]))

    def k33_onay(self) -> None:
        if not self.b.onay_kutusu_acik:
            return
        self._calisti(33)
        if not self.b.gecerli_onay:
            self._sorun(33, "EK-3'ü okuyup \"Okudum, onayladım\" kutusunu işaretlemelisiniz.", duzeltilebilir=False)


# --- biçim yardımcıları -------------------------------------------------------------


def _rakam(deger: str | None) -> str:
    return re.sub(r"\D", "", deger or "").lstrip("0")


def _tamsayi(deger: str | None) -> int | None:
    eslesme = re.search(r"\d+", deger or "")
    return int(eslesme.group()) if eslesme else None


def _ayni_tarih(a: str, b: str) -> bool:
    ta, tb = tarih_coz(a), tarih_coz(b)
    return ta is not None and ta == tb


def engelleyenler(sonuclar: list[MaddeSonucu]) -> list[MaddeSonucu]:
    return [s for s in sonuclar if s.sonuc in ENGELLEYEN]

