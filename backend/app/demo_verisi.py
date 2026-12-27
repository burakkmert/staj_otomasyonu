"""Deneme (demo) verisi: örnek hesaplar, uydurma öğrenciler ve farklı durumlarda başvurular.

    python -m app.demo_verisi

Tekrar çalıştırılabilir: önce eski demo kayıtlarını (yalnız demo-*@ornek.test hesaplarına ait olanları) siler,
sonra yeniden kurar. Gerçek hesaplara ve başvurulara dokunmaz. Ortak tablolara yalnız yoksa şunları ekler:
2026 yaz dönemi ve 2026 takvimi (stajı bitmiş örnekler için).

Belgeler ornek_formlar/demo/ altındaki uydurma imzalı PDF'lerdir; okuma sonuçları sahte okuyucunun o PDF için
hazır cevabıdır (hiçbir yapay zekâ servisine gidilmez). Başvurular uygulamanın kendi işlevleriyle (form
doldurma, indirme, yükleme, onay, gönderim, karar) kurulur; "bugün" o işlemin yapılmış sayılacağı güne alınır.

Canlı veritabanına kurulum: docs/vercel.md.
"""

import json
import sys
from contextlib import contextmanager
from datetime import date, timedelta
from pathlib import Path

from sqlalchemy import delete, select, update
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from app import (ayarlar, basvuru_api, basvuru_islemleri as bi, demo, depolama, hoca_api, okuma_isi, saat,
                 sifreleme, staj_sonu, talepler, toplu_islem)
from app.bildirim.kurallar import karar_bildirimi
from app.formlar import islemler as formlar
from app.kontrol_listesi import maddeleri_yaz
from app.modeller import (
    AkademikTakvim, Basvuru, BasvuruDurumu, Belge, Bildirim, Donem, FormTaslagi, GirisKodu, Kullanici,
    PushAboneligi, Rol, SohbetSorusu, StajTuru, Tatil, TatilTuru, TelegramKodu,
)
from app.okuma.sahte import SahteOkuyucu, ornek_defter_cevaplayici, ornek_form_cevaplayici
from app.veritabani import OturumYap
from app.yapilandirma import yapilandirma

YEREL_SUNUCULAR = ("db", "localhost", "127.0.0.1", None)

# Stajı bitmiş örneklerin dönemi: geçmiş bir yaz gerekir. 2026'nın resmî tatilleri (yalnız yoksa eklenir).
TAKVIM_2026 = (
    (date(2026, 1, 1), "tam", "Yılbaşı"), (date(2026, 3, 19), "yarim", "Ramazan Bayramı arifesi"),
    (date(2026, 3, 20), "tam", "Ramazan Bayramı"), (date(2026, 3, 21), "tam", "Ramazan Bayramı"),
    (date(2026, 3, 22), "tam", "Ramazan Bayramı"), (date(2026, 4, 23), "tam", "Ulusal Egemenlik ve Çocuk Bayramı"),
    (date(2026, 5, 1), "tam", "Emek ve Dayanışma Günü"), (date(2026, 5, 19), "tam", "Gençlik ve Spor Bayramı"),
    (date(2026, 5, 26), "yarim", "Kurban Bayramı arifesi"), (date(2026, 5, 27), "tam", "Kurban Bayramı"),
    (date(2026, 5, 28), "tam", "Kurban Bayramı"), (date(2026, 5, 29), "tam", "Kurban Bayramı"),
    (date(2026, 5, 30), "tam", "Kurban Bayramı"), (date(2026, 7, 15), "tam", "Demokrasi ve Millî Birlik Günü"),
    (date(2026, 8, 30), "tam", "Zafer Bayramı"), (date(2026, 10, 28), "yarim", "Cumhuriyet Bayramı arifesi"),
    (date(2026, 10, 29), "tam", "Cumhuriyet Bayramı"),
)
# ÖRNEK tarihler (yönetim panelinin "Takvim ve formlar" bölümünden değiştirilebilir)
AKADEMIK_2026 = (
    ("2025-2026", "bahar_butunlemesi", date(2026, 6, 15), date(2026, 6, 21)),
    ("2026-2027", "guz_yariyili", date(2026, 9, 14), date(2027, 1, 1)),     # teslim süresi bundan sayılır
)

# İşlemlerin yapılmış sayılacağı günler (başvuru dönemi açıkken; staj sonu bitişten sonra)
BASVURU_GUNU = {2026: date(2026, 6, 10), 2027: date(2027, 6, 2)}
STAJ_SONU_GUNU = date(2026, 8, 6)

SIRA = ("belgeler_bekleniyor", "tamamlandi", "incelemede", "duzeltme", "reddedildi", "yeni", "iptal_talebi")


class DemoHatasi(Exception):
    pass


@contextmanager
def bugun_say(gun: date):
    """Bu süreçte "bugün" gun olur (kurallar o güne göre çalışır). Yalnızca bu komutta kullanılır."""
    asil = saat.bugun
    saat.bugun = lambda: gun
    try:
        yield
    finally:
        saat.bugun = asil


def klasor() -> Path:
    return Path(yapilandirma().ornek_formlar_klasoru) / "demo"


def tanimlar() -> tuple[list[dict], dict, dict]:
    """(sistemden kayıtları, defterler, sicil fişleri): ornek_formlar/demo/*.json."""
    ana = json.loads((klasor() / "beklenen.json").read_text(encoding="utf-8"))
    son = json.loads((klasor() / "staj_sonu" / "beklenen.json").read_text(encoding="utf-8"))
    return (ana["sistemden"], {d["anahtar"]: d for d in son["defterler"]},
            {s["anahtar"]: s for s in son["sicil_fisleri"]})


def hedefi_denetle(db: Session) -> None:
    """Uzak (canlı) veritabanına kurarken belgeler de canlı depoya gitmeli ve anahtar aynı olmalı."""
    ayar = yapilandirma()
    if make_url(ayar.database_url).host not in YEREL_SUNUCULAR and not (
            ayar.blob and ayar.blob_read_write_token.get_secret_value()):
        raise DemoHatasi("Veritabanı uzakta ama belgeler yerele yazılacaktı. DEPOLAMA=blob ve "
                         "BLOB_READ_WRITE_TOKEN verin (docs/vercel.md).")
    sifreleme.anahtar_denetle()
    try:
        db.scalar(select(FormTaslagi.degerler).limit(1))
    except sifreleme.SifrelemeHatasi:
        raise DemoHatasi("STAJ_SIFRELEME_ANAHTARI bu veritabanının anahtarı değil; Vercel'deki değeri verin.") from None


def demo_hesaplari(db: Session) -> list[Kullanici]:
    return list(db.scalars(select(Kullanici).where(Kullanici.eposta.like(demo.ON_EK + "%" + demo.ALAN))))


def temizle(db: Session) -> None:
    """Demo hesaplarının başvurularını, belgelerini, mesajlarını ve sorularını siler; hesaplar kalır."""
    idler = [k.id for k in demo_hesaplari(db)]
    if not idler:
        return
    basvurular = list(db.scalars(select(Basvuru.id).where(Basvuru.ogrenci_id.in_(idler))))
    dosyalar = list(db.scalars(select(Belge.dosya_adi).where(Belge.basvuru_id.in_(basvurular))))
    adresler = [k.eposta for k in demo_hesaplari(db)]
    db.execute(delete(Basvuru).where(Basvuru.id.in_(basvurular)))      # bağlı kayıtlar veritabanında silinir
    db.execute(delete(SohbetSorusu).where(SohbetSorusu.soran_id.in_(idler)))
    db.execute(delete(Bildirim).where(Bildirim.kullanici_id.in_(idler)))
    db.execute(delete(PushAboneligi).where(PushAboneligi.kullanici_id.in_(idler)))
    db.execute(delete(TelegramKodu).where(TelegramKodu.kullanici_id.in_(idler)))
    db.execute(delete(GirisKodu).where(GirisKodu.eposta.in_(adresler)))
    db.execute(update(Kullanici).where(Kullanici.id.in_(idler)).values(
        kisisel_eposta=None, telegram_chat_id=None, telegram_koptu=False))
    db.commit()
    db.expire_all()
    depo = depolama.depo()
    for ad in dosyalar:
        try:
            depo.sil(ad)
        except Exception as e:  # noqa: BLE001 - kalan dosya zararsız; kurulum sürsün
            print(f"UYARI: eski demo belgesi silinemedi ({type(e).__name__})")


def _hesap(db: Session, eposta: str, rol: Rol, ad: str, ogrenci_no: str | None = None,
           telefon: str | None = None) -> Kullanici:
    k = db.scalar(select(Kullanici).where(Kullanici.eposta == eposta))
    if k is None:
        k = Kullanici(eposta=eposta, rol=rol)
        db.add(k)
    k.rol, k.ad_soyad, k.ogrenci_no, k.telefon = rol, ad, ogrenci_no, telefon
    k.okul_dogrulandi = True
    db.flush()
    return k


def hesaplari_ac(db: Session, formlar_: list[dict]) -> dict[str, Kullanici]:
    ogrenciler = {f["girilen"]["eposta"]: f["girilen"] for f in formlar_ if f["belge"] == "EK-1"}
    numaralar = [g["ogrenci_no"] for g in ogrenciler.values()]
    baskasi = db.scalar(select(Kullanici.id).where(
        Kullanici.ogrenci_no.in_(numaralar),
        Kullanici.eposta.not_like(demo.ON_EK + "%" + demo.ALAN)).limit(1))
    if baskasi is not None:
        raise DemoHatasi("Demo öğrenci numaralarından biri demo olmayan bir hesapta kayıtlı; kurulum yapılmadı.")
    hesaplar = {}
    for eposta, rol, ad in demo.HESAPLAR:
        g = ogrenciler.get(eposta) if rol == Rol.ogrenci else None
        hesaplar[eposta] = _hesap(db, eposta, rol, ad, g and g["ogrenci_no"], g and g["telefon"])
    for eposta, g in ogrenciler.items():
        if eposta not in hesaplar:
            hesaplar[eposta] = _hesap(db, eposta, Rol.ogrenci, g["ad_soyad"], g["ogrenci_no"], g["telefon"])
    db.commit()
    return hesaplar


def donem_2026(db: Session) -> None:
    """Stajı bitmiş örnekler için 2026 yaz dönemi ve takvimi; var olan kayda dokunulmaz."""
    var = set(db.scalars(select(Tatil.tarih)))
    for tarih, tur, ad in TAKVIM_2026:
        if tarih not in var:
            db.add(Tatil(tarih=tarih, tur=TatilTuru(tur), ad=ad))
    for yil, olay, bas, son in AKADEMIK_2026:
        if db.scalar(select(AkademikTakvim).where(AkademikTakvim.akademik_yil == yil,
                                                  AkademikTakvim.olay == olay)) is None:
            db.add(AkademikTakvim(akademik_yil=yil, olay=olay, baslangic=bas, bitis=son))
    db.flush()
    donem = db.scalar(select(Donem).where(Donem.yil == 2026, Donem.staj_turu == StajTuru.yaz))
    if donem is None:
        donem = Donem(yil=2026, staj_turu=StajTuru.yaz, acilis=date(2026, 6, 1), kapanis=date(2026, 7, 15))
        db.add(donem)
        db.flush()
        ayarlar.varsayilanlari_yaz(db, donem)
        maddeleri_yaz(db, donem)
    # Gerçek başvurusu olmayan 2026 döneminde örnek "teslim aşamasında" görünsün: son teslim günü
    # kurulumdan 30 gün sonraya gelir. (Demo başvuruları bu noktada silinmiş durumdadır.)
    if db.scalar(select(Basvuru.id).where(Basvuru.donem_id == donem.id).limit(1)) is None:
        guz = bi.guz_baslangici(db, 2026)
        if guz is not None:
            db.flush()
            ayar = ayarlar._ayar(db, donem.id, "teslim_suresi_gun")
            ayar.deger = max((date.today() + timedelta(days=30) - guz).days, 30)
    db.commit()


def _oku(db: Session, belge: Belge, okuyucu: SahteOkuyucu) -> None:
    okuma_isi.bir_belge_oku(db, belge, okuyucu)
    db.commit()
    db.expire_all()                     # yeni okuma kaydı ilişkilerden de görünsün
    if belge.okuma_durumu != "okundu":
        raise DemoHatasi(f"{belge.tur} okunamadı: {belge.okuma_hatasi}")
    if belge.tur in staj_sonu.TURLER:
        staj_sonu.yeniden_kontrol(db, belge.basvuru, None, f"{staj_sonu.ADLAR[belge.tur]} okundu.")
    else:
        bi.yeniden_kontrol(db, belge.basvuru, None, f"{belge.tur} okuması bitti.")
    db.commit()


def _gonderilmis(db: Session, ogrenci: Kullanici, kayitlar: list[dict], okuyucu: SahteOkuyucu) -> Basvuru:
    """Formları doldurup indirir, imzalı örneklerini yükler, onaylayıp komisyona gönderir."""
    istek = kayitlar[0]["basvuru"]
    basvuru = bi.basvuru_olustur(db, ogrenci, "yaz", istek["kacinci_staj"], date.fromisoformat(istek["baslangic"]),
                                 istek["cumartesi"])
    db.commit()
    if basvuru.bitis.isoformat() != kayitlar[0]["girilen"]["staj_bitis"]:
        raise DemoHatasi(f"Takvim değişmiş: bitiş {basvuru.bitis}, örnek formda {kayitlar[0]['girilen']['staj_bitis']}.")
    for kayit in kayitlar:
        formlar.kaydet(db, basvuru, ogrenci, kayit["belge"], kayit["girilen"])
    for kayit in kayitlar:
        formlar.indir(db, basvuru, ogrenci, kayit["belge"])
    db.commit()
    for kayit in kayitlar:
        icerik = (klasor() / kayit["dosya"]).read_bytes()
        belge = basvuru_api.belge_isle(db, basvuru, ogrenci, kayit["belge"], icerik, Path(kayit["dosya"]).name)
        _oku(db, belge, okuyucu)
    bi.onayla(db, basvuru, ogrenci)
    bi.gonder(db, basvuru, ogrenci)
    db.commit()
    return basvuru


def _karar(db: Session, basvuru: Basvuru, baskan: Kullanici, karar: str, gerekce: str | None = None) -> None:
    yeni, metin = hoca_api.KARARLAR[karar]
    bi.durum_degistir(db, basvuru, yeni, baskan.id, gerekce or metin)
    karar_bildirimi(db, basvuru, karar, gerekce)


def _buroya(db: Session, basvuru: Basvuru, baskan: Kullanici) -> None:
    _karar(db, basvuru, baskan, "onayla")
    toplu_islem.islak_ek1_isaretle(db, basvuru, baskan, True)
    toplu_islem.ek3_indirildi(db, [basvuru], baskan)


def basvuru_kur(db: Session, hesaplar: dict[str, Kullanici], kayitlar: list[dict], defter: dict | None,
                sicil: dict | None, okuyucu: SahteOkuyucu) -> Basvuru:
    senaryo = kayitlar[0]["senaryo"]
    ogrenci = hesaplar[kayitlar[0]["girilen"]["eposta"]]
    baskan, uye = hesaplar["demo-baskan@ornek.test"], hesaplar["demo-uye@ornek.test"]
    buro = hesaplar["demo-buro@ornek.test"]
    yil = date.fromisoformat(kayitlar[0]["basvuru"]["baslangic"]).year
    with bugun_say(BASVURU_GUNU[yil]):
        basvuru = _gonderilmis(db, ogrenci, kayitlar, okuyucu)
        if senaryo == "incelemede":
            bi.incelemeye_al(db, basvuru, uye)
        elif senaryo == "duzeltme":
            _karar(db, basvuru, uye, "duzeltme",
                   "İşyerinin faaliyet alanını daha ayrıntılı yazıp formu yeniden imzalatıp yükleyin.")
        elif senaryo == "reddedildi":
            _karar(db, basvuru, baskan, "reddet",
                   "İşyerinde bilgisayar mühendisliğiyle ilgili bir çalışma alanı bulunmuyor.")
        elif senaryo == "iptal_talebi":
            _buroya(db, basvuru, baskan)
            talepler.olustur(db, basvuru, ogrenci, "iptal",
                             "İşyeri bu yaz stajyer alamayacağını bildirdi; başvurumu iptal etmek istiyorum.")
        elif senaryo in ("belgeler_bekleniyor", "tamamlandi"):
            _buroya(db, basvuru, baskan)
            toplu_islem.sgk_isaretle(db, basvuru, buro)
        db.commit()
    if senaryo not in ("belgeler_bekleniyor", "tamamlandi"):
        return basvuru

    with bugun_say(STAJ_SONU_GUNU):
        bi.durum_degistir(db, basvuru, BasvuruDurumu.belgeler_bekleniyor, None, "Staj bitti.")
        staj_sonu.yeniden_kontrol(db, basvuru, None, "Staj bitti.")
        db.commit()
        if senaryo == "tamamlandi":
            icerik = (klasor() / "staj_sonu" / defter["dosya"]).read_bytes()
            belge = staj_sonu.belge_ekle(db, basvuru, ogrenci, staj_sonu.DEFTER, icerik, defter["dosya"])
            db.commit()
            _oku(db, belge, okuyucu)
            staj_sonu.vlog_yaz(db, basvuru, ogrenci, defter["vlog"])
            staj_sonu.zarf_isaretle(db, basvuru, baskan, STAJ_SONU_GUNU)
            icerik = (klasor() / "staj_sonu" / sicil["dosya"]).read_bytes()
            _oku(db, hoca_api.sicil_isle(db, basvuru, baskan, icerik, sicil["dosya"]), okuyucu)
            staj_sonu.staj_sonucu_ver(db, basvuru, baskan, "basarili", 20, None)
            db.commit()
    return basvuru


def kur(db: Session) -> dict[str, Basvuru]:
    """Eski demo kayıtlarını siler, yeniden kurar. {senaryo anahtarı: başvuru}."""
    hedefi_denetle(db)
    if db.scalar(select(Donem).where(Donem.yil == 2027, Donem.staj_turu == StajTuru.yaz)) is None:
        raise DemoHatasi("2027 yaz dönemi yok; önce python -m app.baslangic_verisi çalıştırın.")
    form_tanimlari, defterler, siciller = tanimlar()
    temizle(db)
    hesaplar = hesaplari_ac(db, form_tanimlari)
    donem_2026(db)

    okuyucu = SahteOkuyucu(ornek_form_cevaplayici(klasor()), model="ornek",
                           defterci=ornek_defter_cevaplayici(klasor()))
    gruplar: dict[str, list[dict]] = {}
    for f in form_tanimlari:
        gruplar.setdefault(f["anahtar"], []).append(f)
    sirali = sorted(gruplar.items(), key=lambda g: SIRA.index(g[1][0]["senaryo"]))
    sonuc = {}
    for anahtar, kayitlar in sirali:
        sonuc[anahtar] = basvuru_kur(db, hesaplar, kayitlar, defterler.get(anahtar), siciller.get(anahtar), okuyucu)
    # Bu mesajlar kimseye gitmez; "gönderilecek" diye beklemesin
    db.execute(update(Bildirim).where(Bildirim.kullanici_id.in_([k.id for k in hesaplar.values()]),
                                      Bildirim.durum == "bekliyor")
               .values(durum="gonderildi", gonderim=saat.simdi()))
    db.commit()
    return sonuc


def main() -> int:
    try:
        with OturumYap() as db:
            sonuc = kur(db)
            for anahtar, b in sonuc.items():
                print(f"  {anahtar}: {b.ogrenci.ad_soyad}, {bi.DURUM_METINLERI[b.durum]}")
    except (DemoHatasi, sifreleme.SifrelemeHatasi) as e:
        print(f"HATA: {e}", file=sys.stderr)
        return 1
    print(f"Demo verisi hazır: {len(sonuc)} başvuru. Girişler: {', '.join(h[0] for h in demo.HESAPLAR)}")
    if not yapilandirma().demo_modu:
        print("Not: sabit kodla giriş için sitede DEMO_MODU=1 ve DEMO_GIRIS_KODU gerekir.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
