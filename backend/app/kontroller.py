"""Başvurunun kontrolleri (docs/güncel_ayarlar.md 13. bölüm; şimdilik EK-1, EK-2 ve EK-3).

Kontroller geçerli değerler üzerinden çalışır (app.gecerli): öğrencinin düzeltmesi varsa o,
yoksa okunan değer. Her madde dört sonuçtan birini verir:

- gecti
- ogrenci_duzeltmeli: gönderimi engeller; öğrenci yeni belge yükler ya da
  "yanlış okunmuş" deyip doğrusunu yazar
- hocaya_duser: gönderimi engellemez; hoca bakar. İki türlüdür:
  - rutin: her başvuruda bakılan (10: işyerinin alanı; 20: güz takvimi yoksa; 31: net asgari
    ücret girilmemişse). Tek başına "dikkat" işareti sayılmaz.
  - dikkat: bu başvuruya özgü (net olmayan kaşe, yurt dışı, katkı kutusu boş...). Başvuru
    hocaya dikkat işaretiyle gider; öğrencinin düzelttiği bilgiler de öyle.
- durur: gönderimi engeller; sabit kurallar ve başvuru dönemi düzeltmeyle aşılamaz

Sorun çıkınca sonucun ne olacağını maddenin "sorun olursa" ayarı belirler (panelden değişir).
Kapalı madde çalışmaz. Değeri belirsiz (sarı) olan alana bağlı madde, öğrenci alanı EK-3'te
yazana kadar çalışmaz. Bu modül veritabanına yazmaz; yalnızca sonuçları hesaplar.
"""

import re
from dataclasses import dataclass, field
from datetime import date

from app.dogrulama import iban_gecerli, tc_gecerli, vergi_no_gecerli
from app.gecerli import BELIRSIZ, BOS, DOLU, GecerliBelge
from app.kontrol_listesi import DURUR, HOCAYA, MESAJ, SORU
from app.metin import ayni_metin, bolum_ayni, sade
from app.okuma_denemesi.karsilastirma import tarih_coz, tutar_coz
from app.tarih import (
    HAFTA_ICI,
    HAFTA_ICI_VE_CUMARTESI,
    Takvim,
    TakvimEksikHatasi,
    bitis_hesapla,
    okunur_tarih,
    yaz_baslangic_kontrol,
)

GECTI, OGRENCI, HOCA, DUR = "gecti", "ogrenci_duzeltmeli", "hocaya_duser", "durur"
_AGIRLIK = {GECTI: 0, HOCA: 1, OGRENCI: 2, DUR: 3}
ENGELLEYEN = {OGRENCI, DUR}

# Öğrencinin anlayacağı alan adları
ETIKETLER = {
    "dokuman_no": "Doküman no", "revizyon_no": "Revizyon no", "revizyon_tarihi": "Revizyon tarihi",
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
}

# Boş kalabilen alanlar (güncel_ayarlar 7. bölüm). Komisyon bölümü işaret olduğu için burada yok.
EK1_BOS_KALABILIR = {"faks", "onceki_stajlar"}   # önceki staj: ikinci stajda 9 numaralı madde sorar
EK2_BOS_KALABILIR = {"firma_faks"}
EK2_KATKI_YOKSA_BOS_KALABILIR = {"banka_sube", "iban"}
UST_BILGI = {"dokuman_no", "revizyon_no", "revizyon_tarihi"}

YENI_BELGE_YA_DA_DUZELT = (
    " Formu düzeltip yeniden yükle; formunda doğru yazıyorsa \"yanlış okunmuş\" deyip doğrusunu yaz."
)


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
    gec_basvuru_izni: bool = False
    farkli_gun_izni: bool = False
    cakisan_basvurular: list[tuple[date, date]] = field(default_factory=list)
    gun_sayisi: int = 20
    form_surumleri: dict = field(default_factory=dict)
    ek2_istenir_mi: bool = True
    net_asgari_ucret: float | None = None
    ucret_alt_sinir_yuzde: float = 30
    onay_kutusu_acik: bool = True
    gecerli_onay: bool = False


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
        return m is not None and (m.acik or m.sabit)

    def _calisti(self, no: int) -> None:
        self.calisan.add(no)

    def _sorun(self, no: int, mesaj: str, alanlar=(), duzeltilebilir: bool = True) -> None:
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
        if b.ek2 and b.ek2.kullanilabilir and self._ucretli() is not False:
            adimlar += [
                (28, self.k28_ek2_bos), (29, self.k29_ek2_imza), (30, self.k30_ek2_ek1),
                (31, self.k31_ucret), (32, self.k32_iban_vergi),
            ]
        if self.gonderim:
            adimlar.append((33, self.k33_onay))
        for no, islev in adimlar:
            if no == 1 or self._acik(no):
                islev()
        return self.sonuclar()

    def _ucretli(self) -> bool | None:
        if not (self.b.ek1 and self.b.ek1.kullanilabilir):
            return None
        deger = (self.b.ek1.deger("ucret_aliyor_mu") or "").strip().upper()
        return {"E": True, "H": False}.get(deger[:1] if deger else "", None)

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
                        "Güncel formu indirip doldur ve yeniden yükle."
                    ), self._ref(gb.tur, *eski))
            elif tur is not None and gb.tur in ("EK-1", "EK-1A"):
                if self._acik(2):
                    self._sorun(2, (
                        f"Yüklediğin belge {tur} formu. Yaz stajında {gb.tur} yüklemelisin."
                    ), self._ref(gb.tur, "dokuman_no"))
            elif self._acik(1):
                ne = f"{tur} formu" if tur else f"tanınmayan bir form ({dokuman})"
                self._sorun(1, (
                    f"{gb.tur} yerine {ne} yüklenmiş. Güncel {gb.tur} formunu ({beklenen.get('dokuman_no')}) "
                    "doldurup yükle."
                ), self._ref(gb.tur, "dokuman_no"))

    # --- 3: belge okunuyor --------------------------------------------------------

    def k3_okunuyor(self) -> None:
        for gb in (self.b.ek1, self.b.ek2):
            if gb is None or gb.okunuyor is None and gb.okuma_durumu != "hata":
                continue
            self._calisti(3)
            if gb.okuma_durumu == "hata":
                self._sorun(3, f"{gb.tur} okunurken bir hata oldu. Belgeyi yeniden yükle.",
                            self._ref(gb.tur), duzeltilebilir=False)
            elif gb.okunuyor is False:
                self._sorun(3, (
                    f"{gb.tur} okunamadı. Belgenin tamamının göründüğü, net ve düz bir tarama "
                    "ya da PDF yükle."
                ), self._ref(gb.tur), duzeltilebilir=False)

    # --- EK-1 alanları ------------------------------------------------------------

    def _bos_alanlar(self, gb: GecerliBelge, haric: set[str]) -> list[str]:
        return [
            a.anahtar for a in gb.alanlar.values()
            if a.durum == BOS and a.anahtar not in haric and a.anahtar not in UST_BILGI
            and a.anahtar not in ("staj_adi", "gun_sayisi")
        ]

    def k4_ek1_bos(self) -> None:
        self._calisti(4)
        boslar = self._bos_alanlar(self.b.ek1, EK1_BOS_KALABILIR)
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
                f"EK-1'deki ad soyad ({ad}) hesabındaki adla ({self.b.hesap_ad}) aynı değil."
                + YENI_BELGE_YA_DA_DUZELT + " Hesabındaki ad yanlışsa komisyon başkanına başvur."
            ), self._ref("EK-1", "ad_soyad"))
        if no and _rakam(no) != _rakam(self.b.hesap_no):
            self._sorun(6, (
                f"EK-1'deki öğrenci numarası ({no}) hesabındaki numarayla ({self.b.hesap_no}) aynı değil."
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
        ek1 = self.b.ek1
        hatali = []
        for anahtar in ("telefon", "isyeri_telefon", "yetkili_telefon", "faks"):
            if ek1.deger(anahtar):
                self._calisti(8)
                if not telefon_gecerli(ek1.deger(anahtar)):
                    hatali.append(anahtar)
        for anahtar in ("eposta", "isyeri_eposta", "yetkili_eposta"):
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
            return
        self._calisti(9)
        if self.b.kacinci_staj >= 2 and not ek1.deger("onceki_stajlar"):
            self._sorun(9, (
                "Bu senin ikinci stajın. EK-1'de daha önce kabul edilen stajının gün sayısı ve türü "
                "yazılmalı." + YENI_BELGE_YA_DA_DUZELT
            ), self._ref("EK-1", "onceki_stajlar"))

    def k10_alan(self) -> None:
        alan = self.b.ek1.deger("faaliyet_alani")
        if alan:
            self._hocaya(10, f"İşyerinin faaliyet alanına ({alan}) hoca bakar.", self._ref("EK-1", "faaliyet_alani"),
                         rutin=True)

    def k11_muhendis(self) -> None:
        deger = self.b.ek1.deger("muhendis_sayisi_alani")
        if not deger:
            return
        self._calisti(11)
        sayi = re.search(r"\d+", deger)
        if sayi is None and sade(deger) not in ("yok", "hayır", "hayir"):
            self._hocaya(11, f"Mühendis sayısı anlaşılamadı ({deger}); hoca bakar.",
                         self._ref("EK-1", "muhendis_sayisi_alani"))
        elif sayi is None or int(sayi.group()) == 0:
            self._sorun(11, "İşyerinde mühendis yok. Staj yapılacak yerde en az bir bilgisayar ya da "
                            "yazılım mühendisi bulunmalı.", self._ref("EK-1", "muhendis_sayisi_alani"))

    def k12_muhendis_alani(self) -> None:
        deger = self.b.ek1.deger("muhendis_sayisi_alani")
        if not deger or not re.search(r"[1-9]", deger):
            return
        self._calisti(12)
        metin = sade(deger)
        if not any(k in metin for k in ("bilgisayar", "yazılım", "yazilim")):
            self._hocaya(12, f"Mühendisin alanı ({deger}) bilgisayar ya da yazılım değil; hoca karar verir.",
                         self._ref("EK-1", "muhendis_sayisi_alani"))

    def k13_yurt_disi(self) -> None:
        deger = (self.b.ek1.deger("yurt_disi") or "").strip().upper()[:1]
        if not deger:
            return
        self._calisti(13)
        if deger == "E":
            self._hocaya(13, "Yurt dışı stajı: SGK adımı atlanır, başvuruya hoca bakar.", self._ref("EK-1", "yurt_disi"))
        elif deger != "H":
            self._sorun(13, "EK-1'de yurt dışı sorusunun cevabı E ya da H olmalı." + YENI_BELGE_YA_DA_DUZELT,
                        self._ref("EK-1", "yurt_disi"))

    def _form_tarihleri(self) -> tuple[date | None, date | None]:
        ek1 = self.b.ek1
        return tarih_coz(ek1.deger("staj_baslama") or ""), tarih_coz(ek1.deger("staj_bitis") or "")

    def _form_cumartesi(self) -> bool | None:
        deger = (self.b.ek1.deger("cumartesi") or "").strip().upper()[:1]
        return {"E": True, "H": False}.get(deger)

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
                f"EK-1'deki başlama tarihi ({okunur_tarih(bas)}) seçtiğin başlangıç gününden "
                f"({okunur_tarih(self.b.baslangic)}) farklı. Formu düzelt ya da staj günlerini değiştir."
            ), self._ref("EK-1", "staj_baslama"))
        cumartesi = self._form_cumartesi()
        if ek1.durum("cumartesi") == DOLU and cumartesi is not None and cumartesi != self.b.cumartesi:
            secim = "çalışılıyor" if self.b.cumartesi else "çalışılmıyor"
            self._sorun(14, (
                f"EK-1'deki cumartesi cevabı, staj günlerinde seçtiğinle (cumartesi {secim}) aynı değil. "
                "Formu düzelt ya da staj günlerini değiştir."
            ), self._ref("EK-1", "cumartesi"))

    def k15_pazartesi(self) -> None:
        if self.b.butunleme_son_gun is None:
            return
        self._calisti(15)
        sayilan = HAFTA_ICI_VE_CUMARTESI if self.b.cumartesi else HAFTA_ICI
        try:
            sonuc = yaz_baslangic_kontrol(self.b.baslangic, self.b.butunleme_son_gun, self.b.takvim,
                                          self.b.farkli_gun_izni, sayilan)
        except TakvimEksikHatasi as e:
            self._sorun(15, str(e), duzeltilebilir=False)
            return
        for s in sonuc.sorunlar:
            if s.kod == "butunleme_bitmedi":
                continue          # 19 numaralı madde
            mesaj = s.mesaj
            if s.kod == "izin_gerekli":
                mesaj = "Staj pazartesi başlamıyor; başka gün için hoca izni bekleniyor."
            self._sorun(15, mesaj, duzeltilebilir=False)

    def k16_gun_sayisi(self) -> None:
        ek1 = self.b.ek1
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
        if b.onceden_gonderildi or b.gec_basvuru_izni or b.acilis <= b.bugun <= b.kapanis:
            return
        donem = f"{okunur_tarih(b.acilis)} - {okunur_tarih(b.kapanis)}"
        if b.bugun < b.acilis:
            mesaj = f"Başvuru dönemi henüz açılmadı ({donem})."
        else:
            mesaj = f"Başvuru dönemi kapandı ({donem}). Hoca özel izin açarsa başvurabilirsin."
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
                             "bitmediğine hoca bakar.", rutin=True)
        elif self.b.bitis >= self.b.guz_baslangic:
            self._hocaya(20, "Staj güz dersleri başladıktan sonra bitiyor; hoca bakar.")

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
                    f"{gb.tur}'de {etiket(anahtar).lower()} yok. Eksiği tamamlatıp yeniden yükle; formunda "
                    "varsa \"formumda var\" de."
                ), self._ref(gb.tur, anahtar))
            elif deger == "emin_degil":
                if emin_degilse_hocaya:
                    self._hocaya(no, f"{gb.tur}'de {etiket(anahtar).lower()} net görülemedi; hoca bakar.",
                                 self._ref(gb.tur, anahtar))
                else:
                    self._sorun(no, (
                        f"{gb.tur}'de {etiket(anahtar).lower()} net görülemedi. Formunda varsa "
                        "\"formumda var\" de; yoksa tamamlatıp yeniden yükle."
                    ), self._ref(gb.tur, anahtar))

    def k24_isyeri_imza(self) -> None:
        self._imza(24, self.b.ek1, ["isyeri_imzasi", "isyeri_kasesi"], emin_degilse_hocaya=True)

    def k25_ogrenci_imza(self) -> None:
        self._imza(25, self.b.ek1, ["ogrenci_imzasi"], emin_degilse_hocaya=False)
        if self.b.ek1.durum("ogrenci_onay_tarihi") == BOS:
            self._sorun(25, "EK-1'de öğrencinin onay tarihi boş." + YENI_BELGE_YA_DA_DUZELT,
                        self._ref("EK-1", "ogrenci_onay_tarihi"))

    def k26_ucret(self) -> None:
        if self.b.ek1.durum("ucret_aliyor_mu") == BELIRSIZ:
            return
        self._calisti(26)
        if self._ucretli() is None:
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
            self._sorun(27, "EK-1'de ücret aldığını yazdığın için EK-2 ücret formunu da yüklemelisin.",
                        self._ref("EK-2"), duzeltilebilir=False)

    # --- EK-2 ---------------------------------------------------------------------

    def _katki_yok(self) -> bool:
        return self.b.ek2.isaret("katki_talebi_firma_imza_kase") == "yok"

    def k28_ek2_bos(self) -> None:
        self._calisti(28)
        haric = EK2_BOS_KALABILIR | (EK2_KATKI_YOKSA_BOS_KALABILIR if self._katki_yok() else set())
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
            self._hocaya(29, "Firma devlet katkısı istemiyor (katkı kutusu boş); başvuru hocaya işaretli gider.",
                         self._ref("EK-2", "katki_talebi_firma_imza_kase"))
        elif katki == "emin_degil":
            self._hocaya(29, "EK-2'deki katkı kutusunda kaşe ve imza net görülemedi; hoca bakar.",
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
            self._hocaya(31, "Net asgari ücret henüz girilmedi; ücrete hoca bakar.", self._ref("EK-2", "ucret"),
                         rutin=True)
            return
        tutar = tutar_coz(ucret)
        sinir = self.b.net_asgari_ucret * self.b.ucret_alt_sinir_yuzde / 100
        if tutar is None:
            self._hocaya(31, f"Ücret ({ucret}) anlaşılamadı; hoca bakar.", self._ref("EK-2", "ucret"))
        elif float(tutar) < sinir:
            self._hocaya(31, f"Ücret, net asgari ücretin %{self.b.ucret_alt_sinir_yuzde:g}'undan az; hoca bakar.",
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

    def k33_onay(self) -> None:
        if not self.b.onay_kutusu_acik:
            return
        self._calisti(33)
        if not self.b.gecerli_onay:
            self._sorun(33, "EK-3'ü okuyup \"Okudum, onayladım\" kutusunu işaretlemelisin.", duzeltilebilir=False)


# --- biçim yardımcıları -------------------------------------------------------------


def _rakam(deger: str | None) -> str:
    return re.sub(r"\D", "", deger or "").lstrip("0")


def _tamsayi(deger: str | None) -> int | None:
    eslesme = re.search(r"\d+", deger or "")
    return int(eslesme.group()) if eslesme else None


def _ayni_tarih(a: str, b: str) -> bool:
    ta, tb = tarih_coz(a), tarih_coz(b)
    return ta is not None and ta == tb


def telefon_gecerli(deger: str) -> bool:
    """Türkiye telefon numarası: başında 0 ile 11 hane (ya da +90 ile)."""
    rakam = re.sub(r"\D", "", deger)
    if rakam.startswith("90") and len(rakam) == 12:
        rakam = "0" + rakam[2:]
    return len(rakam) == 11 and rakam.startswith("0") and rakam[1] != "0"


def eposta_gecerli(deger: str) -> bool:
    return re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", deger.strip()) is not None


def engelleyenler(sonuclar: list[MaddeSonucu]) -> list[MaddeSonucu]:
    return [s for s in sonuclar if s.sonuc in ENGELLEYEN]

