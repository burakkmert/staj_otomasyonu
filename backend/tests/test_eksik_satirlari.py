"""Eksik mesajındaki satırlar okunan değer içermez (19 Aralık 2026 kararı), bütün maddeler için.

Her durumda formun bir alanı bozulur ya da başvuru bir maddeyi tutmayacak biçimde açılır; o başvurunun
eksik listesindeki her satırda, belgelerden okunan değerlerin hiçbiri (tarihler her yazılışıyla, uzun
sayılar boşluksuz hâliyle) geçmemelidir. Denetim bağımsızdır: app.bildirim.eksikler'deki aramayı kullanmaz.
"""

import json
import re
from datetime import date

import pytest
from sqlalchemy import select, update

from app import okuma_isi, saat
from app.bildirim.eksikler import eksik_listesi
from app.bildirim.metinler import SORUN_YAZILARI, degersiz_sorun
from app.kontrol_listesi import DURUR, KONTROL_LISTESI, MESAJ, SORU
from app.kontroller import DUR, OGRENCI
from app.modeller import AkademikTakvim, Basvuru
from app.okuma.alanlar import EK1, EK2
from app.okuma.sahte import SahteOkuyucu, beklenenden_cevap, hepsi_bos
from tests.test_basvuru import FORMLAR, ORNEKLER, _form, _hazirlik, istemci_ac, yukle_dosya  # noqa: F401
from tests.test_ek1_denetim import tc_uret

pytestmark = pytest.mark.skipif(not (FORMLAR / "beklenen.json").exists(), reason="ornek_formlar bağlı değil")

AYLAR = ["Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık"]


def _kucuk(s: str) -> str:
    return s.replace("I", "ı").replace("İ", "i").lower()


def _tarih(s: str) -> date | None:
    s = s.strip()
    m = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", s)
    if m:
        y, a, g = map(int, m.groups())
    else:
        m = re.fullmatch(r"(\d{1,2})\s*[./-]\s*(\d{1,2})\s*[./-]\s*(\d{4})", s)
        if m:
            g, a, y = map(int, m.groups())
        else:
            m = re.fullmatch(r"(\d{1,2})\s+(\S+)\s+(\d{4})", s)
            ay = [_kucuk(x) for x in AYLAR]
            if not m or _kucuk(m.group(2)) not in ay:
                return None
            g, a, y = int(m.group(1)), ay.index(_kucuk(m.group(2))) + 1, int(m.group(3))
    try:
        return date(y, a, g)
    except ValueError:
        return None


def _yazilislar(deger: str) -> set[str]:
    """Bir değerin mesajda görünebileceği yazılışlar (küçük harfle)."""
    d = _tarih(deger)
    if d is None:
        return {_kucuk(deger.strip())}
    ay = _kucuk(AYLAR[d.month - 1])
    return {f"{d.day} {ay}", f"{d.day:02d}.{d.month:02d}.{d.year}", f"{d.day}.{d.month}.{d.year}",
            f"{d.day:02d}/{d.month:02d}/{d.year}", d.isoformat()}


def _degerler(*cevaplar: dict) -> set[str]:
    """Cevaplardaki okunan bütün değerler: alanlar, kaşe metinleri, kaşedeki telefon ve e-posta."""
    degerler = set()
    for c in cevaplar:
        if not c:
            continue
        for a in c.get("alanlar", {}).values():
            if a.get("deger") and a["deger"] != "T.C.":      # "T.C. kimlik no" formun kendi yazısı
                degerler.add(str(a["deger"]))
        degerler |= {str(v) for v in c.get("kase_metinleri", {}).values() if v}
        for b in c.get("kase_bolumleri", {}).values():
            degerler |= {str(b[k]) for k in ("telefon", "eposta") if b.get(k)}
    return degerler


def sizanlar(satir: str, degerler: set[str]) -> list[str]:
    """Satırda geçen okunan değerler. Üç karakterli değerler tam sözcük olarak aranır; daha kısaları
    (E, H, 20) aranmaz, çünkü madde adlarında da geçer ("E, H, Evet ya da Hayır"). 6 ve daha çok
    rakamlı değerler boşluk, nokta ve tire atılarak da aranır."""
    sade = _kucuk(satir)
    bitisik = re.sub(r"[\s.\-/()]", "", sade)
    bulunan = []
    for deger in degerler:
        for y in _yazilislar(deger):
            if len(y) >= 4 and y in sade:
                bulunan.append(deger)
            elif len(y) == 3 and re.search(rf"(?<![\w]){re.escape(y)}(?![\w])", sade):
                bulunan.append(deger)
            yb = re.sub(r"[\s.\-/()]", "", y)
            if sum(ch.isdigit() for ch in yb) >= 6 and yb in bitisik:
                bulunan.append(deger)
    return sorted(set(bulunan))


def test_denetim_kendisi_yakaliyor():
    degerler = {"26.07.2027", "0555 000 00 01", "TR12 0006 4000 0011 2345 6789 01", "Çınaraltı Yazılım", "E"}
    assert sizanlar("Başlama tarihi (26 Temmuz 2027 Pazartesi) farklı", degerler) == ["26.07.2027"]
    assert sizanlar("Telefon 05550000001 yanlış", degerler) == ["0555 000 00 01"]
    assert sizanlar("IBAN TR120006400000112345678901", degerler)
    assert sizanlar("ÇINARALTI YAZILIM kaşesi", degerler) == ["Çınaraltı Yazılım"]
    assert sizanlar("Cevap E ya da H olmalı", degerler) == []          # tek harf madde adında da geçer
    assert sizanlar("Zorunlu alanlarda boşluk yok", degerler) == []


# --- başvuru kurma ------------------------------------------------------------------------


def _ek2_formu() -> dict:
    return next(f for f in json.loads((FORMLAR / "beklenen.json").read_text(encoding="utf-8"))["formlar"]
                if f["dosya"] == "EK-2_02_hatasiz_ucretli.pdf")


def _degistir(cevap: dict, degisiklik: dict) -> dict:
    for anahtar, deger in degisiklik.items():
        cevap["alanlar"][anahtar] = ({"durum": "bos", "deger": None, "emin": "evet"} if deger is None
                                     else {"durum": "dolu", "deger": deger, "emin": "evet"})
    return cevap


def kur(db, *, ek1: dict | None = None, ek2: dict | None = None, ucretli=False, ek2_yukle=True,
        baslangic: date | None = None, kacinci=1, sebep=None, ek1_ayrica=None, ek2_ayrica=None,
        once=None, sonra=None, girilen_ek1=None):
    """Başvuruyu açar, belgeleri sahte okuyucuyla okutur. (satırlar, öğrencide kalan maddeler, okunan değerler).

    ek1/ek2: alan -> değer (None: boş). ek1_ayrica/ek2_ayrica: cevabı ayrıca değiştiren işlev (işaretler,
    modelin kararları). once(c): başvurudan önce, sonra(db): okumadan sonra çalışır.
    Öğrencinin sistemde girdiği bilgiler belgedekilerle aynıdır; girilen_ek1 (alan -> değer) yalnızca
    girilen EK-1 bilgisini değiştirir (belge girilenle tutmaz)."""
    no = "02" if ucretli else "01"
    _, ogrenci, bas, cts = ORNEKLER[no]
    c1 = _degistir(beklenenden_cevap(_form(no), EK1), ek1 or {})
    c2 = _degistir(beklenenden_cevap(_ek2_formu(), EK2), ek2 or {}) if ucretli and ek2_yukle else None
    if ek1_ayrica:
        ek1_ayrica(c1)
    if ek2_ayrica and c2:
        ek2_ayrica(c2)
    c = istemci_ac(ogrenci)
    if once:
        once(c)
    istek = {"staj_turu": "yaz", "kacinci_staj": kacinci, "baslangic": (baslangic or bas).isoformat(),
             "cumartesi": cts}
    if sebep:
        istek["baslangic_sebebi"] = sebep
    cevap = c.post("/api/basvurular", json=istek)
    assert cevap.status_code == 201, cevap.text
    bid = cevap.json()["id"]
    pdf = (FORMLAR / ORNEKLER[no][0]).read_bytes()
    girilen = _degistir(json.loads(json.dumps(c1)), girilen_ek1) if girilen_ek1 else c1
    assert yukle_dosya(c, bid, "EK-1", pdf, girilen=girilen).status_code == 202
    if c2:
        assert yukle_dosya(c, bid, "EK-2", pdf, girilen=c2).status_code == 202
    okuma_isi.bekleyenleri_isle(okuyucu=SahteOkuyucu(
        lambda b, t: c1 if t.belge == "EK-1" else (c2 if c2 and t.belge == "EK-2" else hepsi_bos(b, t))))
    if sonra:
        sonra(db)
        db.commit()
    db.expire_all()
    basvuru = db.get(Basvuru, bid)
    from app import basvuru_islemleri as bi
    durum = bi.durum_hesapla(db, basvuru)
    kalan = {s.no for s in durum.sonuclar if s.sonuc in (OGRENCI, DUR)}
    return eksik_listesi(db, basvuru).hepsi(), kalan, _degerler(c1, c2)


def _isaret(**isaretler):
    def degistir(cevap):
        cevap["isaretler"].update(isaretler)
    return degistir


def _okunmuyor(cevap):
    cevap["belge_okunuyor"] = "hayir"


def _takvim(akademik_yil: str, olay: str, baslangic: date, bitis: date):
    def degistir(db):
        kayit = db.scalar(select(AkademikTakvim).where(AkademikTakvim.akademik_yil == akademik_yil,
                                                       AkademikTakvim.olay == olay))
        if kayit is None:
            kayit = AkademikTakvim(akademik_yil=akademik_yil, olay=olay, baslangic=baslangic, bitis=bitis)
            db.add(kayit)
        kayit.baslangic, kayit.bitis = baslangic, bitis
    return degistir


def _bugun(gun: date):
    def degistir(_db):
        saat.bugunu_ayarla(gun)
    return degistir


def _sebebi_sil(db):
    db.execute(update(Basvuru).values(baslangic_sebebi=None))


def _bilgi_degisti(db):
    """Belge yüklendikten sonra öğrenci formdaki bir bilgiyi değiştirdi (58: belge eski bilgileri taşıyor)."""
    from app.modeller import FormTaslagi

    basvuru = db.scalar(select(Basvuru))
    db.add(FormTaslagi(basvuru_id=basvuru.id, tur="EK-1", degerler={"telefon": "0555 000 00 43"},
                       guncelleme=saat.simdi()))


def _onceki_basvuru(c):
    """Aynı öğrencinin aynı günlere düşen birinci stajı (23: çakışma)."""
    assert c.post("/api/basvurular", json={"staj_turu": "yaz", "kacinci_staj": 1, "baslangic": "2027-07-05",
                                           "cumartesi": False}).status_code == 201


# madde no -> başvuruyu o maddeyi tutmayacak biçimde kuran ayarlar. Değerler uydurmadır.
SENARYOLAR = {
    1: dict(ek1={"dokuman_no": "Zqxw 98765432"}),
    2: dict(ek1={"dokuman_no": "KDYS.FR.0297"}),                     # yaz stajında EK-1A
    3: dict(ek1_ayrica=_okunmuyor),
    4: dict(ek1={"dogum_tarihi": None}),
    5: dict(ek1={"tc_kimlik_no": "12345678901"}),
    6: dict(ek1={"ad_soyad": "Ayşe Başkasıoğlu"}),
    7: dict(ek1={"dogum_tarihi": "31.12.2031"}),
    8: dict(ek1={"eposta": "zqxw.ornek.test"}),
    9: dict(kacinci=2, ek1={"onceki_stajlar": None}),
    11: dict(ek1={"muhendis_sayisi_alani": "0"}),
    14: dict(ek1={"staj_baslama": "26.07.2027", "staj_bitis": "20.08.2027"}),   # seçilen gün 5 Temmuz
    # Sebep yazılmış pazartesi dışı gün komisyona düşer; öğrencide kalan tek durum sebebi olmayan eski kayıt.
    15: dict(baslangic=date(2027, 7, 6), sebep="İşyeri pazartesi kapalı.", sonra=_sebebi_sil),
    17: dict(ek1={"staj_bitis": "31.12.2031"}),
    18: dict(sonra=_bugun(date(2027, 7, 17))),                       # 15 Temmuz ilan, 17 Temmuz'da kapandı
    19: dict(sonra=_takvim("2026-2027", "bahar_butunlemesi", date(2027, 6, 28), date(2027, 7, 9))),
    20: dict(sonra=_takvim("2027-2028", "guz_yariyili", date(2027, 7, 26), date(2028, 1, 14))),
    23: dict(kacinci=2, ek1={"onceki_stajlar": "20 iş günü yaz stajı"}, once=_onceki_basvuru),
    24: dict(ek1_ayrica=_isaret(isyeri_kasesi="yok")),
    25: dict(ek1_ayrica=_isaret(ogrenci_imzasi="yok")),
    26: dict(ek1={"ucret_aliyor_mu": None}),
    27: dict(ucretli=True, ek2_yukle=False),
    28: dict(ucretli=True, ek2={"iban": None}),
    29: dict(ucretli=True, ek2_ayrica=lambda c: c["isaretler"].update({k: "yok" for k in c["isaretler"]})),
    30: dict(ucretli=True, ek2={"firma_adi": "Zqxw Yazılım Ltd."}),
    32: dict(ucretli=True, ek2={"vergi_no": "1234567891"}),
    44: dict(ek1={"ogrenci_no": "2023137"}),
    45: dict(ek1={"ad_soyad": "Deniz"}),
    46: dict(ek1={"tc_kimlik_no": tc_uret("993456789"), "uyruk": None}),
    47: dict(ek1={"telefon": "0212 999 88 77"}),
    48: dict(ek1={"isyeri_telefon": "12345"}),
    49: dict(ek1={"isyeri_eposta": "zqxw.ornek.test"}),
    50: dict(ek1={"calisan_sayisi": "Zqxw"}),             # girilen bilgiden kod karar verir
    51: dict(ek1={"muhendis_sayisi_alani": "18"}),
    52: dict(ek1={"yurt_disi": "Zqxw"}),
    53: dict(ek1={"yetkili_ad": "Zqxw 98765432"}),
    54: dict(ek1={"ogrenci_onay_tarihi": "31.12.2031"}),
    55: dict(ek1={"staj_turu_gun_sayisi": "Zqxw"}),
    56: dict(girilen_ek1={"telefon": "0555 000 00 42", "isyeri_adi": "Zqxw Yazılım"}),
    58: dict(sonra=_bilgi_degisti),
}

# Başvuru aşamasında öğrenciye satır olarak dönmeyen ya da burada kurulamayan maddeler (neden yanında)
KAPSAM_DISI = {
    16: "EK-1'de gün sayısına 55 bakar; 16 yalnızca EK-1A'da (dönem içi staj henüz açık değil)",
    21: "yalnızca EK-1A (dönem içi staj henüz açık değil)",
    22: "yalnızca EK-1A (dönem içi staj henüz açık değil)",
    33: "EK-3 onayı sabit satırla yazılır, okunan değer içermez (test_bildirim'de denenir)",
}


MADDE_ACIKLAMALARI = {no: aciklama for no, _, aciklama, *_ in KONTROL_LISTESI}


def _kural_degil(satir: str):
    """Satır sorunu söyler; kontrol listesindeki kural cümlesi satırda geçmez."""
    gecen = [no for no, aciklama in MADDE_ACIKLAMALARI.items() if aciklama in satir]
    assert not gecen, (satir, gecen)


def test_her_maddenin_degersiz_sorun_yazisi_var():
    assert SORUN_YAZILARI.keys() == MADDE_ACIKLAMALARI.keys()
    for no in SORUN_YAZILARI:
        for alanlar in ([], ["Doğum tarihi", "Telefon"]):
            yazi = degersiz_sorun(no, alanlar)
            assert yazi.endswith(".") and "{" not in yazi
            _kural_degil(yazi)
    assert degersiz_sorun(4, ["Doğum tarihi", "Telefon"]) == "EK-1'de boş alanlar var: Doğum tarihi, Telefon."
    assert degersiz_sorun(4, []) == "EK-1'de boş alanlar var."


# Ekrandaki yazısı okunan değer içeren maddelerin mesajdaki karşılığı
@pytest.mark.parametrize("no, beklenen", [
    (6, "EK-1'deki ad soyad ya da öğrenci numarası hesabınızdakiyle uyuşmuyor."),
    (14, "EK-1'deki staj tarihleri ya da cumartesi cevabı, seçtiğiniz staj günleriyle uyuşmuyor."),
    (17, "EK-1'deki bitiş tarihi, başlama tarihi ve gün sayısıyla uyuşmuyor."),
    (47, "EK-1'deki telefonunuz geçerli bir cep telefonu numarası değil."),
    (53, "EK-1'deki yetkili adı hatalı yazılmış."),
    (54, "EK-1'deki onay tarihi geçerli değil ya da form staj başlangıcından yeterince önce yüklenmemiş."),
])
def test_deger_iceren_yazi_yerine_sorun_yazisi(db, no, beklenen):
    satirlar, _, _ = kur(db, **SENARYOLAR[no])
    assert beklenen in satirlar


def test_butun_maddeler_kapsaniyor():
    """Başvuru belgelerine (EK-1, EK-2, EK-3) bakan ve öğrenciye dönebilen her madde bir senaryoda denenir."""
    ogrenciye_donen = {no for no, belge, _, _, sonuc, _ in KONTROL_LISTESI
                       if sonuc in (MESAJ, SORU, DURUR) and re.search(r"EK-1\b|EK-2|EK-3|Hepsi", belge)}
    assert ogrenciye_donen - KAPSAM_DISI.keys() == set(SENARYOLAR)


@pytest.mark.parametrize("no", sorted(SENARYOLAR))
def test_madde_satiri_okunan_deger_icermez(db, no):
    satirlar, kalan, degerler = kur(db, **SENARYOLAR[no])
    assert no in kalan, f"{no}. madde bu senaryoda tutmamalıydı; tutmayanlar: {sorted(kalan)}"
    assert satirlar
    for satir in satirlar:
        assert not sizanlar(satir, degerler), (satir, sizanlar(satir, degerler))
        _kural_degil(satir)
        assert not re.search(r"\(\d+\)|\d+\. madde", satir)           # kontrol numarası görünmez


# Her alan boş ve biçimsiz okunduğunda da (hangi madde tutmazsa tutmasın) satırlarda okunan değer yok
_DEGERLER = {"tarih": [None, "31.12.2031", "02.06.2027", "Zqx"], "telefon": [None, "0212 999 88 77", "12345"],
             "metin": [None, "Zqxw 98765432"], "bolum": [None, "Zqxw"],
             "iban": [None, "TR99 0000 1111 2222 3333 4444 55"], "tutar": [None, "999999", "Zqx"]}
ALAN_DURUMLARI = ([("EK-1", a.anahtar, d) for a in EK1.alanlar for d in _DEGERLER[a.tur]]
                  + [("EK-2", a.anahtar, d) for a in EK2.alanlar for d in _DEGERLER[a.tur]])


@pytest.mark.parametrize("belge, alan, deger", ALAN_DURUMLARI)
def test_alan_bozulunca_satirlar_okunan_deger_icermez(db, belge, alan, deger):
    if belge == "EK-1":
        satirlar, _, degerler = kur(db, ek1={alan: deger})
    else:
        satirlar, _, degerler = kur(db, ucretli=True, ek2={alan: deger})
    for satir in satirlar:
        _kural_degil(satir)
        assert not sizanlar(satir, degerler), (satir, sizanlar(satir, degerler))


def test_uyruktaki_tc_ekran_yazisini_degistirmez(db):
    """Uyruk "T.C." okununca "T.C. kimlik numarası geçerli değil" yazısı okunan değer içeriyor sayılmaz."""
    satirlar, _, _ = kur(db, ek1={"tc_kimlik_no": "12345678901", "uyruk": "T.C."})
    assert any(s.startswith("EK-1'deki T.C. kimlik numarası geçerli değil.") for s in satirlar), satirlar
