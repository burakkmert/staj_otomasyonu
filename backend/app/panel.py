"""Yönetim paneli (taslak 8, güncel_ayarlar 12. bölüm). Yalnızca komisyon başkanı kullanır.

Değişiklik türleri:
- ayar:       tek tuşla açılıp kapanan şartlar, sayılar, form sürümleri (dönemin ayarları)
- madde:      kontrol listesindeki bir maddeyi açar ya da kapatır (sabit iki madde kilitli)
- madde_ekle: başkanın eklediği madde; sistem kontrol etmez, hoca elle bakar
- donem:      başvuru döneminin açılışı ya da kapanışı
- takvim:     dönemin akademik yılındaki bir takvim olayı (bütünleme, finaller ...)

Kurallar:
- Değişiklik o dönemin başvurularına hemen uygulanır; önceki dönemler değişmez.
- Öğrencideki başvurular yeniden kontrol edilir: kaldırılan şart yüzünden bekleyen ilerler,
  eklenen şart eksikse "Eksik var"a döner.
- "Komisyonda" olan başvuru yalnızca yeni şart o başvuruda tutmuyorsa "Eksik var"a döner
  (18 Aralık kararı). Onaylanan, büroda ve stajda olan değişmez.
- Staj sonu (19 Aralık kararı): "Belgeler bekleniyor" başvuru, kaldırılan şart yüzünden bekliyorsa
  "Değerlendirmede"ye ilerler; "Değerlendirmede" olan, eklenen şart eksikse "Belgeler bekleniyor"a
  döner. Tamamlanan staj açılmaz.
- Hiçbir şey silinmez: madde kapatılır. Her değişiklik geçmişe yazılır ve geri alınabilir.
- Kaydetmeden önce kaç başvurunun etkileneceği gösterilir (önizleme aynı işlemi geri alınan bir
  ara kayıtta yapar).
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import ayarlar, staj_sonu
from app.basvuru_islemleri import (
    DURUM_METINLERI, IsKuraliHatasi, akademik_yil, durum_degistir, durum_hesapla, islem_yaz, yeniden_kontrol,
)
from app.kontrol_listesi import HOCAYA, SART_MADDELERI, donem_maddeleri, sart_ile_duranlar
from app.bildirim.kurallar import panel_bildirimi, panel_staj_sonu_bildirimi
from app.kontroller import ENGELLEYEN
from app.modeller import (
    OGRENCIDE_DURUMLAR, AkademikTakvim, Basvuru, BasvuruDurumu, Donem, KontrolMaddesi, Kullanici, PanelGecmisi,
)
from app.takvim import bahar_butunlemesi_son_gun
from app.tarih import en_erken_baslangic, okunur_tarih

# --- panelde görünen ayarlar ----------------------------------------------------------------

# (ad, etiket, açıklama) — taslak 8 "İstenen belgeler ve şartlar"
SARTLAR = [
    ("staj_defteri", "Staj defteri", "Her gün için bir sayfa"),
    ("vlog", "Vlog", "En az {vlog_en_az_dakika} dakika"),
    ("sicil_fisi", "Sicil fişi", "Komisyon yükler"),
    ("ek2", "EK-2", "Ücret alan öğrenciden"),
    ("banka_dekontu", "Banka dekontu", "Staj bitince"),
    ("ek3_onay_kutusu", "EK-3 onay kutusu", "Gönderimden önce"),
    ("telegram_bildirimi", "Telegram bildirimi", "Kapanırsa e-posta gider"),
]

# (ad, etiket, birim, en küçük) — taslak 8 "Sayılar"; ilk beşi taslaktakiler
SAYILAR = [
    ("staj_suresi_is_gunu", "Staj süresi", "iş günü", 1),
    # yaz stajında güz yarıyılı başlangıcından, dönem içinde bitişten sayılır
    ("teslim_suresi_gun", "Teslim süresi", "gün", 1),
    ("hatirlatma_araligi_gun", "Hatırlatma aralığı", "gün", 1),
    ("en_cok_hatirlatma", "En çok hatırlatma", "kez", 0),
    ("hatirlatma_onay_gun_kala", "Onay gelmediyse hatırlatma, staja", "gün kala", 1),
    ("hatirlatma_dilekce_gun_kala", "Dilekçe hatırlatması, staja", "gün kala", 1),
    ("dilekce_en_az_gun", "Tarih değişikliği dilekçesi, en az", "gün önce", 1),
    ("hatirlatma_sgk_gun_kala", "SGK kontrolü hatırlatması, staja", "gün kala", 1),
    ("hatirlatma_teslim_gun_once", "Defter ve sicil fişi hatırlatması, son teslimden", "gün önce", 1),
    ("net_asgari_ucret", "Net asgari ücret", "TL", 0),
    ("zorunlu_staj_sayisi", "Zorunlu staj sayısı", "staj", 1),
    ("donem_ici_haftalik_en_az_gun", "Dönem içi stajda haftada en az", "gün", 1),
    ("basvuru_ek_sure_gun", "Başvuru sistemi, ilan edilen son günden sonra", "gün daha açık", 0),
    ("donem_ici_basvuru_son_gun", "Dönem içi başvuru, her ayın en geç", "günü", 1),
    ("teslim_en_az_gun_once", "EK-1, staj başlangıcından en az (değilse geç başvuru)", "gün önce yüklenir", 0),
    ("ucret_alt_sinir_yuzde", "Ücret, net asgari ücretin en az", "yüzdesi", 0),
    ("vlog_en_az_dakika", "Vlog en az", "dakika", 1),
    ("sicil_gecme_ortalama", "Sicil fişi not ortalaması (A=4, D=1), geçmek için en az", "puan", 1),
    ("en_buyuk_dosya_mb", "En büyük dosya", "MB", 1),
    ("defter_en_buyuk_mb", "Staj defteri (PDF) en büyük", "MB", 1),
    ("belge_okunamadi_esik_yuzde", "Belge okunamadı sayılır, belirsiz alan oranı", "yüzdeden fazlaysa", 1),
]
SAYI_ADLARI = {s[0]: s for s in SAYILAR}
SART_ADLARI = {s[0]: s for s in SARTLAR}
BOS_KALABILEN_SAYILAR = {"net_asgari_ucret"}

TAKVIM_OLAYLARI = {
    "guz_finalleri": "Güz finalleri",
    "guz_butunlemesi": "Güz bütünlemesi",
    "bahar_yariyili": "Bahar yarıyılı",
    "bahar_finalleri": "Bahar finalleri",
    "bahar_butunlemesi": "Bahar bütünlemesi",
    "yaz_ogretimi": "Yaz öğretimi",
    "guz_yariyili": "Güz yarıyılı",
}
FORMLAR = ("EK-1", "EK-1A", "EK-2")
ETKILENEN_DURUMLAR = set(OGRENCIDE_DURUMLAR) | {BasvuruDurumu.komisyonda}
STAJ_SONU_DURUMLARI = {BasvuruDurumu.belgeler_bekleniyor, BasvuruDurumu.degerlendirmede}


# --- okunur metinler -----------------------------------------------------------------------


def _tarih(deger) -> str:
    if not deger:
        return "boş"
    gun = deger if isinstance(deger, date) else date.fromisoformat(str(deger))
    return okunur_tarih(gun)


def _form_metni(f: dict) -> str:
    rev = f"Rev. {f.get('revizyon_no')}, {_tarih(f.get('revizyon_tarihi'))}"
    surumler = f.get("gecerli_surumler")
    if surumler and len(surumler) > 1:
        rev = "geçerli sürümler: " + "; ".join(
            f"Rev. {s['revizyon_no']}, {_tarih(s.get('revizyon_tarihi'))}" for s in surumler)
    return f"{f.get('dokuman_no')}, {rev}"


def etiket(tur: str, anahtar: str, db: Session | None = None, donem_id: int | None = None) -> str:
    if tur == "ayar":
        if anahtar in SART_ADLARI:
            return SART_ADLARI[anahtar][1]
        if anahtar in SAYI_ADLARI:
            return SAYI_ADLARI[anahtar][1]
        if anahtar.startswith("form_surumleri:"):
            return f"{anahtar.split(':', 1)[1]} form sürümü"
        return anahtar
    if tur in ("madde", "madde_ekle"):
        return f"Kontrol {anahtar}"
    if tur == "donem":
        return {"acilis": "Başvuru açılışı", "kapanis": "Başvuru kapanışı"}[anahtar]
    if tur == "takvim":
        return TAKVIM_OLAYLARI.get(anahtar, anahtar)
    return anahtar


def deger_metni(tur: str, anahtar: str, deger: Any) -> str:
    if deger is None:
        return "girilmedi" if tur == "ayar" else "yok"
    if tur == "ayar" and anahtar in SART_ADLARI or tur in ("madde",):
        return "Açık" if deger.get("acik") else "Kapalı"
    if tur == "madde_ekle":
        return f"{deger.get('aciklama')} ({'açık' if deger.get('acik') else 'kapalı'})"
    if tur == "ayar" and anahtar in SAYI_ADLARI:
        sayi = deger.get("deger")
        if sayi is None:
            return "girilmedi"
        return f"{sayi:g} {SAYI_ADLARI[anahtar][2]}" if isinstance(sayi, (int, float)) else str(sayi)
    if tur == "ayar" and anahtar.startswith("form_surumleri:"):
        return _form_metni(deger)
    if tur == "donem":
        return _tarih(deger)
    if tur == "takvim":
        return f"{_tarih(deger.get('baslangic'))} - {_tarih(deger.get('bitis'))}"
    return str(deger)


# --- değerleri okuma ve yazma --------------------------------------------------------------


def _ayar_satiri(db: Session, donem_id: int, ad: str):
    from app.ayarlar import _ayar

    return _ayar(db, donem_id, ad)


def _takvim_olayi(db: Session, donem: Donem, olay: str) -> AkademikTakvim | None:
    return db.scalar(select(AkademikTakvim).where(
        AkademikTakvim.akademik_yil == akademik_yil(donem.yil), AkademikTakvim.olay == olay))


def simdiki_deger(db: Session, donem: Donem, tur: str, anahtar: str) -> Any:
    if tur == "ayar":
        if anahtar.startswith("form_surumleri:"):
            return (ayarlar.deger(db, donem.id, "form_surumleri") or {}).get(anahtar.split(":", 1)[1])
        a = _ayar_satiri(db, donem.id, anahtar)
        return {"acik": a.acik} if anahtar in SART_ADLARI else {"deger": a.deger}
    if tur in ("madde", "madde_ekle"):
        m = donem_maddeleri(db, donem.id).get(int(anahtar))
        if m is None:
            return None
        return {"acik": m.acik} if tur == "madde" else {"belge": m.belge, "aciklama": m.aciklama, "acik": m.acik}
    if tur == "donem":
        gun = getattr(donem, anahtar)
        return gun.isoformat() if gun else None
    if tur == "takvim":
        o = _takvim_olayi(db, donem, anahtar)
        return None if o is None else {"baslangic": o.baslangic.isoformat(), "bitis": o.bitis.isoformat()}
    raise IsKuraliHatasi(422, "Bilinmeyen değişiklik türü.")


def _gun_coz(deger, ad: str) -> date:
    try:
        return date.fromisoformat(str(deger))
    except ValueError:
        raise IsKuraliHatasi(422, f"{ad} geçerli bir tarih değil.") from None


def _sayi_coz(ad: str, deger: Any) -> int | float | None:
    _, etiket_, _, en_kucuk = SAYI_ADLARI[ad]
    if deger in (None, "") and ad in BOS_KALABILEN_SAYILAR:
        return None
    try:
        sayi = float(str(deger).replace(",", "."))
    except (TypeError, ValueError):
        raise IsKuraliHatasi(422, f"{etiket_} için bir sayı yazın.") from None
    if sayi < en_kucuk:
        raise IsKuraliHatasi(422, f"{etiket_} en az {en_kucuk} olmalı.")
    return int(sayi) if sayi.is_integer() else sayi


def _form_coz(tur: str, deger: Any) -> dict:
    if not isinstance(deger, dict) or not str(deger.get("dokuman_no") or "").strip():
        raise IsKuraliHatasi(422, f"{tur} için doküman numarasını yazın.")
    temiz = {"dokuman_no": str(deger["dokuman_no"]).strip(),
             "revizyon_no": str(deger.get("revizyon_no") or "").strip(),
             "revizyon_tarihi": deger.get("revizyon_tarihi") or None}
    if not temiz["revizyon_no"]:
        raise IsKuraliHatasi(422, f"{tur} için revizyon numarasını yazın.")
    if temiz["revizyon_tarihi"]:
        temiz["revizyon_tarihi"] = _gun_coz(temiz["revizyon_tarihi"], "Revizyon tarihi").isoformat()
    if tur == "EK-1":
        surumler = []
        for s in deger.get("gecerli_surumler") or []:
            no = str(s.get("revizyon_no") or "").strip()
            if not no:
                raise IsKuraliHatasi(422, "Her geçerli EK-1 sürümü için revizyon numarasını yazın.")
            tarih = s.get("revizyon_tarihi") or None
            surumler.append({"revizyon_no": no,
                             "revizyon_tarihi": _gun_coz(tarih, "Revizyon tarihi").isoformat() if tarih else None})
        if not surumler:
            surumler = [{"revizyon_no": temiz["revizyon_no"], "revizyon_tarihi": temiz["revizyon_tarihi"]}]
        if not any(s == {"revizyon_no": temiz["revizyon_no"], "revizyon_tarihi": temiz["revizyon_tarihi"]}
                   for s in surumler):
            raise IsKuraliHatasi(422, "Güncel EK-1 sürümü geçerli sürümler arasında da olmalı.")
        ilk_yayin = deger.get("ilk_yayin_tarihi") or None
        temiz.update({
            "ilk_yayin_tarihi": _gun_coz(ilk_yayin, "İlk yayın tarihi").isoformat() if ilk_yayin else None,
            "sayfa_no": str(deger.get("sayfa_no") or "1/1").strip(),
            "gecerli_surumler": surumler,
        })
    return temiz


def _yaz(db: Session, donem: Donem, tur: str, anahtar: str, deger: Any, kullanici_id: int | None) -> Any:
    """Değeri doğrular, yazar ve geçmişe yazılacak (temizlenmiş) değeri döndürür."""
    if tur == "ayar":
        if anahtar in SART_ADLARI:
            acik = bool((deger or {}).get("acik"))
            ayarlar.degistir(db, donem.id, anahtar, degistiren_id=kullanici_id, yeni_acik=acik)
            return {"acik": acik}
        if anahtar in SAYI_ADLARI:
            sayi = _sayi_coz(anahtar, (deger or {}).get("deger"))
            ayarlar.degistir(db, donem.id, anahtar, degistiren_id=kullanici_id, yeni_deger=sayi)
            return {"deger": sayi}
        if anahtar.startswith("form_surumleri:"):
            form = anahtar.split(":", 1)[1]
            if form not in FORMLAR:
                raise IsKuraliHatasi(422, "Bilinmeyen form.")
            temiz = _form_coz(form, deger)
            hepsi = dict(ayarlar.deger(db, donem.id, "form_surumleri") or {})
            hepsi[form] = temiz
            ayarlar.degistir(db, donem.id, "form_surumleri", degistiren_id=kullanici_id, yeni_deger=hepsi)
            return temiz
        raise IsKuraliHatasi(422, "Bu ayar panelden değiştirilemez.")
    if tur == "madde":
        m = donem_maddeleri(db, donem.id).get(int(anahtar))
        if m is None:
            raise IsKuraliHatasi(404, "Kontrol bulunamadı.")
        if m.sabit:
            raise IsKuraliHatasi(409, f"{m.no} numaralı kontrol sabit kuraldır; kapatılamaz.")
        m.acik = bool((deger or {}).get("acik"))
        return {"acik": m.acik}
    if tur == "madde_ekle":
        m = donem_maddeleri(db, donem.id).get(int(anahtar))
        if m is None:
            raise IsKuraliHatasi(404, "Kontrol bulunamadı.")
        m.acik = bool((deger or {}).get("acik"))       # eklenen madde silinmez, kapatılır
        return {"belge": m.belge, "aciklama": m.aciklama, "acik": m.acik}
    if tur == "donem":
        if anahtar not in ("acilis", "kapanis"):
            raise IsKuraliHatasi(422, "Bilinmeyen dönem bilgisi.")
        gun = _gun_coz(deger, etiket(tur, anahtar))
        acilis = gun if anahtar == "acilis" else donem.acilis
        kapanis = gun if anahtar == "kapanis" else donem.kapanis
        if acilis and kapanis and acilis > kapanis:
            raise IsKuraliHatasi(422, "Başvuru kapanışı açılıştan önce olamaz.")
        setattr(donem, anahtar, gun)
        return gun.isoformat()
    if tur == "takvim":
        if anahtar not in TAKVIM_OLAYLARI:
            raise IsKuraliHatasi(422, "Bilinmeyen takvim olayı.")
        bas = _gun_coz((deger or {}).get("baslangic"), "Başlangıç")
        son = _gun_coz((deger or {}).get("bitis"), "Bitiş")
        if bas > son:
            raise IsKuraliHatasi(422, "Bitiş başlangıçtan önce olamaz.")
        olay = _takvim_olayi(db, donem, anahtar)
        if olay is None:
            olay = AkademikTakvim(akademik_yil=akademik_yil(donem.yil), olay=anahtar, baslangic=bas, bitis=son)
            db.add(olay)
        olay.baslangic, olay.bitis = bas, son
        return {"baslangic": bas.isoformat(), "bitis": son.isoformat()}
    raise IsKuraliHatasi(422, "Bilinmeyen değişiklik türü.")


# --- başvurulara uygulama ------------------------------------------------------------------


def _engeller(db: Session, b: Basvuru) -> set[int]:
    return {s.no for s in durum_hesapla(db, b, gonderim=True).sonuclar if s.sonuc in ENGELLEYEN}


def _etkilenecekler(db: Session, donem: Donem, durumlar=ETKILENEN_DURUMLAR) -> list[Basvuru]:
    return db.scalars(select(Basvuru).where(
        Basvuru.donem_id == donem.id, Basvuru.durum.in_([d.value for d in durumlar]),
    ).order_by(Basvuru.id)).all()


def _uygula(db: Session, donem: Donem, tur: str, anahtar: str, deger: Any, kullanici_id: int | None,
            neden: str) -> tuple[Any, dict]:
    """Değişikliği yazar, başvuruları yeniden kontrol eder. (temiz değer, etki) döndürür."""
    basvurular = _etkilenecekler(db, donem)
    onceki_engel = {b.id: _engeller(db, b) for b in basvurular if b.durum == BasvuruDurumu.komisyonda.value}
    onceki_durum = {b.id: b.durum for b in basvurular}
    sondakiler = _etkilenecekler(db, donem, STAJ_SONU_DURUMLARI)
    temiz = _yaz(db, donem, tur, anahtar, deger, kullanici_id)
    db.flush()
    eksige_donen, ilerleyen, geri_giden = 0, 0, 0
    for b in basvurular:
        if b.durum == BasvuruDurumu.komisyonda.value:
            sonuc = yeniden_kontrol(db, b, kullanici_id, neden, gonderim=True)
            yeni_engel = {s.no for s in sonuc.sonuclar if s.sonuc in ENGELLEYEN} - onceki_engel[b.id]
            if yeni_engel:
                durum_degistir(db, b, BasvuruDurumu.eksik_var, kullanici_id,
                               f"{neden} Yeni şart bu başvuruda tutmuyor; öğrenci tamamlamalı.")
                panel_bildirimi(db, b)     # öğrenciye mesaj (önizlemede kayıt geri alınır, mesaj gitmez)
        else:
            yeniden_kontrol(db, b, kullanici_id, neden)
        if b.durum == onceki_durum[b.id]:
            continue
        if b.durum == BasvuruDurumu.eksik_var.value:
            eksige_donen += 1
        elif b.durum == BasvuruDurumu.onay_bekliyor.value:
            ilerleyen += 1
        else:
            geri_giden += 1
    belgelere_donen, degerlendirmeye_gecen = 0, 0
    for b in sondakiler:
        onceki = b.durum
        staj_sonu.yeniden_kontrol(db, b, kullanici_id, neden, geri_don=True)
        if b.durum == onceki:
            continue
        if b.durum == BasvuruDurumu.belgeler_bekleniyor.value:
            belgelere_donen += 1
            panel_staj_sonu_bildirimi(db, b)
        else:
            degerlendirmeye_gecen += 1
    return temiz, {
        "donemdeki": db.scalar(select(func.count()).select_from(Basvuru).where(Basvuru.donem_id == donem.id)),
        "eksige_donen": eksige_donen, "ilerleyen": ilerleyen, "diger": geri_giden,
        "belgelere_donen": belgelere_donen, "degerlendirmeye_gecen": degerlendirmeye_gecen,
        "etkilenen": eksige_donen + ilerleyen + geri_giden + belgelere_donen + degerlendirmeye_gecen,
    }


def etki_metni(etki: dict) -> str:
    if etki["etkilenen"] == 0:
        return f"Hiçbir başvurunun durumu değişmez. Bu dönemde {etki['donemdeki']} başvuru var."
    parcalar = []
    if etki["eksige_donen"]:
        parcalar.append(f"{etki['eksige_donen']} başvuru \"Eksik var\" durumuna döner")
    if etki["ilerleyen"]:
        parcalar.append(f"{etki['ilerleyen']} başvuru ilerler (gönderilebilir olur)")
    if etki["belgelere_donen"]:
        parcalar.append(f"{etki['belgelere_donen']} başvuru \"Belgeler bekleniyor\" durumuna döner")
    if etki["degerlendirmeye_gecen"]:
        parcalar.append(f"{etki['degerlendirmeye_gecen']} başvuru \"Değerlendirmede\" olur")
    if etki["diger"]:
        parcalar.append(f"{etki['diger']} başvurunun durumu başka türlü değişir")
    return f"{etki['etkilenen']} başvuru etkilenir: " + ", ".join(parcalar) + ". Önceki dönemler değişmez."


def _neden(tur: str, anahtar: str, deger: Any) -> str:
    return f"Yönetim panelinde değişti: {etiket(tur, anahtar)} → {deger_metni(tur, anahtar, deger)}."


def onizle(db: Session, donem: Donem, tur: str, anahtar: str, deger: Any) -> dict:
    """Değişikliği geri alınan bir ara kayıtta dener; hiçbir şey kalıcı olmaz."""
    eski = simdiki_deger(db, donem, tur, anahtar)
    ara = db.begin_nested()
    try:
        temiz, etki = _uygula(db, donem, tur, anahtar, deger, None, _neden(tur, anahtar, deger))
    finally:
        ara.rollback()
    db.expire_all()
    return {**etki, "metin": etki_metni(etki), "etiket": etiket(tur, anahtar),
            "eski": deger_metni(tur, anahtar, eski), "yeni": deger_metni(tur, anahtar, temiz),
            "degisiklik_yok": eski == temiz}


def kaydet(db: Session, donem: Donem, tur: str, anahtar: str, deger: Any, kullanici: Kullanici,
           geri_alinan: PanelGecmisi | None = None) -> PanelGecmisi:
    eski = simdiki_deger(db, donem, tur, anahtar)
    neden = _neden(tur, anahtar, deger) if geri_alinan is None else \
        f"Yönetim panelinde geri alındı: {etiket(tur, anahtar)} → {deger_metni(tur, anahtar, deger)}."
    temiz, etki = _uygula(db, donem, tur, anahtar, deger, kullanici.id, neden)
    if temiz == eski:
        raise IsKuraliHatasi(409, "Değer zaten bu; değişiklik yok.")
    kayit = PanelGecmisi(donem_id=donem.id, tur=tur, anahtar=str(anahtar), eski=eski, yeni=temiz,
                         etkilenen=etki["etkilenen"], degistiren_id=kullanici.id,
                         geri_alinan_id=geri_alinan.id if geri_alinan else None)
    db.add(kayit)
    islem_yaz(db, "panel", kullanici_id=kullanici.id, eski=deger_metni(tur, anahtar, eski),
              yeni=deger_metni(tur, anahtar, temiz), neden=neden,
              ayrinti={"donem_id": donem.id, "tur": tur, "anahtar": str(anahtar), **etki})
    db.flush()
    return kayit


def madde_ekle(db: Session, donem: Donem, belge: str, aciklama: str, kullanici: Kullanici) -> PanelGecmisi:
    """Başkanın eklediği madde: sistem kontrol etmez, hoca elle bakar (12. bölüm, panelin sınırı)."""
    belge, aciklama = belge.strip(), aciklama.strip()
    if not belge or not aciklama:
        raise IsKuraliHatasi(422, "Yeni kontrol için belgeyi ve açıklamayı yazın.")
    no = (db.scalar(select(func.max(KontrolMaddesi.no)).where(KontrolMaddesi.donem_id == donem.id)) or 0) + 1
    db.add(KontrolMaddesi(donem_id=donem.id, no=no, belge=belge[:50], aciklama=aciklama[:300],
                          karar_veren="Hoca (elle)", sorun_olursa=HOCAYA, sabit=False, acik=True))
    db.flush()
    yeni = {"belge": belge[:50], "aciklama": aciklama[:300], "acik": True}
    kayit = PanelGecmisi(donem_id=donem.id, tur="madde_ekle", anahtar=str(no), eski=None, yeni=yeni,
                         etkilenen=0, degistiren_id=kullanici.id)
    db.add(kayit)
    islem_yaz(db, "panel", kullanici_id=kullanici.id, yeni=aciklama[:300],
              neden=f"Yönetim panelinde kontrol eklendi ({no}); komisyon elle bakar.",
              ayrinti={"donem_id": donem.id, "tur": "madde_ekle", "anahtar": str(no)})
    db.flush()
    return kayit


def geri_alma_degeri(kayit: PanelGecmisi) -> Any:
    """Geri almada yazılacak değer. Eklenen madde silinmez, kapatılır."""
    if kayit.tur == "madde_ekle" and kayit.eski is None:
        return {**kayit.yeni, "acik": False}
    return kayit.eski


# --- panel ekranı ----------------------------------------------------------------------------


def oneri(db: Session, donem: Donem) -> dict:
    """Panelde dönem kutusunun altındaki bilgi: en erken staj başlangıcı ve sistemin kapandığı an.
    Başvuru tarihleri artık hesaplanmaz; başkan ilan edilen tarihleri girer (23 Aralık 2026)."""
    butunleme = bahar_butunlemesi_son_gun(db, akademik_yil(donem.yil))
    en_erken = en_erken_baslangic(butunleme) if butunleme else None
    parcalar = []
    if donem.kapanis is not None:
        ek = ayarlar.deger(db, donem.id, "basvuru_ek_sure_gun") or 0
        kapanma = donem.kapanis + timedelta(days=ek + 1)
        parcalar.append(f"Sistem {okunur_tarih(kapanma)} 00:00'da kapanır.")
    if en_erken is not None:
        parcalar.append(f"En erken staj başlangıcı {okunur_tarih(en_erken)}.")
    else:
        parcalar.append("Bütünleme tarihi girilmedi; en erken başlangıç hesaplanamaz.")
    return {"butunleme_son_gun": butunleme, "en_erken": en_erken, "acilis": donem.acilis,
            "kapanis": donem.kapanis, "metin": " ".join(parcalar)}


def gecmis(db: Session, donem: Donem, adet: int = 50) -> list[dict]:
    kayitlar = db.execute(
        select(PanelGecmisi, Kullanici).outerjoin(Kullanici, Kullanici.id == PanelGecmisi.degistiren_id)
        .where(PanelGecmisi.donem_id == donem.id).order_by(PanelGecmisi.id.desc()).limit(adet)
    ).all()
    return [{
        "id": k.id, "tur": k.tur, "anahtar": k.anahtar, "etiket": etiket(k.tur, k.anahtar),
        "eski": deger_metni(k.tur, k.anahtar, k.eski), "yeni": deger_metni(k.tur, k.anahtar, k.yeni),
        "etkilenen": k.etkilenen, "geri_alma": k.geri_alinan_id is not None,
        "kim": None if u is None else (u.ad_soyad or u.eposta), "zaman": k.zaman,
    } for k, u in kayitlar]


def panel_verisi(db: Session, donem: Donem) -> dict:
    sartlar = []
    for ad, etiket_, aciklama in SARTLAR:
        sartlar.append({"ad": ad, "etiket": etiket_,
                        "aciklama": aciklama.format(vlog_en_az_dakika=ayarlar.deger(db, donem.id, "vlog_en_az_dakika")),
                        "acik": ayarlar.acik_mi(db, donem.id, ad), "durdurdugu": list(SART_MADDELERI.get(ad, ()))})
    sayilar = [{"ad": ad, "etiket": e, "birim": b, "en_kucuk": k, "deger": ayarlar.deger(db, donem.id, ad),
                "bos_kalabilir": ad in BOS_KALABILEN_SAYILAR} for ad, e, b, k in SAYILAR]
    duran = sart_ile_duranlar(db, donem.id)
    maddeler = [{
        "no": m.no, "belge": m.belge, "aciklama": m.aciklama, "karar_veren": m.karar_veren,
        "sorun_olursa": m.sorun_olursa, "sabit": m.sabit, "acik": m.acik or m.sabit,
        "eklenen": m.karar_veren == "Hoca (elle)",
        "sartla_durdu": None if m.sabit or m.no not in duran else SART_ADLARI[duran[m.no]][1],
    } for m in sorted(donem_maddeleri(db, donem.id).values(), key=lambda m: m.no)]
    takvim = db.scalars(select(AkademikTakvim).where(AkademikTakvim.akademik_yil == akademik_yil(donem.yil))
                        .order_by(AkademikTakvim.baslangic)).all()
    formlar = ayarlar.deger(db, donem.id, "form_surumleri") or {}
    return {
        "donem": {"id": donem.id, "yil": donem.yil, "staj_turu": donem.staj_turu.value,
                  "acilis": donem.acilis, "kapanis": donem.kapanis, "akademik_yil": akademik_yil(donem.yil)},
        "oneri": oneri(db, donem),
        "sartlar": sartlar,
        "sayilar": sayilar,
        "maddeler": maddeler,
        "kapatilabilir": sum(not m["sabit"] for m in maddeler),
        "takvim": [{"olay": o.olay, "etiket": TAKVIM_OLAYLARI.get(o.olay, o.olay),
                    "baslangic": o.baslangic, "bitis": o.bitis} for o in takvim],
        "takvim_olaylari": [{"olay": k, "etiket": v} for k, v in TAKVIM_OLAYLARI.items()],
        "formlar": [{"form": f, **(formlar.get(f) or {})} for f in FORMLAR],
        "gecmis": gecmis(db, donem),
        "durum_metinleri": DURUM_METINLERI,
    }
