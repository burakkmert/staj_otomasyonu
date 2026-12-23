"""Okuma ölçütleri (docs/yol_haritası.md 12. bölüm): okunan formlar başvuruya çevrilir, uygulamanın
kendi kontrolleri çalıştırılır.

1. Ücret, tarih, gün sayısı ve cumartesi alanlarında "eminim" deyip yanlış okunan alan yok.
2. Boş kalması normal üç formda öğrenciye mesaj gitmez.
3. Hatalı 14 formun hepsinde hata yakalanır ya da form hocaya düşer.

Başvurular ayrı bir veritabanında (staj_deneme) açılır; bu veritabanı her denemede sıfırlanır,
gerçek başvurulara dokunulmaz. Ek istek gönderilmez: yalnızca denemede okunan cevaplar kullanılır.

Dönem içi başvuru henüz açık olmadığı için EK-1A'da başvuru açılmaz; yalnızca okuma ölçülür ve
işaretli gün sayısı dönem ayarındaki en az günle karşılaştırılır.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker

from app import ayarlar, saat
from app import basvuru_islemleri as bi
from app.baslangic_verisi import yukle
from app.belge_dosyasi import ozet, tur_bul
from app.bildirim.eksikler import ONAY_SATIRI, eksik_listesi
from app.gecerli import gun_sayisi_coz
from app.kontroller import ENGELLEYEN, HOCA
from app.modeller import Kullanici, Okuma, OkumaDurumu
from app.okuma.alanlar import BELGELER
from app.okuma.kontrol import alan_cevabi, alani_degerlendir, belge_kontrolu
from app.okuma_denemesi.karsilastirma import FormSonucu, Kalem, gunleri_coz
from app.pdf_inceleme import resimleri_bul
from app.veritabani import Taban
from app.veritabani_sifirla import sifirla

DENEME_VERITABANI = "staj_deneme"
DENEME_GUNU = date(2027, 6, 1)        # 2027 yaz başvuru dönemi açık (24 Mayıs - 14 Haziran)
OLCULEN_ALANLAR = {"ucret_aliyor_mu", "ucret", "staj_turu_gun_sayisi", "gun_sayisi", "cumartesi"}

HATASIZ, BOS_NORMAL, HATALI = "hatasiz", "bos_normal", "hatali"
GRUP_SAYILARI = {HATASIZ: 3, BOS_NORMAL: 3, HATALI: 14}


@dataclass
class VakaSonucu:
    """Bir vaka: EK-1 (varsa EK-2 ile) ve kontrollerin sonucu."""

    vaka: str
    grup: str
    dosyalar: list[str]
    okundu: bool = False
    basvuru_acildi: bool = False           # EK-1A'da açılmaz
    maddeler: dict[int, str] = field(default_factory=dict)   # engelleyen ya da hocaya düşen maddeler
    sari_alanlar: list[str] = field(default_factory=list)
    mesaj_satirlari: list[str] = field(default_factory=list)  # öğrenciye gidecek eksik mesajı
    yakalandi: bool = False
    neden: str = ""


# --- 1. ölçüt ---------------------------------------------------------------------


def emin_ama_yanlis_alanlar(sonuclar: list[FormSonucu]) -> list[tuple[str, Kalem]]:
    """Ücret, tarih, gün sayısı ve cumartesi alanlarında emin olunan ama yanlış okunanlar.

    Okunamadı sayılan belgenin değerleri kullanılmaz. Staj türü ve gün sayısı alanında gün sayısı
    doğruysa yazım farkı bu ölçüte girmez.
    """
    cikti = []
    for s in sonuclar:
        if s.hata or s.belge_okunuyor is False:
            continue
        turler = {a.anahtar: a.tur for a in BELGELER[s.belge].alanlar}
        for k in s.kalemler:
            if k.tur != "alan" or not (k.anahtar in OLCULEN_ALANLAR or turler[k.anahtar] == "tarih"):
                continue
            if k.anahtar == "staj_turu_gun_sayisi" and gun_sayisi_coz(k.beklenen) == gun_sayisi_coz(k.okunan):
                continue
            if k.emin_ama_yanlis:
                cikti.append((s.dosya, k))
    return cikti


# --- 2. ve 3. ölçüt: başvuru ve kontroller ------------------------------------------


@contextmanager
def deneme_oturumu() -> Iterator[Session]:
    """Boş staj_deneme veritabanı: şema, takvim, ayarlar ve uydurma hesaplar yüklü."""
    motor = create_engine(sifirla(DENEME_VERITABANI))
    try:
        Taban.metadata.create_all(motor)
        with sessionmaker(bind=motor, expire_on_commit=False)() as db:
            yukle(db)
            db.commit()
            yield db
    finally:
        motor.dispose()


@contextmanager
def _deneme_gunu() -> Iterator[None]:
    onceki = saat._elle_ayarlanan
    saat.bugunu_ayarla(DENEME_GUNU)
    try:
        yield
    finally:
        saat.bugunu_ayarla(onceki)


def _belgeyi_ekle(db: Session, basvuru, ogrenci, form: dict, icerik: bytes, veri: dict) -> None:
    mime, _ = tur_bul(icerik)
    belge = bi.belge_ekle(
        db, basvuru, ogrenci, form["belge"], "deneme", None, ozet(icerik), mime, len(icerik),
        resimleri_bul(icerik) if mime == "application/pdf" else None,
    )
    db.add(Okuma(belge_id=belge.id, saglayici="deneme", model="deneme", onbellek_anahtari=ozet(icerik),
                 veri=veri, duzeltmeler={}, zaman=saat.simdi()))
    belge.okuma_durumu = OkumaDurumu.okundu.value
    db.flush()
    db.refresh(belge, ["okuma"])


def _yakalanma(v: VakaSonucu, beklenen: dict, hocaya_isaretli: bool) -> None:
    tutan = [no for no in beklenen.get("maddeler", []) if no in v.maddeler]
    sari = [a for a in beklenen.get("sari_alanlar", []) if a in v.sari_alanlar]
    if tutan:
        v.yakalandi = True
        v.neden = ", ".join(f"{no}. madde" + (" (hocaya)" if v.maddeler[no] == HOCA else "") for no in tutan)
    elif sari:
        v.yakalandi, v.neden = True, "EK-3'te sarı: " + ", ".join(sari)
    elif 3 in v.maddeler:
        v.yakalandi, v.neden = True, "belge okunamadı (3. madde)"
    elif hocaya_isaretli:
        hocaya = [no for no, s in v.maddeler.items() if s == HOCA]
        v.yakalandi, v.neden = True, "hocaya düştü: " + ", ".join(f"{no}. madde" for no in hocaya)
    else:
        v.neden = "yakalanmadı"


def _basvuruyu_dene(db: Session, v: VakaSonucu, formlar: list[dict], veriler: dict[str, dict], klasor: Path) -> None:
    ek1 = formlar[0]
    b = ek1["basvuru"]
    ogrenci = db.scalar(select(Kullanici).where(Kullanici.eposta == b["ogrenci"]))
    basvuru = bi.basvuru_olustur(db, ogrenci, "yaz", b["kacinci_staj"], date.fromisoformat(b["baslangic"]),
                                 b["cumartesi"], b.get("baslangic_sebebi"))
    for form in formlar:
        _belgeyi_ekle(db, basvuru, ogrenci, form, (klasor / form["dosya"]).read_bytes(), veriler[form["dosya"]])
    durum = bi.yeniden_kontrol(db, basvuru, None, "Okuma denemesi.")
    v.basvuru_acildi = True
    # Her başvuruda hocanın rutin baktığı maddeler (ör. faaliyet alanı) sayılmaz.
    v.maddeler = {s.no: s.sonuc for s in durum.sonuclar
                  if s.sonuc in ENGELLEYEN or (s.sonuc == HOCA and s.dikkat)}
    ek3 = bi.ek3_olustur(durum)
    v.sari_alanlar = [h["alan"] for h in ek3["ogrenci_bilgileri"] + ek3["isletme_bilgileri"] if h["sari"]]
    # Onay kutusu her başvuruda işaretlenir; formdaki bir eksik değildir.
    v.mesaj_satirlari = [s for s in eksik_listesi(db, basvuru).satirlar if s != ONAY_SATIRI]
    if v.grup == HATALI:
        _yakalanma(v, ek1["yakalanma"], bi.hocaya_isaretli(durum))


def _donem_ici_dene(v: VakaSonucu, form: dict, veri: dict, en_az_gun: int) -> None:
    if v.grup != HATALI:
        return
    alan = alani_degerlendir("staj_gunleri", alan_cevabi(veri, "staj_gunleri"))
    gun = len(gunleri_coz(alan.model_degeri))
    if not belge_kontrolu(veri, BELGELER[form["belge"]]).okunuyor:
        v.yakalandi, v.neden = True, "belge okunamadı (3. madde)"
    elif not alan.emin:
        v.yakalandi, v.neden = True, "işaretli günler net okunamadı"
    elif gun < en_az_gun:
        v.yakalandi, v.neden = True, f"işaretli gün {gun}, en az {en_az_gun} olmalı (21. madde)"
    else:
        v.neden = f"yakalanmadı (okunan gün sayısı {gun})"


def vakalari_dene(db: Session, formlar: list[dict], veriler: dict[str, dict], klasor: Path) -> list[VakaSonucu]:
    """veriler: {dosya: okunan cevap}. Ölçüte giren her vaka için bir sonuç; okunmayanlar okundu=False."""
    sonuclar = []
    en_az_gun = ayarlar.deger(db, bi.yaz_donemi(db, DENEME_GUNU.year).id, "donem_ici_haftalik_en_az_gun")
    with _deneme_gunu():
        for ek1 in formlar:
            if ek1["belge"] == "EK-2" or ek1.get("grup") is None:
                continue
            parcalar = [ek1] + [f for f in formlar if f["belge"] == "EK-2" and f["vaka"] == ek1["vaka"]]
            v = VakaSonucu(ek1["vaka"], ek1["grup"], [f["dosya"] for f in parcalar])
            v.okundu = all(f["dosya"] in veriler for f in parcalar)
            sonuclar.append(v)
            if not v.okundu:
                continue
            if ek1["belge"] == "EK-1A":
                _donem_ici_dene(v, ek1, veriler[ek1["dosya"]], en_az_gun)
            else:
                _basvuruyu_dene(db, v, parcalar, veriler, klasor)
                db.commit()
    return sonuclar


# --- rapor --------------------------------------------------------------------------


def _karar(gecti: bool, tamam: bool) -> str:
    if not gecti:
        return "**TUTMADI**"
    return "**TUTTU**" if tamam else "**EKSİK** (bazı formlar okunmadı)"


def olcut_raporu(sonuclar: list[FormSonucu], vakalar: list[VakaSonucu]) -> list[str]:
    yanlislar = emin_ama_yanlis_alanlar(sonuclar)
    gruplar = {g: [v for v in vakalar if v.grup == g] for g in GRUP_SAYILARI}
    okunan = {g: [v for v in vs if v.okundu] for g, vs in gruplar.items()}
    tam = {g: len(okunan[g]) == adet for g, adet in GRUP_SAYILARI.items()}
    mesajli = [v for v in okunan[BOS_NORMAL] if v.mesaj_satirlari]
    kacan = [v for v in okunan[HATALI] if not v.yakalandi]

    s = [
        "## Okuma ölçütleri",
        "",
        "| Ölçüt | Sonuç | Ayrıntı |",
        "|---|---|---|",
        f"| 1. Ücret, tarih, gün sayısı ve cumartesi alanlarında \"eminim\" deyip yanlış okunan alan yok | "
        f"{_karar(not yanlislar, all(tam.values()))} | {len(yanlislar)} yanlış |",
        f"| 2. Boş kalması normal {GRUP_SAYILARI[BOS_NORMAL]} formda öğrenciye mesaj gitmiyor | "
        f"{_karar(not mesajli, tam[BOS_NORMAL])} | {len(okunan[BOS_NORMAL]) - len(mesajli)} / "
        f"{GRUP_SAYILARI[BOS_NORMAL]} form mesajsız |",
        f"| 3. Hatalı {GRUP_SAYILARI[HATALI]} formun hepsi yakalanıyor ya da hocaya düşüyor | "
        f"{_karar(not kacan, tam[HATALI])} | {len(okunan[HATALI]) - len(kacan)} / {GRUP_SAYILARI[HATALI]} yakalandı |",
        "",
    ]
    if yanlislar:
        s += ["### 1. ölçüt: emin ama yanlış", "", "| Form | Alan | Beklenen | Okunan |", "|---|---|---|---|"]
        s += [f"| {dosya} | {k.anahtar} | {k.beklenen or '(boş)'} | {k.okunan or '(boş)'} |" for dosya, k in yanlislar]
        s.append("")
    s += ["### Boş kalması normal ve hatasız formlar", "", "| Vaka | Form | Öğrenciye giden satırlar |", "|---|---|---|"]
    for v in gruplar[BOS_NORMAL] + gruplar[HATASIZ]:
        if not v.okundu:
            metin = "(okunmadı)"
        elif not v.basvuru_acildi:
            metin = "(dönem içi: yalnızca okuma ölçülür)"
        else:
            metin = "<br>".join(v.mesaj_satirlari) or "yok"
        s.append(f"| {v.vaka} | {', '.join(v.dosyalar)} | {metin} |")
    s += ["", "### Hatalı formlar", "", "| Vaka | Form | Yakalandı mı | Nasıl |", "|---|---|---|---|"]
    for v in gruplar[HATALI]:
        durum = "(okunmadı)" if not v.okundu else ("evet" if v.yakalandi else "**hayır**")
        s.append(f"| {v.vaka} | {', '.join(v.dosyalar)} | {durum} | {v.neden or '-'} |")
    s.append("")
    return s
