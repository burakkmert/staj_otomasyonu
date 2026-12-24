"""Başvurunun iş kuralları: günler, belge, düzeltme, EK-3, onay, gönderim ve durum.

Uç noktalar (app.basvuru_api) yalnızca bu fonksiyonları çağırır. Her değişiklikten sonra
kontroller yeniden çalışır ve başvurunun durumu yeniden hesaplanır. Her durum geçişi,
yükleme, düzeltme ve onay işlem kaydına kim, ne zaman, neden bilgisiyle yazılır.
"""

from dataclasses import dataclass, field
from datetime import date

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app import ayarlar, saat, sifreleme
from app.gecerli import AYNI, BELIRSIZ, FARKLI, GecerliBelge, gecerli_belge, gun_sayisi_coz, staj_adi_coz
from app.kontrol_listesi import donem_maddeleri, sart_ile_duranlar
from app.kontroller import ENGELLEYEN, Baglam, Kontrolcu, MaddeSonucu
from app.modeller import (
    OGRENCIDE_DURUMLAR,
    AkademikTakvim,
    Basvuru,
    BasvuruDurumu,
    Belge,
    BelgeResmi,
    Donem,
    IslemKaydi,
    KontrolSonucuKaydi,
    Kullanici,
    Onay,
    StajTuru,
)
from app.takvim import bahar_butunlemesi_son_gun, takvimi_yukle
from app.tarih import (
    HAFTA_ICI,
    HAFTA_ICI_VE_CUMARTESI,
    PAZARTESI,
    TakvimEksikHatasi,
    bitis_hesapla,
    gec_basvuru_mu,
    son_teslim,
    yaz_baslangic_kontrol,
)


class IsKuraliHatasi(Exception):
    """Öğrencinin isteği kurala uymuyor; mesaj öğrenciye gösterilir."""

    def __init__(self, durum_kodu: int, mesaj: str, ayrinti: dict | None = None):
        self.durum_kodu = durum_kodu
        self.ayrinti = ayrinti or {}
        super().__init__(mesaj)


BELGE_TURLERI = ("EK-1", "EK-2")
STAJ_SONU_MADDELERI = tuple(range(34, 44))

# EK-3 sütunları (güncel_ayarlar 6. bölüm). A (sıra no) Excel alınırken verilir.
EK3_OGRENCI = [
    ("B", "Adı soyadı", "EK-1", "ad_soyad"),
    ("C", "T.C. kimlik no", "EK-1", "tc_kimlik_no"),
    ("D", "Bölümü", "EK-1", "bolum"),
    ("E", "Öğrenci numarası", "EK-1", "ogrenci_no"),
    ("F", "Cep telefonu", "EK-1", "telefon"),
    ("G", "Doğum tarihi", "EK-1", "dogum_tarihi"),
    ("H", "Cumartesi dahil mi", "EK-1", "cumartesi"),
    ("I", "Başlangıç tarihi", "EK-1", "staj_baslama"),
    ("J", "Bitiş tarihi", "EK-1", "staj_bitis"),
    ("K", "Gün sayısı", "EK-1", "gun_sayisi"),
    ("L", "E-posta", "EK-1", "eposta"),
    ("M", "Stajın adı", "EK-1", "staj_adi"),
]
# Yalnızca ücretli stajda; ücretsiz stajda işletme bölümü yoktur.
EK3_ISLETME = [
    ("N", "İşletme adı", "EK-1", "isyeri_adi"),
    ("O", "İşletme adresi", "EK-2", "firma_adresi"),
    ("P", "Çalışan sayısı", "EK-1", "calisan_sayisi"),
    ("Q", "İlgili kişi telefonu", "EK-1", "yetkili_telefon"),
    ("R", "Vergi numarası", "EK-2", "vergi_no"),
    ("S", "Vergi dairesi", "EK-2", "vergi_dairesi"),
    ("T", "Banka adı", "EK-2", "banka_sube"),
    ("U", "IBAN", "EK-2", "iban"),
]

DURUM_METINLERI = {
    "taslak": "Taslak", "eksik_var": "Eksik var", "onay_bekliyor": "Onay bekliyor",
    "komisyonda": "Komisyonda", "duzeltme_istendi": "Düzeltme istendi", "onaylandi": "Onaylandı",
    "buroda": "Büroda", "stajda": "Stajda", "belgeler_bekleniyor": "Belgeler bekleniyor",
    "degerlendirmede": "Değerlendirmede", "tamamlandi": "Tamamlandı", "reddedildi": "Reddedildi",
    "iptal": "İptal",
}


# --- işlem kaydı ------------------------------------------------------------------


def islem_yaz(
    db: Session, islem: str, *, kullanici_id: int | None, basvuru_id: int | None = None,
    belge_id: int | None = None, eski=None, yeni=None, neden: str | None = None, ayrinti=None,
) -> None:
    db.add(IslemKaydi(
        kullanici_id=kullanici_id, basvuru_id=basvuru_id, belge_id=belge_id, islem=islem,
        eski=None if eski is None else str(eski)[:100], yeni=None if yeni is None else str(yeni)[:100],
        neden=neden, ayrinti=ayrinti, zaman=saat.simdi(),
    ))


# --- dönem ve günler ----------------------------------------------------------------


def yaz_donemi(db: Session, yil: int) -> Donem:
    donem = db.scalar(select(Donem).where(Donem.yil == yil, Donem.staj_turu == StajTuru.yaz))
    if donem is None:
        raise IsKuraliHatasi(422, f"{yil} yaz stajı dönemi tanımlı değil.")
    return donem


def akademik_yil(yil: int) -> str:
    return f"{yil - 1}-{yil}"


def sayilan_gunler(cumartesi: bool) -> frozenset[int]:
    return HAFTA_ICI_VE_CUMARTESI if cumartesi else HAFTA_ICI


def gunleri_hesapla(db: Session, donem: Donem, baslangic: date, cumartesi: bool) -> tuple[date, bool]:
    """Başlangıç gününü sabit kurallara göre kontrol eder, bitişi hesaplar.

    Döner: (bitiş, pazartesi dışı mı). Hafta sonu, tatil, bütünleme bitmeden başlangıç gibi
    durumlarda hata verir; hata uygun ilk günü söyler. Pazartesi dışı gün hata değildir:
    öğrenci sebep yazar, kararı komisyon verir.
    """
    takvim = takvimi_yukle(db)
    butunleme = bahar_butunlemesi_son_gun(db, akademik_yil(donem.yil))
    if butunleme is None:
        raise IsKuraliHatasi(422, "Bahar bütünlemesinin tarihi takvimde yok; staj günü seçilemez.")
    try:
        sonuc = yaz_baslangic_kontrol(baslangic, butunleme, takvim, sayilan_gunler(cumartesi))
        engel = [s for s in sonuc.sorunlar if s.basvuru_durur]
        if engel:
            uygun = engel[0].uygun_ilk_gun
            raise IsKuraliHatasi(422, engel[0].mesaj, {
                "kod": engel[0].kod, "uygun_ilk_gun": uygun.isoformat() if uygun else None,
            })
        gun_sayisi = ayarlar.deger(db, donem.id, "staj_suresi_is_gunu")
        bitis = bitis_hesapla(baslangic, takvim, sayilan_gunler(cumartesi), gun_sayisi)
    except TakvimEksikHatasi as e:
        raise IsKuraliHatasi(422, str(e)) from None
    return bitis, baslangic.weekday() != PAZARTESI


def _sebep(baslangic: date, sebep: str | None) -> str | None:
    """Pazartesi dışı başlangıçta sebep zorunludur; pazartesi başlayan stajda sebep tutulmaz."""
    sebep = (sebep or "").strip()
    if baslangic.weekday() == PAZARTESI:
        return None
    if not sebep:
        raise IsKuraliHatasi(422, "Staj pazartesi başlamıyor. Sebebini yazman gerekiyor; kararı komisyon verir.",
                             {"kod": "sebep_gerekli"})
    return sebep[:500]


def basvuru_olustur(
    db: Session, ogrenci: Kullanici, staj_turu: str, kacinci_staj: int, baslangic: date, cumartesi: bool,
    baslangic_sebebi: str | None = None,
) -> Basvuru:
    if staj_turu == StajTuru.donem_ici.value:
        raise IsKuraliHatasi(422, "Dönem içi staj başvurusu henüz açık değil.")
    if staj_turu != StajTuru.yaz.value:
        raise IsKuraliHatasi(422, "Staj türü yaz ya da dönem içi olmalı.")
    if ogrenci.profil_eksik:
        raise IsKuraliHatasi(409, "Önce ad soyad, öğrenci numarası ve telefon bilgilerinizi doldurun.")
    donem = yaz_donemi(db, baslangic.year)
    _kacinci_kontrol(db, donem, kacinci_staj)
    bitis, _ = gunleri_hesapla(db, donem, baslangic, cumartesi)
    sebep = _sebep(baslangic, baslangic_sebebi)
    basvuru = Basvuru(
        donem_id=donem.id, ogrenci_id=ogrenci.id, staj_turu=staj_turu, kacinci_staj=kacinci_staj,
        baslangic=baslangic, bitis=bitis, cumartesi=cumartesi, durum=BasvuruDurumu.taslak.value,
        baslangic_sebebi=sebep,
    )
    db.add(basvuru)
    db.flush()
    islem_yaz(db, "basvuru_olusturuldu", kullanici_id=ogrenci.id, basvuru_id=basvuru.id,
              yeni=BasvuruDurumu.taslak.value, neden=sebep and f"Pazartesi dışı başlangıç sebebi: {sebep}",
              ayrinti={"baslangic": baslangic.isoformat(), "bitis": bitis.isoformat(), "cumartesi": cumartesi})
    yeniden_kontrol(db, basvuru, ogrenci.id, "Başvuru oluşturuldu.")
    return basvuru


def guz_baslangici(db: Session, yil: int) -> date | None:
    """yil yazından sonraki güz yarıyılının başladığı gün (akademik takvimde yoksa None)."""
    return db.scalar(select(AkademikTakvim.baslangic).where(
        AkademikTakvim.akademik_yil == f"{yil}-{yil + 1}", AkademikTakvim.olay == "guz_yariyili"))


def son_teslim_gunu(db: Session, basvuru: Basvuru) -> date | None:
    """Defter ve sicil fişinin son teslim günü (güncel_ayarlar 11. bölüm): yaz stajında güz yarıyılının
    başladığı günden, dönem içi stajda stajın bittiği günden teslim süresi kadar gün sonra.
    Güz yarıyılı takvimde yoksa hesaplanamaz (None)."""
    sure = ayarlar.deger(db, basvuru.donem_id, "teslim_suresi_gun")
    if basvuru.staj_turu == StajTuru.donem_ici.value:
        return son_teslim(basvuru.bitis, sure)
    guz = guz_baslangici(db, basvuru.donem.yil)
    return None if guz is None else son_teslim(guz, sure)


def gec_basvuru(db: Session, basvuru: Basvuru) -> bool:
    """EK-1 staj başlangıcından en az N gün önce yüklenmedi mi? EK-1 yoksa bugüne göre bakılır.
    Gönderim engellenmez; öğrenci "Stajınız geçersiz sayılabilir" uyarısını görür."""
    ek1 = gecerli_belgeler(basvuru).get("EK-1")
    gun = ek1.yukleme_gunu if ek1 is not None and ek1.yukleme_gunu else None
    if gun is None:
        if basvuru.gonderim_zamani is not None:
            return False
        gun = saat.bugun()
    return gec_basvuru_mu(gun, basvuru.baslangic, ayarlar.deger(db, basvuru.donem_id, "teslim_en_az_gun_once"))


def hoca_notu(db: Session, basvuru: Basvuru) -> str | None:
    """Hoca düzeltme istediyse ya da reddettiyse yazdığı gerekçe (öğrenci ekranında görünür)."""
    if basvuru.durum not in (BasvuruDurumu.duzeltme_istendi.value, BasvuruDurumu.reddedildi.value):
        return None
    return db.scalar(select(IslemKaydi.neden).where(
        IslemKaydi.basvuru_id == basvuru.id, IslemKaydi.islem == "durum", IslemKaydi.yeni == basvuru.durum,
    ).order_by(IslemKaydi.id.desc()).limit(1))


def _kacinci_kontrol(db: Session, donem: Donem, kacinci: int) -> None:
    en_cok = ayarlar.deger(db, donem.id, "zorunlu_staj_sayisi")
    if not 1 <= kacinci <= en_cok:
        raise IsKuraliHatasi(422, f"Kaçıncı staj 1 ile {en_cok} arasında olmalı.")


def gunleri_degistir(
    db: Session, basvuru: Basvuru, ogrenci: Kullanici, kacinci_staj: int, baslangic: date, cumartesi: bool,
    baslangic_sebebi: str | None = None,
) -> Basvuru:
    _degistirilebilir_mi(basvuru)
    donem = basvuru.donem
    if baslangic.year != donem.yil:
        donem = yaz_donemi(db, baslangic.year)
    _kacinci_kontrol(db, donem, kacinci_staj)
    bitis, _ = gunleri_hesapla(db, donem, baslangic, cumartesi)
    sebep = _sebep(baslangic, baslangic_sebebi)
    eski = f"{basvuru.baslangic.isoformat()} {basvuru.bitis.isoformat()} cmt:{basvuru.cumartesi}"
    basvuru.donem_id, basvuru.kacinci_staj = donem.id, kacinci_staj
    basvuru.baslangic, basvuru.bitis, basvuru.cumartesi = baslangic, bitis, cumartesi
    basvuru.baslangic_sebebi = sebep
    db.flush()
    db.refresh(basvuru, ["donem"])
    islem_yaz(db, "gunler_degisti", kullanici_id=ogrenci.id, basvuru_id=basvuru.id, eski=eski,
              yeni=f"{baslangic.isoformat()} {bitis.isoformat()} cmt:{cumartesi}",
              neden=sebep and f"Pazartesi dışı başlangıç sebebi: {sebep}")
    onay_sifirla(db, basvuru, ogrenci.id, "Staj günleri değişti.")
    from app.formlar.islemler import bilgiler_degisince

    bilgiler_degisince(db, basvuru, ogrenci.id, "Staj günleri değişti.")
    yeniden_kontrol(db, basvuru, ogrenci.id, "Staj günleri değişti.")
    return basvuru


def _degistirilebilir_mi(basvuru: Basvuru) -> None:
    if BasvuruDurumu(basvuru.durum) not in OGRENCIDE_DURUMLAR:
        raise IsKuraliHatasi(409, "Başvurunuz gönderildi; artık değişiklik yapamazsınız.")


# --- belgeler ---------------------------------------------------------------------


def gecerli_belgeler(basvuru: Basvuru) -> dict[str, Belge]:
    """Her türde son yüklenen belge geçerlidir; eskiler silinmez."""
    sonuc: dict[str, Belge] = {}
    for belge in sorted(basvuru.belgeler, key=lambda b: b.id):
        sonuc[belge.tur] = belge
    return sonuc


def belge_bilgisi(belge: Belge | None) -> dict | None:
    """Belgenin ekranda görünen bilgisi (okunanlar hariç)."""
    if belge is None:
        return None
    return {
        "id": belge.id, "tur": belge.tur, "ad": belge.ozgun_ad, "yukleme": belge.yukleme,
        "okuma_durumu": belge.okuma_durumu, "okuma_hatasi": None if belge.okuma_durumu != "hata" else belge.okuma_hatasi,
        "sonraki_deneme": belge.sonraki_deneme,
    }


def belge_ekle(
    db: Session, basvuru: Basvuru, ogrenci: Kullanici, tur: str, dosya_adi: str, ozgun_ad: str | None,
    ozet: str, mime: str, boyut: int, resimler: list[dict] | None = None,
    form_surumu: int | None = None, form_kimligi: str | None = None,
) -> Belge:
    """resimler: PDF içinde ayrı resim olarak eklenmiş görüntüler (app.pdf_inceleme); None: incelenmedi.
    form_surumu: belgenin doğrulanacağı, sistemde indirilmiş form sürümü (app.formlar.islemler)."""
    belge = Belge(
        basvuru_id=basvuru.id, tur=tur, dosya_adi=dosya_adi, ozgun_ad=ozgun_ad, ozet=ozet,
        mime_turu=mime, boyut=boyut, yukleyen_id=ogrenci.id, yukleme=saat.simdi(), yukleme_gunu=saat.bugun(),
        okuma_durumu="sirada", pdf_incelendi=resimler is not None, form_surumu=form_surumu,
        form_kimligi=form_kimligi,
    )
    db.add(belge)
    db.flush()
    for r in resimler or []:
        db.add(BelgeResmi(belge_id=belge.id, sayfa=r["sayfa"], ozet=r["ozet"], oran=r["oran"]))
    db.flush()
    db.refresh(basvuru, ["belgeler"])
    islem_yaz(db, "belge_yuklendi", kullanici_id=ogrenci.id, basvuru_id=basvuru.id, belge_id=belge.id,
              yeni=tur, ayrinti={"boyut": boyut, "tur": mime, "form_surumu": form_surumu, "kimlik": form_kimligi})
    onay_sifirla(db, basvuru, ogrenci.id, f"{tur} yeniden yüklendi.")
    yeniden_kontrol(db, basvuru, ogrenci.id, f"{tur} yüklendi.")
    return belge


def belge_yuklenebilir_mi(db: Session, basvuru: Basvuru, tur: str) -> None:
    _degistirilebilir_mi(basvuru)
    if tur not in BELGE_TURLERI:
        raise IsKuraliHatasi(422, "Belge türü EK-1 ya da EK-2 olmalı.")
    if tur == "EK-2" and not ayarlar.acik_mi(db, basvuru.donem_id, "ek2"):
        raise IsKuraliHatasi(409, "Bu dönemde EK-2 istenmiyor.")


# --- düzeltme ---------------------------------------------------------------------


def duzelt(db: Session, basvuru: Basvuru, ogrenci: Kullanici, tur: str, alan: str, deger: str | None) -> None:
    """Öğrenci "yanlış okunmuş" deyip doğrusunu yazar ya da "formumda var" der.

    deger None ise düzeltme geri alınır. Okunan değer her zaman saklı kalır; düzeltilen
    bilgi yeniden kontrol edilir ve hocaya okunan değerle birlikte işaretli gider.
    """
    from app.gecerli import duzeltilebilir_alanlar, duzeltilebilir_isaretler

    _degistirilebilir_mi(basvuru)
    belge = gecerli_belgeler(basvuru).get(tur)
    if belge is None:
        raise IsKuraliHatasi(404, f"{tur} yüklenmemiş.")
    gb = gecerli_belge(belge, belge_esigi(db, basvuru))
    if gb.okunuyor is None:
        raise IsKuraliHatasi(409, f"{tur} henüz okunmadı.")
    if not gb.okunuyor:
        raise IsKuraliHatasi(409, f"{tur} okunamadı; düzeltme yerine net bir belge yükleyin.")
    isaret_mi = alan in duzeltilebilir_isaretler(tur)
    if not isaret_mi and alan not in duzeltilebilir_alanlar(tur):
        raise IsKuraliHatasi(422, f"{tur} belgesinde '{alan}' adlı bir bilgi yok.")
    if gb.dogrulama and not isaret_mi:
        raise IsKuraliHatasi(422, "Bu bilgi sistemde girildi; Formlar ekranında değiştirip formu yeniden indirin. "
                                  "Belgede doğru yazıyorsa \"Formumda doğru yazıyor, yanlış okunmuş\" de.")
    if deger is not None:
        deger = deger.strip()
        if isaret_mi and deger != "var":
            raise IsKuraliHatasi(422, "İmza ve kaşe için yalnızca \"formumda var\" denebilir.")
        if not deger:
            raise IsKuraliHatasi(422, "Doğru değeri yazın.")
        if len(deger) > 300:
            raise IsKuraliHatasi(422, "Değer çok uzun.")
        if sifreleme.hassas_mi(alan) and sifreleme.GIZLI in deger:
            raise IsKuraliHatasi(422, "Gizlenmiş numara kaydedilemez; numaranın tamamını yazın.")

    okuma = belge.okuma
    duzeltmeler = dict(okuma.duzeltmeler or {})
    eski = duzeltmeler.get(alan, {}).get("deger")
    okunan = gb.isaretler[alan].okunan if isaret_mi else gb.alanlar[alan].okunan
    if deger is None:
        duzeltmeler.pop(alan, None)
    else:
        duzeltmeler[alan] = {"deger": deger, "zaman": saat.simdi().isoformat()}
    okuma.duzeltmeler = duzeltmeler        # JSON alanı yeni nesneyle değişince kaydedilir
    ayrinti = {"belge": tur, "alan": alan, "okunan": okunan}
    eski_kayit, yeni_kayit = eski, deger
    if sifreleme.hassas_mi(alan):
        # TC ve IBAN işlem kaydına gizlenmiş yazılır; tam değer şifreli saklanır.
        ayrinti["sifreli"] = {"eski": sifreleme.sifrele(eski), "yeni": sifreleme.sifrele(deger),
                              "okunan": sifreleme.sifrele(okunan)}
        ayrinti["okunan"] = sifreleme.gizle(alan, okunan)
        eski_kayit, yeni_kayit = sifreleme.gizle(alan, eski), sifreleme.gizle(alan, deger)
    islem_yaz(db, "duzeltme" if deger is not None else "duzeltme_geri_alindi", kullanici_id=ogrenci.id,
              basvuru_id=basvuru.id, belge_id=belge.id, eski=eski_kayit, yeni=yeni_kayit, ayrinti=ayrinti)
    onay_sifirla(db, basvuru, ogrenci.id, f"{tur} bilgisi düzeltildi.")
    yeniden_kontrol(db, basvuru, ogrenci.id, f"{tur} bilgisi düzeltildi.")


def yanlis_okunmus(db: Session, basvuru: Basvuru, ogrenci: Kullanici, tur: str, alan: str, itiraz: bool) -> None:
    """Belge girilen bilgiyle tutmuyor göründü; öğrenci "Formumda doğru yazıyor, yanlış okunmuş" der.
    Alan artık öğrencinin önünü kesmez, komisyona işaretli düşer (56. madde). itiraz=False geri alır."""
    _degistirilebilir_mi(basvuru)
    belge = gecerli_belgeler(basvuru).get(tur)
    if belge is None:
        raise IsKuraliHatasi(404, f"{tur} yüklenmemiş.")
    durum = durum_hesapla(db, basvuru)
    gb = durum.ek1 if tur == "EK-1" else durum.ek2
    if gb is None or not gb.dogrulama:
        raise IsKuraliHatasi(409, f"{tur} sistemde doldurulmuş bir form değil.")
    if not gb.kullanilabilir:
        raise IsKuraliHatasi(409, f"{tur} henüz doğrulanmadı ya da geçersiz; yeni belge yükleyin.")
    a = gb.alanlar.get(alan)
    if a is None or a.uyum is None:
        raise IsKuraliHatasi(422, f"{tur} belgesinde '{alan}' adlı bir bilgi yok.")
    if itiraz and a.uyum == AYNI:
        raise IsKuraliHatasi(409, "Bu bilgi belgeyle zaten tutuyor.")
    okuma = belge.okuma
    duzeltmeler = dict(okuma.duzeltmeler or {})
    if itiraz:
        duzeltmeler[alan] = {"itiraz": True, "zaman": saat.simdi().isoformat()}
    else:
        duzeltmeler.pop(alan, None)
    okuma.duzeltmeler = duzeltmeler
    ayrinti = {"belge": tur, "alan": alan, "uyum": a.uyum,
               "belgede": sifreleme.gizle(alan, a.belgede), "sistemde": sifreleme.gizle(alan, a.deger)}
    islem_yaz(db, "yanlis_okunmus" if itiraz else "yanlis_okunmus_geri_alindi", kullanici_id=ogrenci.id,
              basvuru_id=basvuru.id, belge_id=belge.id, ayrinti=ayrinti,
              neden="Öğrenci: formumda doğru yazıyor, yanlış okunmuş." if itiraz else None)
    onay_sifirla(db, basvuru, ogrenci.id, f"{tur} bilgisi için itiraz değişti.")
    yeniden_kontrol(db, basvuru, ogrenci.id, f"{tur}: yanlış okunmuş itirazı.")


# --- bağlam, kontroller ve durum -----------------------------------------------------


def belge_esigi(db: Session, basvuru: Basvuru) -> float:
    return ayarlar.deger(db, basvuru.donem_id, "belge_okunamadi_esik_yuzde")


@dataclass
class Durum:
    ek1: GecerliBelge | None
    ek2: GecerliBelge | None
    sonuclar: list[MaddeSonucu]
    gecerli_onay: Onay | None
    ek2_istenir: bool = True          # panelde EK-2 şartı açık mı
    # Yeni akış: sistemde girilen ve kâğıda basılan bilgiler, belge türüne göre ("EK-1", "EK-2"). Boşsa
    # başvuru eski akıştadır (bilgiler belgeden okunur).
    form_degerleri: dict = field(default_factory=dict)


def gecerli_onay(db: Session, basvuru: Basvuru) -> Onay | None:
    return db.scalar(select(Onay).where(Onay.basvuru_id == basvuru.id, Onay.gecerli.is_(True))
                     .order_by(Onay.id.desc()))


def _resim_bulgulari(db: Session, basvuru: Basvuru, belgeler: list[GecerliBelge]) -> tuple[dict, dict]:
    """Belge türüne göre: PDF'de ayrı eklenmiş resim sayısı ve bunlardan başka öğrencinin
    belgesinde birebir bulunanların sayısı (app.pdf_inceleme)."""
    resimler, tekrarlar = {}, {}
    for gb in belgeler:
        ozetler = {r.ozet for r in gb.belge.resimler}
        resimler[gb.tur] = len(gb.belge.resimler)
        if not ozetler:
            tekrarlar[gb.tur] = 0
            continue
        baskalari = db.scalars(
            select(BelgeResmi.ozet).join(Belge, Belge.id == BelgeResmi.belge_id)
            .join(Basvuru, Basvuru.id == Belge.basvuru_id)
            .where(BelgeResmi.ozet.in_(ozetler), Basvuru.ogrenci_id != basvuru.ogrenci_id)
        ).all()
        tekrarlar[gb.tur] = len(set(baskalari))
    return resimler, tekrarlar


def _baglam(db: Session, basvuru: Basvuru, ek1, ek2, onay) -> Baglam:
    donem = basvuru.donem
    yil = donem.yil
    guz = guz_baslangici(db, yil)
    digerleri = db.scalars(select(Basvuru).where(
        Basvuru.ogrenci_id == basvuru.ogrenci_id, Basvuru.id != basvuru.id,
        Basvuru.durum.notin_((BasvuruDurumu.iptal.value, BasvuruDurumu.reddedildi.value)),
    )).all()
    ogrenci = basvuru.ogrenci
    asgari = ayarlar.deger(db, donem.id, "net_asgari_ucret")
    resimler, tekrarlar = _resim_bulgulari(db, basvuru, [gb for gb in (ek1, ek2) if gb is not None])
    return Baglam(
        kacinci_staj=basvuru.kacinci_staj, baslangic=basvuru.baslangic, bitis=basvuru.bitis,
        cumartesi=basvuru.cumartesi, hesap_ad=ogrenci.ad_soyad, hesap_no=ogrenci.ogrenci_no,
        ek1=ek1, ek2=ek2, takvim=takvimi_yukle(db),
        butunleme_son_gun=bahar_butunlemesi_son_gun(db, akademik_yil(yil)),
        guz_baslangic=guz, bugun=saat.bugun(),
        acilis=donem.acilis, kapanis=donem.kapanis,
        basvuru_ek_gun=ayarlar.deger(db, donem.id, "basvuru_ek_sure_gun") or 0,
        onceden_gonderildi=basvuru.gonderim_zamani is not None,
        baslangic_sebebi=basvuru.baslangic_sebebi,
        cakisan_basvurular=[(d.baslangic, d.bitis) for d in digerleri
                            if d.baslangic <= basvuru.bitis and basvuru.baslangic <= d.bitis],
        gun_sayisi=ayarlar.deger(db, donem.id, "staj_suresi_is_gunu"),
        form_surumleri=ayarlar.deger(db, donem.id, "form_surumleri") or {},
        ek2_istenir_mi=ayarlar.acik_mi(db, donem.id, "ek2"),
        net_asgari_ucret=None if asgari in (None, "") else float(asgari),
        ucret_alt_sinir_yuzde=ayarlar.deger(db, donem.id, "ucret_alt_sinir_yuzde"),
        onay_kutusu_acik=ayarlar.acik_mi(db, donem.id, "ek3_onay_kutusu"),
        gecerli_onay=onay is not None,
        teslim_en_az_gun=ayarlar.deger(db, donem.id, "teslim_en_az_gun_once"),
        pdf_resimleri=resimler,
        tekrar_eden_resimler=tekrarlar,
        sartla_duran=frozenset(sart_ile_duranlar(db, donem.id)),
        ek3_alanlari=frozenset((belge, alan) for _, _, belge, alan in
                               EK3_OGRENCI + (EK3_ISLETME if ucretli_mi(ek1) else [])),
    )


def _gecerli(db: Session, basvuru: Basvuru, belge: Belge | None, esik: float) -> GecerliBelge | None:
    """Belgenin geçerli değerleri. Sistemde doldurulmuş formun taramasıysa (form_surumu dolu) değerler
    o sürümde basılan bilgilerdir; belge onlarla doğrulanır."""
    from app.formlar import islemler as fi

    if belge is None:
        return None
    if belge.form_surumu is None:
        return gecerli_belge(belge, esik)
    tur = fi.form_turu(basvuru, belge.tur)
    gb = gecerli_belge(belge, esik, fi.surum_degerleri(db, basvuru.id, tur, belge.form_surumu) or {})
    guncel = fi.gecerli_surum(db, basvuru, tur)
    gb.guncel_surum = guncel.surum if guncel else None
    gb.onceki_surumler = fi.onceki_surumler(db, basvuru.id, tur, belge.form_surumu)
    return gb


def form_degerleri(db: Session, basvuru: Basvuru) -> dict:
    """Sistemde doldurulan formların bugünkü (basılacak) bilgileri, belge türüne göre."""
    from app.formlar import islemler as fi

    if not fi.form_var_mi(db, basvuru):
        return {}
    return {fi.belge_turu(t): fi.basilacak(t, fi.ham_degerler(db, basvuru, t)) for t in fi.istenen_formlar(db, basvuru)}


def durum_hesapla(db: Session, basvuru: Basvuru, gonderim: bool = False) -> Durum:
    belgeler = gecerli_belgeler(basvuru)
    esik = belge_esigi(db, basvuru)
    ek1 = _gecerli(db, basvuru, belgeler.get("EK-1"), esik)
    ek2 = _gecerli(db, basvuru, belgeler.get("EK-2"), esik)
    onay = gecerli_onay(db, basvuru)
    baglam = _baglam(db, basvuru, ek1, ek2, onay)
    sonuclar = Kontrolcu(baglam, donem_maddeleri(db, basvuru.donem_id), gonderim).calistir()
    return Durum(ek1, ek2, sonuclar, onay, baglam.ek2_istenir_mi, form_degerleri(db, basvuru))


def _okuma_bitti(gb: GecerliBelge | None) -> bool:
    return gb is not None and (gb.okunuyor is not None or gb.okuma_durumu == "hata")


def yeniden_kontrol(db: Session, basvuru: Basvuru, kullanici_id: int | None, neden: str,
                    gonderim: bool = False) -> Durum:
    """Kontrolleri çalıştırır, sonuçları kaydeder, öğrencideki başvurunun durumunu günceller."""
    durum = durum_hesapla(db, basvuru, gonderim)
    # 34-43 (staj sonu) ayrı modülde hesaplanır (app.staj_sonu); onların sonuçlarına dokunulmaz
    db.execute(delete(KontrolSonucuKaydi).where(
        KontrolSonucuKaydi.basvuru_id == basvuru.id, KontrolSonucuKaydi.madde_no.notin_(STAJ_SONU_MADDELERI)))
    for s in durum.sonuclar:
        db.add(KontrolSonucuKaydi(
            basvuru_id=basvuru.id, madde_no=s.no, sonuc=s.sonuc, mesaj=s.mesaj, alanlar=s.alanlar,
            duzeltilebilir=s.duzeltilebilir, dikkat=s.dikkat, zaman=saat.simdi(),
        ))

    simdiki = BasvuruDurumu(basvuru.durum)
    if simdiki in OGRENCIDE_DURUMLAR and simdiki != BasvuruDurumu.duzeltme_istendi:
        hazir = _okuma_bitti(durum.ek1) and (durum.ek2 is None or _okuma_bitti(durum.ek2))
        engel = [s for s in durum.sonuclar if s.sonuc in ENGELLEYEN and s.no != 33]
        if not hazir:
            yeni = BasvuruDurumu.taslak
        elif engel:
            yeni = BasvuruDurumu.eksik_var
        else:
            yeni = BasvuruDurumu.onay_bekliyor
        durum_degistir(db, basvuru, yeni, kullanici_id, neden)
    db.flush()
    return durum


def durum_degistir(db: Session, basvuru: Basvuru, yeni: BasvuruDurumu, kullanici_id: int | None,
                   neden: str) -> None:
    if basvuru.durum == yeni.value:
        return
    islem_yaz(db, "durum", kullanici_id=kullanici_id, basvuru_id=basvuru.id, eski=basvuru.durum,
              yeni=yeni.value, neden=neden)
    # Başvuru komisyondan öğrenciye geri döndüyse ya da staj sonu belgeleri beklenmeye başladıysa yeni
    # bir eksik turu başlar: eksik mesajı ve hatırlatma sayacı baştan (19 Aralık 2026; app.bildirim.kurallar).
    if ((BasvuruDurumu(basvuru.durum) not in OGRENCIDE_DURUMLAR and yeni in OGRENCIDE_DURUMLAR)
            or yeni == BasvuruDurumu.belgeler_bekleniyor):
        basvuru.eksik_turu = (basvuru.eksik_turu or 0) + 1
    basvuru.durum = yeni.value


# --- EK-3 -------------------------------------------------------------------------


def ucretli_mi(ek1: GecerliBelge | None, durum: Durum | None = None) -> bool:
    """Ücret alıyor mu? Yeni akışta girilen bilgiden, eski akışta okunan değerden."""
    if durum is not None and durum.form_degerleri.get("EK-1"):
        return (durum.form_degerleri["EK-1"].get("ucret_aliyor_mu") or "").upper().startswith("E")
    if not (ek1 and ek1.kullanilabilir):
        return False
    return (ek1.deger("ucret_aliyor_mu") or "").strip().upper().startswith("E")


def _ek3_girilenden(durum: Durum) -> dict:
    """Yeni akış: EK-3 öğrencinin sistemde girdiği bilgilerden dolar. Sarı hücre: yüklenen belgede o
    bilgi girilenle tutmuyor ya da net okunamadı (öğrenci yeni belge yükler ya da "yanlış okunmuş" der)."""
    belgeler = {"EK-1": durum.ek1, "EK-2": durum.ek2}
    ek1v = durum.form_degerleri.get("EK-1") or {}
    ucretli = (ek1v.get("ucret_aliyor_mu") or "").upper().startswith("E")

    def hucre(sutun, baslik, tur, alan) -> dict:
        degerler = durum.form_degerleri.get(tur)
        gb = belgeler[tur]
        hazir = gb is not None and gb.kullanilabilir
        if degerler is None:
            istenmez = tur == "EK-2" and not durum.ek2_istenir
            return {"sutun": sutun, "baslik": baslik, "belge": tur, "alan": alan, "deger": None, "okunan": None,
                    "sari": False, "duzeltildi": False, "belge_hazir": istenmez}
        kaynak = "staj_turu_gun_sayisi" if alan in ("staj_adi", "gun_sayisi") else alan
        if alan == "staj_adi":
            deger = staj_adi_coz(degerler.get(kaynak))
        elif alan == "gun_sayisi" and tur == "EK-1":
            g = gun_sayisi_coz(degerler.get(kaynak))
            deger = str(g) if g is not None else None
        else:
            deger = degerler.get(kaynak) or None
        a = gb.alanlar.get(kaynak) if hazir else None
        return {"sutun": sutun, "baslik": baslik, "belge": tur, "alan": alan, "deger": deger,
                "okunan": a.belgede if a is not None and a.uyum == FARKLI else None,
                "sari": bool(a is not None and a.tutmuyor), "duzeltildi": bool(a is not None and a.itiraz),
                "belge_hazir": hazir}

    ogrenci = [hucre(*s) for s in EK3_OGRENCI]
    isletme = [hucre(*s) for s in EK3_ISLETME] if ucretli else []
    hepsi = ogrenci + isletme
    return {
        "ucretli": ucretli,
        "girilenden": True,
        "ogrenci_bilgileri": ogrenci,
        "isletme_bilgileri": isletme,
        "sari_alanlar": [h["sutun"] for h in hepsi if h["sari"]],
        "tamam": all(h["belge_hazir"] for h in hepsi) and not any(h["sari"] for h in hepsi),
    }


def ek3_olustur(durum: Durum) -> dict:
    """EK-3'ü oluşturur. Yeni akışta girilen bilgilerden (sarı: belgeyle tutmayan), eski akışta
    okunan değerlerden (sarı: belirsiz okunan; boş gelir)."""
    if durum.form_degerleri:
        return _ek3_girilenden(durum)
    belgeler = {"EK-1": durum.ek1, "EK-2": durum.ek2}
    ucretli = ucretli_mi(durum.ek1)

    def hucre(sutun, baslik, tur, alan) -> dict:
        gb = belgeler[tur]
        if not (gb and gb.kullanilabilir) or alan not in gb.alanlar:
            # EK-2 şartı kapalıysa EK-2'den gelen hücreler boş kalır, beklenmez
            istenmez = tur == "EK-2" and not durum.ek2_istenir
            return {"sutun": sutun, "baslik": baslik, "belge": tur, "alan": alan, "deger": None,
                    "okunan": None, "sari": False, "duzeltildi": False, "belge_hazir": istenmez}
        a = gb.alanlar[alan]
        if gb.dogrulama:           # belge girilen bilgilerle doğrulandı: sarı = belgeyle tutmuyor
            return {"sutun": sutun, "baslik": baslik, "belge": tur, "alan": alan, "deger": a.deger,
                    "okunan": a.belgede if a.uyum == FARKLI else None, "sari": a.tutmuyor,
                    "duzeltildi": a.itiraz, "belge_hazir": True}
        return {"sutun": sutun, "baslik": baslik, "belge": tur, "alan": alan, "deger": a.deger,
                "okunan": a.okunan, "sari": a.durum == BELIRSIZ, "duzeltildi": a.duzeltildi,
                "belge_hazir": True}

    ogrenci = [hucre(*s) for s in EK3_OGRENCI]
    isletme = [hucre(*s) for s in EK3_ISLETME] if ucretli else []
    hepsi = ogrenci + isletme
    return {
        "ucretli": ucretli,
        "girilenden": any(gb is not None and gb.dogrulama for gb in belgeler.values()),
        "ogrenci_bilgileri": ogrenci,
        "isletme_bilgileri": isletme,         # ücretsiz stajda boş liste
        "sari_alanlar": [h["sutun"] for h in hepsi if h["sari"]],
        "tamam": all(h["belge_hazir"] for h in hepsi) and not any(h["sari"] for h in hepsi),
    }


def _ek3_ozeti(ek3: dict) -> list[list]:
    return [[h["sutun"], h["deger"]] for h in ek3["ogrenci_bilgileri"] + ek3["isletme_bilgileri"]]


# --- onay ve gönderim ---------------------------------------------------------------


def onay_sifirla(db: Session, basvuru: Basvuru, kullanici_id: int | None, neden: str) -> None:
    onay = gecerli_onay(db, basvuru)
    if onay is None:
        return
    onay.gecerli = False
    onay.sifirlanma_zamani = saat.simdi()
    onay.sifirlanma_nedeni = neden
    islem_yaz(db, "onay_sifirlandi", kullanici_id=kullanici_id, basvuru_id=basvuru.id, neden=neden)
    db.flush()


def onayla(db: Session, basvuru: Basvuru, ogrenci: Kullanici) -> Onay:
    _degistirilebilir_mi(basvuru)
    durum = durum_hesapla(db, basvuru)
    if not _okuma_bitti(durum.ek1) or (durum.ek2 is not None and not _okuma_bitti(durum.ek2)):
        raise IsKuraliHatasi(409, "Belgeler okunmadan EK-3 onaylanamaz.")
    ek3 = ek3_olustur(durum)
    if ek3["sari_alanlar"] and ek3.get("girilenden"):
        raise IsKuraliHatasi(409, "Sarı alanlar belgeyle tutmuyor. Yeni belge yükleyin ya da belgenizde doğru yazıyorsa "
                                  "\"Formumda doğru yazıyor, yanlış okunmuş\" de.", {"sari_alanlar": ek3["sari_alanlar"]})
    if ek3["sari_alanlar"]:
        raise IsKuraliHatasi(409, "Sarı alanları formunuza bakıp doldurmadan onaylayamazsınız.",
                             {"sari_alanlar": ek3["sari_alanlar"]})
    if not ek3["tamam"]:
        raise IsKuraliHatasi(409, "EK-3 için gereken belgeler henüz tamam değil.")
    onay_sifirla(db, basvuru, ogrenci.id, "Yeniden onaylandı.")
    onay = Onay(
        basvuru_id=basvuru.id, ogrenci_id=ogrenci.id, zaman=saat.simdi(), bilgiler=_ek3_ozeti(ek3),
        belge_idleri={t: b.id for t, b in gecerli_belgeler(basvuru).items()}, gecerli=True,
    )
    db.add(onay)
    db.flush()
    islem_yaz(db, "onay", kullanici_id=ogrenci.id, basvuru_id=basvuru.id, neden="EK-3 okundu, onaylandı.")
    yeniden_kontrol(db, basvuru, ogrenci.id, "EK-3 onaylandı.")
    return onay


def gonderim_engelleri(db: Session, basvuru: Basvuru, durum: Durum) -> list[str]:
    """Gönderimi engelleyen her şey; boşsa gönderilebilir. Hepsi sunucuda hesaplanır."""
    engeller = []
    if BasvuruDurumu(basvuru.durum) not in OGRENCIDE_DURUMLAR:
        return ["Başvuru zaten gönderildi."]
    if durum.ek1 is None:
        engeller.append("EK-1 yüklenmedi.")
    elif not _okuma_bitti(durum.ek1) or (durum.ek2 is not None and not _okuma_bitti(durum.ek2)):
        engeller.append("Belgeler henüz okunuyor.")
    ek3 = ek3_olustur(durum)
    if durum.ek1 is not None and ek3["sari_alanlar"]:
        if ek3.get("girilenden"):
            engeller.append("EK-3'te belgeyle tutmayan alanlar var: " + ", ".join(ek3["sari_alanlar"]) + ".")
        else:
            engeller.append("EK-3'te sarı alanlar dolmadı: " + ", ".join(ek3["sari_alanlar"]) + ".")
    for s in durum.sonuclar:
        if s.sonuc in ENGELLEYEN:
            engeller.append(f"{s.no}. madde: {s.mesaj}")
    return engeller


def gonder(db: Session, basvuru: Basvuru, ogrenci: Kullanici) -> Basvuru:
    _degistirilebilir_mi(basvuru)
    onay = gecerli_onay(db, basvuru)
    if onay is not None:
        # Onay, o anki bilgilerle kaydedildi; bilgi ya da belge değiştiyse geçersizdir.
        durum = durum_hesapla(db, basvuru)
        belge_idleri = {t: b.id for t, b in gecerli_belgeler(basvuru).items()}
        if onay.bilgiler != _ek3_ozeti(ek3_olustur(durum)) or onay.belge_idleri != belge_idleri:
            onay_sifirla(db, basvuru, ogrenci.id, "Onaydan sonra bilgiler değişti.")
    durum = yeniden_kontrol(db, basvuru, ogrenci.id, "Gönderim denendi.", gonderim=True)
    engeller = gonderim_engelleri(db, basvuru, durum)
    if engeller:
        db.commit()
        raise IsKuraliHatasi(409, "Başvuru gönderilemedi.", {"engeller": engeller})
    basvuru.gonderim_zamani = saat.simdi()
    basvuru.incelemeye_alinma, basvuru.inceleyen_id = None, None     # yeni gönderim: kilit yok
    durum_degistir(db, basvuru, BasvuruDurumu.komisyonda, ogrenci.id, "Öğrenci başvuruyu gönderdi.")
    return basvuru


# --- geri çekme ve kilit (23 Aralık 2026) -------------------------------------------------


def geri_cekilebilir_mi(basvuru: Basvuru) -> bool:
    """Öğrenci gönderdiği başvuruyu komisyon "İncelemeye aldım" diyene kadar geri çekebilir."""
    return basvuru.durum == BasvuruDurumu.komisyonda.value and basvuru.incelemeye_alinma is None


def geri_cek(db: Session, basvuru: Basvuru, ogrenci: Kullanici) -> Basvuru:
    if basvuru.durum != BasvuruDurumu.komisyonda.value:
        raise IsKuraliHatasi(409, "Yalnızca komisyona gönderilmiş başvuru geri çekilebilir.")
    if basvuru.incelemeye_alinma is not None:
        raise IsKuraliHatasi(409, "Komisyon başvurunuzu incelemeye aldı; artık geri çekemezsiniz.")
    islem_yaz(db, "geri_cekildi", kullanici_id=ogrenci.id, basvuru_id=basvuru.id,
              neden="Öğrenci başvurusunu inceleme başlamadan geri çekti.")
    durum_degistir(db, basvuru, BasvuruDurumu.onay_bekliyor, ogrenci.id, "Öğrenci başvurusunu geri çekti.")
    yeniden_kontrol(db, basvuru, ogrenci.id, "Başvuru geri çekildi.")
    return basvuru


def incelemeye_al(db: Session, basvuru: Basvuru, kullanici: Kullanici) -> Basvuru:
    """Komisyon "İncelemeye aldım"a basınca başvuru kilitlenir; öğrenci geri çekemez."""
    if basvuru.durum != BasvuruDurumu.komisyonda.value:
        raise IsKuraliHatasi(409, "Yalnızca komisyondaki başvuru incelemeye alınır.")
    if basvuru.incelemeye_alinma is not None:
        raise IsKuraliHatasi(409, "Bu başvuru zaten incelemeye alındı.")
    basvuru.incelemeye_alinma, basvuru.inceleyen_id = saat.simdi(), kullanici.id
    islem_yaz(db, "incelemeye_alindi", kullanici_id=kullanici.id, basvuru_id=basvuru.id,
              neden="Komisyon başvuruyu incelemeye aldı; öğrenci artık geri çekemez.")
    return basvuru


def hocaya_isaretli(durum: Durum) -> bool:
    """Öğrencinin düzelttiği bilgi ya da dikkat isteyen madde varsa başvuru hocaya işaretli gider.

    Her başvuruda rutin olarak bakılan maddeler (10, güz takvimi yoksa 20, asgari ücret yoksa 31)
    tek başına işaret sayılmaz."""
    for gb in (durum.ek1, durum.ek2):
        if gb and (any(a.duzeltildi for a in gb.alanlar.values()) or any(i.duzeltildi for i in gb.isaretler.values())):
            return True
    return any(s.dikkat for s in durum.sonuclar)


def duzeltilen_bilgiler(durum: Durum) -> list[dict]:
    cikti = []
    for gb in (durum.ek1, durum.ek2):
        if not gb:
            continue
        cikti += [{"belge": gb.tur, "alan": a.anahtar, "okunan": a.okunan, "duzeltilen": a.deger}
                  for a in gb.alanlar.values() if a.duzeltildi]
        cikti += [{"belge": gb.tur, "alan": i.anahtar, "okunan": i.okunan, "duzeltilen": i.deger}
                  for i in gb.isaretler.values() if i.duzeltildi]
    return cikti

