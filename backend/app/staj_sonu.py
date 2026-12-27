"""Staj sonu: defter, vlog bağlantısı, banka dekontu ve sicil fişi (güncel_ayarlar 11. bölüm).

Akış:
1. Bitiş günü geçince Onaylandı, Büroda ve Stajda olan başvuru "Belgeler bekleniyor" olur.
2. Öğrenci bitiş gününden itibaren defteri (PDF), vlog bağlantısını ve EK-2 verdiyse banka dekontunu
   yükler; son teslim geçse de yükleyebilir. Sicil fişi zarfını elden verir: komisyon (başkan ya da üye) "zarf teslim
   alındı" der ve fişi sisteme yükler. Öğrenci sicil fişini, içeriğini ve 34-37 sonuçlarını görmez.
3. Defter ve sicil fişi arka planda okunur, 34-43 numaralı kontroller çalışır. Defterin sayfa
   sayısını kod sayar (her staj günü için en az bir sayfa); imza ve kaşeye yalnızca ilk, son ve
   rastgele 3 sayfada bakılır (app.okuma.defter). İstenenlerin hepsi gelip öğrencinin düzelteceği
   sorun kalmayınca başvuru "Değerlendirmede" olur.
4. Komisyon defterde düzeltme isteyebilir: başvuru "Belgeler bekleniyor"a döner, öğrenci yeni
   defteri yükleyince istek kapanır.
5. Komisyon stajı değerlendirip kapatır: başarılı (kabul edilen iş günüyle) ya da başarısız. Başvuru
   "Tamamlandı" olur; başarılı stajı danışman görür ve "OBS'ye işlendi" işaretler. Sicil fişindeki
   notların ortalaması (A=4 ... D=1) ve paneldeki geçme sınırı yalnızca öneridir; kararı komisyon verir.

Panelde kapalı olan şart istenmez, maddesi çalışmaz. Dekont okunmaz, hoca bakar. Vlog bağlantısını
sunucu açmaz.
"""

import re
from dataclasses import dataclass, field
from datetime import date, timedelta
from urllib.parse import parse_qs, urlsplit

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app import ayarlar, basvuru_islemleri as bi, belge_dosyasi, saat
from app.basvuru_islemleri import IsKuraliHatasi
from app.ek1_bicim import tarih_bicimi_coz
from app.gecerli import GecerliBelge, gecerli_belge
from app.kontrol_listesi import donem_maddeleri, sart_ile_duranlar
from app.kontroller import ENGELLEYEN, Kontrolcu, MaddeSonucu, etiket
from app.metin import ayni_metin, firma_kelimeleri, tr_kucuk
from app.modeller import Basvuru, BasvuruDurumu, Belge, KontrolSonucuKaydi, Kullanici, OkumaDurumu
from app.okuma.alanlar import SICIL_NOTLARI
from app.okuma.defter import sayfa_sayisi
from app.takvim import takvimi_yukle
from app.tarih import AY_ADLARI, GUN_ADLARI, TakvimEksikHatasi, sayilir_mi

DEFTER, DEKONT, SICIL = "DEFTER", "DEKONT", "SICIL"
TURLER = (DEFTER, DEKONT, SICIL)
OGRENCI_TURLERI = (DEFTER, DEKONT)
ADLAR = {DEFTER: "Staj defteri", DEKONT: "Banka dekontu", SICIL: "Sicil fişi"}

MADDELER = bi.STAJ_SONU_MADDELERI                     # 34-43
SICIL_MADDELERI = frozenset({34, 35, 36, 37})         # öğrenciye hiç gösterilmez
DEFTER_MADDELERI = frozenset({38, 39, 40})            # yüklenen defterdeki sorunlar

STAJDAKILER = {BasvuruDurumu.onaylandi, BasvuruDurumu.buroda, BasvuruDurumu.stajda}
YUKLEME_DURUMLARI = STAJDAKILER | {BasvuruDurumu.belgeler_bekleniyor}
BASKAN_DURUMLARI = YUKLEME_DURUMLARI | {BasvuruDurumu.degerlendirmede}
GORUNEN_DURUMLAR = BASKAN_DURUMLARI | {BasvuruDurumu.tamamlandi}


# --- küçük yardımcılar -----------------------------------------------------------------


def _gun(gun: date) -> str:
    return f"{gun.day} {AY_ADLARI[gun.month - 1]} {gun.year}"


def _birkac(parcalar: list[str], en_cok: int = 8) -> str:
    fazla = len(parcalar) - en_cok
    return ", ".join(parcalar[:en_cok]) + (f" ve {fazla} tane daha" if fazla > 0 else "")


_GUN_ADI = re.compile("|".join(tr_kucuk(g) for g in sorted(GUN_ADLARI, key=len, reverse=True)))


def sayfa_tarihi(metin: str | None) -> date | None:
    """Defterde yazan tarih; yanındaki gün adı ("5 Temmuz 2027 Pazartesi") atılır."""
    if not metin:
        return None
    sade = _GUN_ADI.sub(" ", tr_kucuk(metin))
    return tarih_bicimi_coz(re.sub(r"\s+", " ", sade).strip(" ,()-/"))


def vlog_kimligi(baglanti: str | None) -> str | None:
    """İki yazılışın aynı videoyu gösterip göstermediğini anlamak için sadeleştirilmiş bağlantı."""
    metin = re.sub(r"\s+", "", baglanti or "")
    if not metin:
        return None
    if "://" not in metin:
        metin = "https://" + metin
    try:
        p = urlsplit(metin)
        alan = (p.hostname or "").lower()
    except ValueError:
        return None
    alan = re.sub(r"^(www|m)\.", "", alan)
    yol = p.path.strip("/")
    if alan == "youtu.be":
        return f"youtube:{yol.split('/')[0]}"
    if alan == "youtube.com":
        kimlik = parse_qs(p.query).get("v", [None])[0]
        parcalar = yol.split("/")
        if kimlik is None and len(parcalar) == 2 and parcalar[0] in ("shorts", "embed", "live"):
            kimlik = parcalar[1]
        if kimlik:
            return f"youtube:{kimlik}"
    return f"{alan}/{yol}" + (f"?{p.query}" if p.query else "")


def vlog_adresi_dogrula(baglanti: str) -> str:
    """Öğrencinin yazdığı bağlantı: yalnızca http/https adresi. Sunucu adresi açmaz."""
    metin = baglanti.strip()
    try:
        p = urlsplit(metin)
        gecerli = p.scheme in ("http", "https") and "." in (p.hostname or "") and not p.username
    except ValueError:
        gecerli = False
    if not gecerli or re.search(r"[\s<>\"']", metin):
        raise IsKuraliHatasi(422, "Vlog bağlantısını https:// ile başlayan tam adres olarak yazın.")
    if len(metin) > 500:
        raise IsKuraliHatasi(422, "Bağlantı çok uzun.")
    return metin


# --- istenenler ve hesap ------------------------------------------------------------------


@dataclass(frozen=True)
class Istenen:
    defter: bool
    vlog: bool
    sicil: bool
    dekont: bool            # yalnızca EK-2 verenden


@dataclass
class StajSonu:
    basvuru: Basvuru
    istenen: Istenen
    belgeler: dict[str, Belge]
    son_teslim: date | None
    sicil: GecerliBelge | None
    sonuclar: list[MaddeSonucu] = field(default_factory=list)

    def _engel(self, *nolar: int) -> bool:
        return any(s.no in nolar and s.sonuc in ENGELLEYEN for s in self.sonuclar)

    # "Teslim edilmiş": hatırlatmada artık sayılmaz. Okunmayı bekleyen defter teslim edilmiştir.
    @property
    def defter_teslim(self) -> bool:
        return DEFTER in self.belgeler and not self._engel(38, 39) and self.basvuru.defter_duzeltme is None

    @property
    def vlog_teslim(self) -> bool:
        return bool(self.basvuru.vlog_baglantisi) and not self._engel(40)

    @property
    def sicil_teslim(self) -> bool:
        return self.basvuru.zarf_teslim is not None

    @property
    def dekont_teslim(self) -> bool:
        return DEKONT in self.belgeler

    def _okundu(self, tur: str) -> bool:
        belge = self.belgeler.get(tur)
        return belge is not None and belge.okuma_durumu in (OkumaDurumu.okundu.value, OkumaDurumu.hata.value)

    @property
    def tamam(self) -> bool:
        """Hepsi geldi, okundu ve öğrencinin düzelteceği sorun yok: hoca değerlendirebilir."""
        i = self.istenen
        return ((not i.defter or (self._okundu(DEFTER) and self.defter_teslim))
                and (not i.vlog or self.vlog_teslim)
                and (not i.dekont or self.dekont_teslim)
                and (not i.sicil or self._okundu(SICIL)))

    def eksikler(self) -> list[str]:
        """Öğrencinin henüz vermedikleri (yüklenmiş ama sorunlu olanlar değil)."""
        i, satirlar = self.istenen, []
        if i.defter and DEFTER not in self.belgeler:
            satirlar.append("Staj defteri yüklenmedi.")
        elif i.defter and self.basvuru.defter_duzeltme is not None:
            satirlar.append(f"Komisyon defterde düzeltme istedi: {self.basvuru.defter_duzeltme}")
        if i.vlog and not self.basvuru.vlog_baglantisi:
            satirlar.append("Vlog bağlantısı yazılmadı.")
        if i.sicil and not self.sicil_teslim:
            satirlar.append("Sicil fişi zarfı komisyona teslim edilmedi.")
        if i.dekont and not self.dekont_teslim and not self._engel(42):
            satirlar.append("Banka dekontu yüklenmedi.")
        return satirlar


def istenenler(db: Session, basvuru: Basvuru) -> Istenen:
    d = basvuru.donem_id
    belgeler = bi.gecerli_belgeler(basvuru)
    dekont = False
    if "EK-2" in belgeler and "EK-1" in belgeler and ayarlar.acik_mi(db, d, "banka_dekontu"):
        # Sistemden indirilen formda değerler girilen bilgilerdedir: bi._gecerli onları da alır
        dekont = bi.ucretli_mi(bi._gecerli(db, basvuru, belgeler["EK-1"], bi.belge_esigi(db, basvuru)))
    return Istenen(defter=ayarlar.acik_mi(db, d, "staj_defteri"), vlog=ayarlar.acik_mi(db, d, "vlog"),
                   sicil=ayarlar.acik_mi(db, d, "sicil_fisi"), dekont=dekont)


def staj_gunleri(db: Session, basvuru: Basvuru) -> list[date]:
    """Başvurudaki stajın sayılan günleri; takvimi girilmemişse TakvimEksikHatasi."""
    takvim, sayilan = takvimi_yukle(db), bi.sayilan_gunler(basvuru.cumartesi)
    gunler = [basvuru.baslangic + timedelta(days=n) for n in range((basvuru.bitis - basvuru.baslangic).days + 1)]
    return [g for g in gunler if sayilir_mi(g, takvim, sayilan)]


def hesapla(db: Session, basvuru: Basvuru, bugun: date | None = None) -> StajSonu:
    belgeler = {t: b for t, b in bi.gecerli_belgeler(basvuru).items() if t in TURLER}
    sicil = gecerli_belge(belgeler[SICIL], bi.belge_esigi(db, basvuru)) if SICIL in belgeler else None
    s = StajSonu(basvuru, istenenler(db, basvuru), belgeler, bi.son_teslim_gunu(db, basvuru), sicil)
    s.sonuclar = StajSonuKontrolcu(db, s, bugun or saat.bugun()).calistir()
    return s


# --- kontroller 34-43 ---------------------------------------------------------------------


@dataclass
class _Baglam:
    sartla_duran: frozenset[int]
    # Kontrolcu "sistemde doldurulan form" ayrımı için EK-1/EK-2'ye bakar; staj sonunda yoktur
    ek1: None = None
    ek2: None = None


OGRENCI_ITIRAZI = " Öğrenci defterinde doğru olduğunu, yanlış okunduğunu söylüyor."


class StajSonuKontrolcu(Kontrolcu):
    """Maddenin açık/kapalı hâli ve "sorun olursa" ayarı başvuru kontrolleriyle aynı yerden gelir."""

    def __init__(self, db: Session, s: StajSonu, bugun: date):
        donem_id = s.basvuru.donem_id
        super().__init__(_Baglam(frozenset(sart_ile_duranlar(db, donem_id))), donem_maddeleri(db, donem_id))
        self.db, self.s, self.bugun = db, s, bugun
        self.defter = s.belgeler.get(DEFTER) if s.istenen.defter else None

    def calistir(self) -> list[MaddeSonucu]:
        adimlar = [(43, self.k43_sure)]
        if self.s.sicil is not None and self.s.istenen.sicil:
            adimlar += [(34, self.k34_kimlik), (35, self.k35_notlar), (36, self.k36_amir), (37, self.k37_muhur)]
        if self.defter is not None:
            adimlar += [(38, self.k38_gunler), (39, self.k39_imza_kase), (40, self.k40_son_sayfa)]
        if self.s.istenen.vlog and self.s.basvuru.vlog_baglantisi:
            adimlar.append((41, self.k41_vlog))
        if self.s.istenen.dekont and self.bugun >= self.s.basvuru.bitis:
            adimlar.append((42, self.k42_dekont))
        for no, islev in adimlar:
            if self._acik(no):
                islev()
        return self.sonuclar()

    # --- sicil fişi (34-37): hepsi hocaya düşer, öğrenci görmez ---

    def _sicil_hazir(self, no: int) -> bool:
        sicil = self.s.sicil
        if sicil.okuma_durumu == OkumaDurumu.hata.value or sicil.okunuyor is False:
            self._hocaya(no, "Sicil fişi okunamadı; belgeye bakarak kontrol edin.")
            return False
        return sicil.okunuyor is True

    def k34_kimlik(self) -> None:
        if not self._sicil_hazir(34):
            return
        self._calisti(34)
        sicil, b = self.s.sicil, self.s.basvuru
        ek1_belgesi = bi.gecerli_belgeler(b).get("EK-1")
        ek1 = bi._gecerli(self.db, b, ek1_belgesi, bi.belge_esigi(self.db, b))

        def ek1_deger(alan: str) -> str | None:
            return ek1.deger(alan) if ek1 else None

        def firma_ayni(x: str, y: str) -> bool:
            return ({k.replace("ı", "i") for k in firma_kelimeleri(x)}
                    == {k.replace("ı", "i") for k in firma_kelimeleri(y)})

        def no_ayni(x: str, y: str) -> bool:
            return re.sub(r"\D", "", x) == re.sub(r"\D", "", y)

        def tarih_ayni(x: str, y: str) -> bool:
            return sayfa_tarihi(x) == date.fromisoformat(y)

        for alan, beklenen, ayni in (
            ("ad_soyad", ek1_deger("ad_soyad") or b.ogrenci.ad_soyad, ayni_metin),
            ("ogrenci_no", ek1_deger("ogrenci_no") or b.ogrenci.ogrenci_no, no_ayni),
            ("isletme_adi", ek1_deger("isyeri_adi"), firma_ayni),
            ("staj_baslama", b.baslangic.isoformat(), tarih_ayni),
            ("staj_bitis", b.bitis.isoformat(), tarih_ayni),
        ):
            deger, ad = sicil.deger(alan), tr_kucuk(etiket(alan))
            if not deger:
                self._hocaya(34, f"Sicil fişinde {ad} boş ya da net okunamadı.", self._ref(SICIL, alan))
            elif not beklenen or not ayni(deger, beklenen):
                self._hocaya(34, f"Sicil fişindeki {ad} EK-1'dekiyle aynı değil.", self._ref(SICIL, alan))

    def k35_notlar(self) -> None:
        if not self._sicil_hazir(35):
            return
        self._calisti(35)
        eksik = [a for a in SICIL_NOTLARI
                 if not re.fullmatch(r"[ABCD]", (self.s.sicil.deger(a) or "").strip().upper())]
        if eksik:
            self._hocaya(35, "Sicil fişinde not verilmemiş ya da net okunamadı: "
                         + ", ".join(etiket(a) for a in eksik) + ".", self._ref(SICIL, *eksik))

    def _sicil_isaretleri(self, no: int, alanlar: tuple[str, ...], isaretler: tuple[str, ...]) -> None:
        if not self._sicil_hazir(no):
            return
        self._calisti(no)
        sicil = self.s.sicil
        eksik = [a for a in alanlar if not sicil.deger(a)] + [i for i in isaretler if sicil.isaret(i) == "yok"]
        belirsiz = [i for i in isaretler if sicil.isaret(i) not in ("var", "yok")]
        if eksik:
            self._hocaya(no, "Sicil fişinde görünmüyor: " + ", ".join(etiket(a) for a in eksik) + ".",
                         self._ref(SICIL, *eksik))
        if belirsiz:
            self._hocaya(no, "Sicil fişinde net görülemedi: " + ", ".join(etiket(a) for a in belirsiz) + ".",
                         self._ref(SICIL, *belirsiz))

    def k36_amir(self) -> None:
        self._sicil_isaretleri(36, ("amir_ad", "amir_unvan"), ("amir_kasesi", "amir_imzasi"))

    def k37_muhur(self) -> None:
        self._sicil_isaretleri(37, (), ("fotograf", "ogrenci_isleri_muhru"))

    # --- defter (38-40) ---

    def _sayfalar(self, no: int) -> list[dict] | None:
        """Okunan sayfalar; okuma sürüyorsa None, okunamadıysa madde hocaya düşer."""
        if self.defter.okuma_durumu == OkumaDurumu.hata.value:
            self._hocaya(no, "Staj defteri okunamadı; defteri açıp kontrol edin.")
            return None
        if self.defter.okuma_durumu != OkumaDurumu.okundu.value or self.defter.okuma is None:
            return None
        self._calisti(no)
        return self.defter.okuma.veri["sayfalar"]

    def _defter_sorunu(self, no: int, mesaj: str) -> None:
        """Öğrenci "defterimde doğru, yanlış okunmuş" dediyse karar hocaya kalır."""
        ref = self._ref(DEFTER, f"madde_{no}")
        if f"madde_{no}" in (self.defter.okuma.duzeltmeler or {}):
            self._hocaya(no, mesaj + OGRENCI_ITIRAZI, ref)
        else:
            self._sorun(no, mesaj, ref)

    def k38_gunler(self) -> None:
        try:
            gunler = staj_gunleri(self.db, self.s.basvuru)
        except TakvimEksikHatasi as e:
            self._hocaya(38, str(e))
            return
        # Sayfaları kod sayar (model okumaz); "yanlış okunmuş" denemez. Günlerin tarihleri tek tek
        # eşleştirilmez: model yalnızca örnek sayfalara bakar, gerisini komisyon defteri açıp görür.
        self._calisti(38)
        adet, ref = self.defter.sayfa_sayisi or 0, self._ref(DEFTER, "madde_38")
        if adet < len(gunler):
            self._sorun(38, f"Staj defterinde {adet} sayfa var; {len(gunler)} staj gününün her biri için en az "
                            "bir sayfa olmalı.", ref, duzeltilebilir=False)

    def k39_imza_kase(self) -> None:
        sayfalar = self._sayfalar(39)
        if sayfalar is None:
            return
        eksik, belirsiz, diger = [], [], []
        bakilan = ", ".join(str(s["sayfa"]) for s in sayfalar)
        self._hocaya(39, f"İmza ve kaşeye bakılan sayfalar: {bakilan} (ilk, son ve rastgele seçilenler). "
                         "Diğer sayfalara defteri açıp bakın.", rutin=True)
        for s in sayfalar:
            if s["imza"] == "var" and s["kase"] == "var":
                continue
            if s["tur"] != "gunluk":
                diger.append(str(s["sayfa"]))
            elif "yok" in (s["imza"], s["kase"]):
                eksik.append(str(s["sayfa"]))
            else:
                belirsiz.append(str(s["sayfa"]))
        if eksik:
            self._defter_sorunu(39, f"Staj defterinde işyeri imzası ya da kaşesi olmayan sayfalar: {_birkac(eksik, 30)}.")
        if belirsiz:
            self._hocaya(39, f"Defterde imza ya da kaşenin net görülemediği sayfalar: {_birkac(belirsiz, 30)}.",
                         self._ref(DEFTER, "madde_39"))
        if diger:       # kapak ya da vlog sayfası: imza gerekip gerekmediğine hoca karar verir
            self._hocaya(39, "Günlük olmayan (kapak, vlog) ve imza ya da kaşesi görünmeyen sayfalar: "
                         f"{_birkac(diger, 30)}.", rutin=True)

    def k40_son_sayfa(self) -> None:
        sayfalar = self._sayfalar(40)
        if not sayfalar:
            return
        son, ref = sayfalar[-1], self._ref(DEFTER, "madde_40")
        yok = [ad for ad, eksik in (("vlog bağlantısı", not son["baglanti"]), ("karekod", son["karekod"] == "yok"))
               if eksik]
        if yok:
            self._defter_sorunu(40, f"Defterin son sayfasında {' ve '.join(yok)} yok.")
        if son["karekod"] == "emin_degil":
            self._hocaya(40, "Defterin son sayfasındaki karekod net görülemedi.", ref)
        yazilan = self.s.basvuru.vlog_baglantisi
        if son["baglanti"] and yazilan and vlog_kimligi(son["baglanti"]) != vlog_kimligi(yazilan):
            self._hocaya(40, "Defterin son sayfasındaki vlog bağlantısı öğrencinin yazdığından farklı okundu.", ref)

    # --- vlog, dekont, süre (41-43) ---

    def k41_vlog(self) -> None:
        dakika = ayarlar.deger(self.db, self.s.basvuru.donem_id, "vlog_en_az_dakika")
        self._hocaya(41, f"Vlogu izle: en az {dakika:g} dakika; ilk, orta ve son günden bölümler olmalı.", rutin=True)

    def k42_dekont(self) -> None:
        self._calisti(42)
        if DEKONT not in self.s.belgeler:
            self._sorun(42, "Banka dekontu yüklenmedi.", duzeltilebilir=False)

    def k43_sure(self) -> None:
        son, b = self.s.son_teslim, self.s.basvuru
        if son is None or self.bugun < b.bitis:
            return
        gecti, beklenen = self.bugun > son, False
        if self.s.istenen.defter:
            defterler = sorted((x for x in b.belgeler if x.tur == DEFTER), key=lambda x: x.id)
            gunler = [x.yukleme_gunu or x.yukleme.date() for x in defterler]
            if not gunler:
                beklenen = True
                if gecti:
                    self._hocaya(43, f"Staj defteri son teslim gününe ({_gun(son)}) kadar yüklenmedi.")
            elif gunler[0] > son:
                self._hocaya(43, f"Staj defteri geç yüklendi: {_gun(gunler[0])} (son gün {_gun(son)}).")
            elif gunler[-1] > son:
                self._hocaya(43, f"Staj defteri süresinde yüklendi; düzeltilmiş hâli son günden ({_gun(son)}) "
                                 f"sonra, {_gun(gunler[-1])} tarihinde geldi.")
        if self.s.istenen.sicil:
            if b.zarf_teslim is None:
                beklenen = True
                if gecti:
                    self._hocaya(43, f"Sicil fişi son teslim gününe ({_gun(son)}) kadar teslim edilmedi.")
            elif b.zarf_teslim > son:
                self._hocaya(43, f"Sicil fişi geç teslim edildi: {_gun(b.zarf_teslim)} (son gün {_gun(son)}).")
        if not beklenen and (self.s.istenen.defter or self.s.istenen.sicil):
            self._calisti(43)


# --- kayıt ve durum -----------------------------------------------------------------------


def yeniden_kontrol(db: Session, basvuru: Basvuru, kullanici_id: int | None, neden: str,
                    geri_don: bool = False) -> StajSonu:
    """34-43'ü çalıştırıp kaydeder; hepsi tamamsa başvuruyu "Değerlendirmede"ye geçirir.

    geri_don: yalnızca panelde şart değişince True. Değerlendirmedeki başvuruda yeni şart eksikse
    "Belgeler bekleniyor"a döner."""
    s = hesapla(db, basvuru)
    db.execute(delete(KontrolSonucuKaydi).where(
        KontrolSonucuKaydi.basvuru_id == basvuru.id, KontrolSonucuKaydi.madde_no.in_(MADDELER)))
    for x in s.sonuclar:
        db.add(KontrolSonucuKaydi(
            basvuru_id=basvuru.id, madde_no=x.no, sonuc=x.sonuc, mesaj=x.mesaj, alanlar=x.alanlar,
            duzeltilebilir=x.duzeltilebilir, dikkat=x.dikkat, zaman=saat.simdi(),
        ))
    if basvuru.durum == BasvuruDurumu.belgeler_bekleniyor.value and s.tamam:
        bi.durum_degistir(db, basvuru, BasvuruDurumu.degerlendirmede, kullanici_id,
                          f"{neden} Staj sonu belgeleri tamam.")
    elif geri_don and basvuru.durum == BasvuruDurumu.degerlendirmede.value and not s.tamam:
        bi.durum_degistir(db, basvuru, BasvuruDurumu.belgeler_bekleniyor, kullanici_id,
                          f"{neden} Yeni şart bu başvuruda eksik.")
    db.flush()
    return s


def gunu_gelenleri_isle(db: Session, bugun: date) -> int:
    """Bitiş günü geçen stajları "Belgeler bekleniyor"a alır; son teslimi geçenlerde 43'ü yazar."""
    sayi = 0
    for b in db.scalars(select(Basvuru).where(
            Basvuru.durum.in_([d.value for d in STAJDAKILER]), Basvuru.bitis < bugun).order_by(Basvuru.id)).all():
        bi.durum_degistir(db, b, BasvuruDurumu.belgeler_bekleniyor, None, f"Staj {_gun(b.bitis)} tarihinde bitti.")
        yeniden_kontrol(db, b, None, "Staj bitti.")
        sayi += 1
    for b in db.scalars(select(Basvuru).where(
            Basvuru.durum == BasvuruDurumu.belgeler_bekleniyor.value).order_by(Basvuru.id)).all():
        son = bi.son_teslim_gunu(db, b)
        if son is None or bugun <= son:
            continue
        yazildi = db.scalar(select(KontrolSonucuKaydi.id).where(
            KontrolSonucuKaydi.basvuru_id == b.id, KontrolSonucuKaydi.madde_no == 43).limit(1))
        if yazildi is None:
            yeniden_kontrol(db, b, None, "Son teslim günü geçti.")
    return sayi


def defter_sorunlu(db: Session, basvuru: Basvuru) -> bool:
    """Yüklenen defterde öğrencinin düzelteceği sorun var mı? (Eksik mesajı buna göre gider.)"""
    return db.scalar(select(KontrolSonucuKaydi.id).where(
        KontrolSonucuKaydi.basvuru_id == basvuru.id, KontrolSonucuKaydi.madde_no.in_(DEFTER_MADDELERI),
        KontrolSonucuKaydi.sonuc.in_(ENGELLEYEN)).limit(1)) is not None


# --- öğrencinin işlemleri -------------------------------------------------------------------


def _yukleme_acik(basvuru: Basvuru) -> None:
    durum = BasvuruDurumu(basvuru.durum)
    if durum == BasvuruDurumu.degerlendirmede:
        raise IsKuraliHatasi(409, "Staj sonu belgeleriniz değerlendirmede; artık değişiklik yapamazsınız.")
    if durum not in YUKLEME_DURUMLARI:
        raise IsKuraliHatasi(409, "Staj sonu belgeleri onaylanan staj bitince yüklenir.")
    if saat.bugun() < basvuru.bitis:
        raise IsKuraliHatasi(409, "Staj sonu belgelerini stajın bittiği günden "
                                  f"({_gun(basvuru.bitis)}) itibaren yükleyebilirsiniz.")


def yuklenebilir_mi(db: Session, basvuru: Basvuru, tur: str) -> None:
    _yukleme_acik(basvuru)
    istenen = istenenler(db, basvuru)
    if tur == DEFTER and not istenen.defter:
        raise IsKuraliHatasi(409, "Bu dönemde staj defteri istenmiyor.")
    if tur == DEKONT and not istenen.dekont:
        raise IsKuraliHatasi(409, "Banka dekontu yalnızca EK-2 veren öğrenciden istenir.")


def en_cok_mb(db: Session, basvuru: Basvuru, tur: str) -> float:
    return ayarlar.deger(db, basvuru.donem_id, "defter_en_buyuk_mb" if tur == DEFTER else "en_buyuk_dosya_mb")


def _dosya_denetle(tur: str, icerik: bytes) -> tuple[str, str, int | None]:
    """(MIME türü, uzantı, defterin sayfa sayısı). Defter yalnızca PDF olabilir."""
    mime, uzanti = belge_dosyasi.tur_bul(icerik)
    if tur != DEFTER:
        return mime, uzanti, None
    if mime != "application/pdf":
        raise IsKuraliHatasi(415, "Staj defterinizi tek bir PDF dosyası olarak yükleyin.")
    sayfa = sayfa_sayisi(icerik)
    if not sayfa:
        raise IsKuraliHatasi(422, "PDF açılamadı ya da parolalı; dosyayı yeniden oluşturup yükleyin.")
    return mime, uzanti, sayfa


def belge_ekle(db: Session, basvuru: Basvuru, kullanici: Kullanici, tur: str, icerik: bytes,
               ozgun_ad: str | None) -> Belge:
    """Belgeyi saklar ve kontrolleri çalıştırır. EK-3 onayına dokunmaz. Dekont okunmaz."""
    mime, uzanti, sayfa = _dosya_denetle(tur, icerik)
    belge = Belge(
        basvuru_id=basvuru.id, tur=tur, dosya_adi=belge_dosyasi.kaydet(icerik, uzanti),
        ozgun_ad=belge_dosyasi.ozgun_ad_temizle(ozgun_ad), ozet=belge_dosyasi.ozet(icerik), mime_turu=mime,
        boyut=len(icerik), yukleyen_id=kullanici.id, yukleme=saat.simdi(), yukleme_gunu=saat.bugun(),
        sayfa_sayisi=sayfa,
        okuma_durumu=OkumaDurumu.okundu.value if tur == DEKONT else OkumaDurumu.sirada.value,
    )
    db.add(belge)
    db.flush()
    db.refresh(basvuru, ["belgeler"])
    if tur == DEFTER and basvuru.defter_duzeltme is not None:
        bi.islem_yaz(db, "defter_duzeltme_kapandi", kullanici_id=kullanici.id, basvuru_id=basvuru.id,
                     belge_id=belge.id, eski=basvuru.defter_duzeltme, neden="Öğrenci yeni defteri yükledi.")
        basvuru.defter_duzeltme = basvuru.defter_duzeltme_zamani = None
    bi.islem_yaz(db, "belge_yuklendi", kullanici_id=kullanici.id, basvuru_id=basvuru.id, belge_id=belge.id,
                 yeni=tur, ayrinti={"boyut": len(icerik), "tur": mime, "sayfa": sayfa})
    yeniden_kontrol(db, basvuru, kullanici.id, f"{ADLAR[tur]} yüklendi.")
    return belge


def vlog_yaz(db: Session, basvuru: Basvuru, ogrenci: Kullanici, baglanti: str) -> None:
    _yukleme_acik(basvuru)
    if not istenenler(db, basvuru).vlog:
        raise IsKuraliHatasi(409, "Bu dönemde vlog istenmiyor.")
    yeni = vlog_adresi_dogrula(baglanti)
    if yeni == basvuru.vlog_baglantisi:
        return
    bi.islem_yaz(db, "vlog_baglantisi", kullanici_id=ogrenci.id, basvuru_id=basvuru.id,
                 eski=basvuru.vlog_baglantisi, yeni=yeni)
    basvuru.vlog_baglantisi = yeni
    yeniden_kontrol(db, basvuru, ogrenci.id, "Vlog bağlantısı yazıldı.")


def defter_itirazi(db: Session, basvuru: Basvuru, ogrenci: Kullanici, madde: int, itiraz: bool) -> None:
    """Öğrenci "defterimde doğru, yanlış okunmuş" der; madde engel olmaktan çıkar, hocaya işaretli düşer."""
    _yukleme_acik(basvuru)
    belge = bi.gecerli_belgeler(basvuru).get(DEFTER)
    if belge is None or belge.okuma is None:
        raise IsKuraliHatasi(409, "Staj defteri henüz okunmadı.")
    duzeltmeler, anahtar = dict(belge.okuma.duzeltmeler or {}), f"madde_{madde}"
    if itiraz:
        sonuc = next((s for s in hesapla(db, basvuru).sonuclar if s.no == madde), None)
        if (madde not in DEFTER_MADDELERI or sonuc is None or sonuc.sonuc not in ENGELLEYEN
                or not sonuc.duzeltilebilir):
            raise IsKuraliHatasi(422, "Bu sorun için \"yanlış okunmuş\" denemez; defteri düzeltip yeniden yükleyin.")
        duzeltmeler[anahtar] = {"deger": "var", "zaman": saat.simdi().isoformat()}
    else:
        duzeltmeler.pop(anahtar, None)
    belge.okuma.duzeltmeler = duzeltmeler
    bi.islem_yaz(db, "defter_itirazi" if itiraz else "defter_itirazi_geri_alindi", kullanici_id=ogrenci.id,
                 basvuru_id=basvuru.id, belge_id=belge.id, yeni=str(madde))
    yeniden_kontrol(db, basvuru, ogrenci.id, "Öğrenci defterin yanlış okunduğunu söyledi." if itiraz
                    else "Öğrenci \"yanlış okunmuş\" işaretini geri aldı.")


# --- komisyonun işlemleri -------------------------------------------------------------------


def _sicil_acik(db: Session, basvuru: Basvuru) -> None:
    if BasvuruDurumu(basvuru.durum) not in BASKAN_DURUMLARI or saat.bugun() < basvuru.bitis:
        raise IsKuraliHatasi(409, "Sicil fişi onaylanan staj bitince teslim alınır.")
    if not istenenler(db, basvuru).sicil:
        raise IsKuraliHatasi(409, "Bu dönemde sicil fişi istenmiyor.")


def zarf_isaretle(db: Session, basvuru: Basvuru, kullanici: Kullanici, gun: date | None) -> None:
    """Zarfın teslim alındığı gün. None: yanlış işareti geri alır (fiş yüklenmediyse)."""
    _sicil_acik(db, basvuru)
    if gun is None and SICIL in bi.gecerli_belgeler(basvuru):
        raise IsKuraliHatasi(409, "Sicil fişi yüklendi; teslim işareti kaldırılamaz, yalnızca günü değişir.")
    if gun is not None and not basvuru.baslangic <= gun <= saat.bugun():
        raise IsKuraliHatasi(422, "Teslim günü staj başlangıcından önce ya da bugünden sonra olamaz.")
    if gun == basvuru.zarf_teslim:
        return
    bi.islem_yaz(db, "zarf_teslim", kullanici_id=kullanici.id, basvuru_id=basvuru.id,
                 eski=basvuru.zarf_teslim, yeni=gun)
    basvuru.zarf_teslim = gun
    yeniden_kontrol(db, basvuru, kullanici.id, "Sicil fişi zarfı teslim alındı." if gun else "Zarf işareti kaldırıldı.")


def defter_duzeltme_iste(db: Session, basvuru: Basvuru, kullanici: Kullanici, gerekce: str) -> None:
    """Komisyon defterde düzeltme ister; başvuru "Belgeler bekleniyor"a döner, öğrenci yeniden yükler."""
    durum = BasvuruDurumu(basvuru.durum)
    if durum not in (BasvuruDurumu.belgeler_bekleniyor, BasvuruDurumu.degerlendirmede):
        raise IsKuraliHatasi(409, "Defterde düzeltme, staj sonu belgeleri beklenirken ya da değerlendirmedeyken istenir.")
    if DEFTER not in bi.gecerli_belgeler(basvuru):
        raise IsKuraliHatasi(409, "Öğrenci henüz defter yüklemedi.")
    gerekce = (gerekce or "").strip()
    if not gerekce:
        raise IsKuraliHatasi(422, "Neyin düzeltileceğini yazın; öğrenci bunu görecek.")
    bi.islem_yaz(db, "defter_duzeltme_istendi", kullanici_id=kullanici.id, basvuru_id=basvuru.id,
                 eski=basvuru.defter_duzeltme, yeni=gerekce[:500])
    basvuru.defter_duzeltme, basvuru.defter_duzeltme_zamani = gerekce, saat.simdi()
    if durum == BasvuruDurumu.degerlendirmede:
        bi.durum_degistir(db, basvuru, BasvuruDurumu.belgeler_bekleniyor, kullanici.id,
                          f"Komisyon defterde düzeltme istedi: {gerekce}")
    yeniden_kontrol(db, basvuru, kullanici.id, "Komisyon defterde düzeltme istedi.")


SONUCLAR = ("basarili", "basarisiz")
NOT_PUANI = {"A": 4, "B": 3, "C": 2, "D": 1}
VARSAYILAN_GECME_ORTALAMASI = 2


def gecme_ortalamasi(db: Session, donem_id: int) -> float:
    try:
        return float(ayarlar.deger(db, donem_id, "sicil_gecme_ortalama"))
    except (ayarlar.AyarBulunamadi, TypeError, ValueError):
        return float(VARSAYILAN_GECME_ORTALAMASI)


def sicil_puani(db: Session, basvuru: Basvuru) -> dict | None:
    """Sicil fişindeki beş notun ortalaması (A=4, B=3, C=2, D=1). Not eksikse ortalama hesaplanmaz.
    Yalnızca komisyona gösterilir; geçme sınırı paneldendir, karar komisyonundur."""
    belge = bi.gecerli_belgeler(basvuru).get(SICIL)
    if belge is None or belge.okuma is None:
        return None
    gb = gecerli_belge(belge, bi.belge_esigi(db, basvuru))
    notlar = {a: (gb.deger(a) or "").strip().upper() for a in SICIL_NOTLARI}
    puanlar = [NOT_PUANI.get(n) for n in notlar.values()]
    sinir = gecme_ortalamasi(db, basvuru.donem_id)
    if None in puanlar:
        return {"notlar": notlar, "ortalama": None, "sinir": sinir, "geciyor": None}
    ortalama = round(sum(puanlar) / len(puanlar), 2)
    return {"notlar": notlar, "ortalama": ortalama, "sinir": sinir, "geciyor": ortalama >= sinir}


def staj_sonucu_ver(db: Session, basvuru: Basvuru, kullanici: Kullanici, sonuc: str,
                    kabul_gun: int | None, notu: str | None) -> None:
    """Komisyon stajı kapatır. Başarılıda kabul edilen iş günü, başarısızda gerekçe zorunludur."""
    if basvuru.durum != BasvuruDurumu.degerlendirmede.value:
        raise IsKuraliHatasi(409, "Staj, belgeleri tamamlanıp \"Değerlendirmede\" olunca kapatılır.")
    if sonuc not in SONUCLAR:
        raise IsKuraliHatasi(422, "Sonuç basarili ya da basarisiz olmalı.")
    notu = (notu or "").strip() or None
    if sonuc == "basarili":
        if not kabul_gun or kabul_gun < 1:
            raise IsKuraliHatasi(422, "Kabul edilen iş günü sayısını yazın.")
        try:
            en_cok = len(staj_gunleri(db, basvuru))
        except TakvimEksikHatasi:
            en_cok = None
        if en_cok is not None and kabul_gun > en_cok:
            raise IsKuraliHatasi(422, f"Kabul edilen gün, stajın {en_cok} iş gününden fazla olamaz.")
    else:
        kabul_gun = None
        if not notu:
            raise IsKuraliHatasi(422, "Başarısız sayarken gerekçe yazmalısınız; öğrenci bunu görecek.")
    basvuru.staj_sonucu, basvuru.kabul_gun, basvuru.sonuc_notu = sonuc, kabul_gun, notu
    basvuru.sonuc_zamani, basvuru.sonuc_veren_id = saat.simdi(), kullanici.id
    metin = (f"Staj başarılı; {kabul_gun} iş günü kabul edildi." if sonuc == "basarili"
             else "Staj başarısız sayıldı.")
    bi.durum_degistir(db, basvuru, BasvuruDurumu.tamamlandi, kullanici.id, metin + (f" Not: {notu}" if notu else ""))


def sonuc_bilgisi(basvuru: Basvuru) -> dict | None:
    if basvuru.staj_sonucu is None:
        return None
    return {"sonuc": basvuru.staj_sonucu, "kabul_gun": basvuru.kabul_gun, "notu": basvuru.sonuc_notu,
            "zaman": basvuru.sonuc_zamani}


def sicil_yuklenebilir_mi(db: Session, basvuru: Basvuru) -> None:
    _sicil_acik(db, basvuru)
    if basvuru.zarf_teslim is None:
        raise IsKuraliHatasi(409, "Önce zarfın teslim alındığı günü işaretle.")


# --- ekran verisi ---------------------------------------------------------------------------


def _belge(belge: Belge | None) -> dict | None:
    if belge is None:
        return None
    return {**bi.belge_bilgisi(belge), "mime_turu": belge.mime_turu, "sayfa_sayisi": belge.sayfa_sayisi}


def bilgi(db: Session, basvuru: Basvuru) -> dict | None:
    """Öğrencinin "Staj sonu" sayfası. Sicil fişinden yalnızca zarfın teslim günü görünür."""
    durum = BasvuruDurumu(basvuru.durum)
    if durum not in GORUNEN_DURUMLAR:
        return None
    s = hesapla(db, basvuru)
    defter, i = s.belgeler.get(DEFTER), s.istenen
    duzeltmeler = (defter.okuma.duzeltmeler or {}) if defter and defter.okuma else {}
    try:
        gun_sayisi = len(staj_gunleri(db, basvuru))
    except TakvimEksikHatasi:
        gun_sayisi = None
    return {
        "yuklenebilir": durum in YUKLEME_DURUMLARI and saat.bugun() >= basvuru.bitis,
        "son_teslim": s.son_teslim,
        "gecikti": s.son_teslim is not None and saat.bugun() > s.son_teslim,
        "kalan_gun": None if s.son_teslim is None else (s.son_teslim - saat.bugun()).days,
        "bugun": saat.bugun(),
        "staj_gunu": gun_sayisi,
        "defter": {"istenir": i.defter, "belge": _belge(defter), "teslim": s.defter_teslim,
                   "itirazlar": sorted(int(k.removeprefix("madde_")) for k in duzeltmeler),
                   "en_cok_mb": en_cok_mb(db, basvuru, DEFTER)},
        "vlog": {"istenir": i.vlog, "baglanti": basvuru.vlog_baglantisi, "teslim": s.vlog_teslim,
                 "en_az_dakika": ayarlar.deger(db, basvuru.donem_id, "vlog_en_az_dakika")},
        "dekont": {"istenir": i.dekont, "belge": _belge(s.belgeler.get(DEKONT)), "teslim": s.dekont_teslim},
        "sicil": {"istenir": i.sicil, "zarf_teslim": basvuru.zarf_teslim},
        "duzeltme": None if basvuru.defter_duzeltme is None else {
            "gerekce": basvuru.defter_duzeltme, "zaman": basvuru.defter_duzeltme_zamani},
        "sonuc": sonuc_bilgisi(basvuru),
    }


def sicil_bilgisi(db: Session, basvuru: Basvuru) -> dict:
    """Sicil fişinin belgesi ve okunanları; yalnızca komisyona (başkan ve üye) gönderilir."""
    belge = bi.gecerli_belgeler(basvuru).get(SICIL)
    gb = gecerli_belge(belge, bi.belge_esigi(db, basvuru)) if belge else None
    return {
        "belge": _belge(belge),
        "islem_acik": (BasvuruDurumu(basvuru.durum) in BASKAN_DURUMLARI and saat.bugun() >= basvuru.bitis
                       and istenenler(db, basvuru).sicil),
        "okunabildi": gb.okunuyor if gb else None,
        "alanlar": [{"alan": a.anahtar, "etiket": etiket(a.anahtar), "deger": a.deger} for a in gb.alanlar.values()]
        if gb else [],
        "isaretler": [{"alan": i.anahtar, "etiket": etiket(i.anahtar), "deger": i.deger}
                      for i in gb.isaretler.values()] if gb else [],
        "puan": sicil_puani(db, basvuru),
    }
