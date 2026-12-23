"""Eksik listesi: mesajdaki her satır.

19 Aralık 2026 kararı: öğrenci ekranda ne görüyorsa mesajda da onu görür. Bir maddenin ekrandaki
sorun yazısı belgeden okunan bir değeri içermiyorsa o yazı kullanılır; içeriyorsa yerine maddenin
değer içermeyen sorun yazısı (metinler.SORUN_YAZILARI) gelir. Kontrol numarası öğrenciye görünmez, yalnızca kayıtta durur.
"""

import re
from dataclasses import dataclass, field
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import ayarlar, staj_sonu
from app import basvuru_islemleri as bi
from app.bildirim.metinler import degersiz_sorun
from app.gecerli import GecerliBelge
from app.kontrol_listesi import SORU, donem_maddeleri   # SORU: öğrenciye ekranda sorulan soru
from app.ek1_bicim import tarih_bicimi_coz
from app.kontroller import DUR, OGRENCI, etiket
from app.metin import tr_kucuk
from app.modeller import Basvuru, BasvuruDurumu, Izin
from app.tarih import AY_ADLARI

SORU_SATIRI = "Ekranda cevaplaman gereken bir soru var."
IZIN_SATIRI = "Başvurun hocanın iznini bekliyor."
EK1_YOK_SATIRI = "EK-1 yüklenmedi."
ONAY_SATIRI = "EK-3'ü okuyup onay kutusunu işaretlemelisin."   # öğrenci ekranındaki yazı


@dataclass
class EksikListesi:
    satirlar: list[str] = field(default_factory=list)   # öğrencinin yapacağı işler
    bilgi: list[str] = field(default_factory=list)      # bilgi satırları (izin bekleniyor); tek başına mesaj göndermez
    maddeler: list[int] = field(default_factory=list)   # kayıt için kontrol numaraları

    @property
    def var(self) -> bool:
        return bool(self.satirlar)

    def hepsi(self) -> list[str]:
        return self.satirlar + self.bilgi


# --- okunan değer mesajda geçiyor mu ------------------------------------------------


def _tarih_bicimleri(deger: str) -> set[str]:
    """Okunan bir tarihin mesajda görünebileceği bütün yazılışları.

    Okunan tarih formdaki gibi kaydedilir (26.07.2027, 26/07/2027, 26 Temmuz 2027); kontrol mesajı
    ise onu başka biçimde yazabilir ("26 Temmuz 2027 Pazartesi"). Hangisiyle okunduysa hepsi aranır.
    """
    g = None
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", deger):
        try:
            g = date.fromisoformat(deger)
        except ValueError:
            g = None
    if g is None:
        g = tarih_bicimi_coz(deger)
    if g is None:
        return set()
    ay = AY_ADLARI[g.month - 1]
    return {g.isoformat(), g.strftime("%d.%m.%Y"), f"{g.day}.{g.month}.{g.year}", g.strftime("%d/%m/%Y"),
            f"{g.day}/{g.month}/{g.year}", g.strftime("%d-%m-%Y"), f"{g.day} {ay} {g.year}", f"{g.day} {ay}"}


def okunan_degerler(belgeler: list[GecerliBelge | None]) -> set[str]:
    """Belgelerden okunan (ve öğrencinin düzelttiği) bütün değerler; işaretler (var/yok) değil."""
    degerler: set[str] = set()
    for gb in belgeler:
        if gb is None:
            continue
        for a in gb.alanlar.values():
            for d in (a.deger, a.okunan):
                if a.anahtar == "uyruk" and tr_kucuk(str(d or "")).strip() in ("t.c.", "tc", "t.c"):
                    continue        # "T.C. kimlik no" yazısında da geçer; okunan değer sayılmaz
                if d and str(d).strip():
                    d = str(d).strip()
                    degerler.add(d)
                    degerler |= _tarih_bicimleri(d)
        for bolum in gb.kase_bolumleri.values():
            for k in ("telefon", "eposta"):
                if bolum.get(k):
                    degerler.add(str(bolum[k]).strip())
    return degerler


_HARF = "0-9a-zçğıöşüâîû"
_AYRAC = re.compile(r"[\s.\-/()]")


def deger_iceriyor(metin: str, degerler: set[str]) -> bool:
    """Metin okunan değerlerden birini içeriyor mu? Kısa değerler (E, H, 14) tam sözcük olarak aranır.
    Uzun sayılar (telefon, IBAN, TC) boşluk ve noktalardan bağımsız aranır: "0555 000 00 01" = "05550000001"."""
    sade = tr_kucuk(metin)
    bitisik = _AYRAC.sub("", sade)
    for d in degerler:
        d = tr_kucuk(d)
        if len(d) >= 4:
            if d in sade:
                return True
        elif re.search(rf"(?<![{_HARF}]){re.escape(d)}(?![{_HARF}])", sade):
            return True
        d_bitisik = _AYRAC.sub("", d)
        if sum(ch.isdigit() for ch in d_bitisik) >= 6 and d_bitisik in bitisik:
            return True
    return False


# --- liste ------------------------------------------------------------------------


def _sorun_yazisi(sonuc, degerler: set[str]) -> str:
    """Ekrandaki yazı; okunan değer içeriyorsa maddenin değersiz sorun yazısı. Belge adı geçmiyorsa başa eklenir."""
    belgeler = list(dict.fromkeys(a["belge"] for a in sonuc.alanlar or []))
    if sonuc.mesaj and not deger_iceriyor(sonuc.mesaj, degerler):
        yazi = sonuc.mesaj.strip()
    else:
        yazi = degersiz_sorun(sonuc.no, list(dict.fromkeys(etiket(a["alan"]) for a in sonuc.alanlar or [])))
    if belgeler and not any(b in yazi for b in belgeler):
        yazi = f"{', '.join(belgeler)}: {yazi}"
    return yazi


def staj_sonu_listesi(db: Session, basvuru: Basvuru) -> EksikListesi:
    """Staj sonunda öğrencinin yapacakları: defterdeki sorunlar ve henüz gelmeyen belgeler.
    Bu yazılarda belgeden okunan değer yoktur; sicil fişi kontrolleri (34-37) hiç girmez."""
    s = staj_sonu.hesapla(db, basvuru)
    sorunlar = [x for x in s.sonuclar if x.sonuc in (OGRENCI, DUR) and x.no not in staj_sonu.SICIL_MADDELERI]
    return EksikListesi(satirlar=[x.mesaj or degersiz_sorun(x.no, []) for x in sorunlar] + s.eksikler(),
                        maddeler=[x.no for x in sorunlar])


def eksik_listesi(db: Session, basvuru: Basvuru) -> EksikListesi:
    """Başvurunun şu anki eksikleri. Kontroller yeniden hesaplanır; hiçbir şey kaydedilmez."""
    liste = EksikListesi()
    durum = bi.durum_hesapla(db, basvuru)
    maddeler = donem_maddeleri(db, basvuru.donem_id)
    degerler = okunan_degerler([durum.ek1, durum.ek2])

    if basvuru.durum == BasvuruDurumu.duzeltme_istendi.value:
        notu = bi.hoca_notu(db, basvuru)
        liste.satirlar.append(f"Komisyon başkanının istediği düzeltme: \"{notu}\"" if notu
                              else "Komisyon başkanı düzeltme istedi.")
    if durum.ek1 is None:
        liste.satirlar.append(EK1_YOK_SATIRI)

    izin_bekliyor = db.scalar(select(Izin.id).where(Izin.basvuru_id == basvuru.id, Izin.durum == "bekliyor")
                              .limit(1)) is not None
    soru_eklendi = False
    for s in durum.sonuclar:
        if s.sonuc not in (OGRENCI, DUR):
            continue
        madde = maddeler.get(s.no)
        if madde is None:
            continue
        if s.sonuc == DUR and izin_bekliyor and s.no in (15, 18):
            if IZIN_SATIRI not in liste.bilgi:
                liste.bilgi.append(IZIN_SATIRI)
            liste.maddeler.append(s.no)
            continue
        if madde.sorun_olursa == SORU:
            if not soru_eklendi:
                liste.satirlar.append(SORU_SATIRI)
                soru_eklendi = True
            liste.maddeler.append(s.no)
            continue
        satir = _sorun_yazisi(s, degerler)
        if satir not in liste.satirlar:
            liste.satirlar.append(satir)
        liste.maddeler.append(s.no)

    if durum.ek1 is not None:
        ek3 = bi.ek3_olustur(durum)
        sari = [h["baslik"] for h in ek3["ogrenci_bilgileri"] + ek3["isletme_bilgileri"] if h["sari"]]
        if sari:
            liste.satirlar.append("EK-3'te sarı alanlar dolmadı: " + ", ".join(sari) + ".")
    onay_gerekli = ayarlar.acik_mi(db, basvuru.donem_id, "ek3_onay_kutusu")
    if (onay_gerekli and durum.gecerli_onay is None and durum.ek1 is not None
            and basvuru.durum != BasvuruDurumu.duzeltme_istendi.value):
        liste.satirlar.append(ONAY_SATIRI)
    return liste
