"""Okuma denemesi: ornek_formlar içindeki belgeleri okutur ve beklenen.json ile karşılaştırır.

Çalıştırma (Docker içinde):
    docker compose run --rm backend python -m app.okuma_denemesi
    docker compose run --rm backend python -m app.okuma_denemesi --form 01
    docker compose run --rm backend python -m app.okuma_denemesi --model gemini-3.8-flash
    docker compose run --rm backend python -m app.okuma_denemesi --tekrar <önceki klasör>

--tekrar yalnızca önceki denemede okunamayan (servis hatası ya da günlük sınır) formları okur;
okunmuş olanların cevapları önceki klasörden alınır, rapor hepsini birlikte gösterir.
--tekrar <klasör> --yeniden 16,20 bu numaralı formları okunmuş olsalar da yeniden okur.

Okunabilen her belgede imza ve kaşe kutularına ikinci bir istekle yeniden bakılır.

Formlar okununca cevaplardan başvuru açılır ve uygulamanın kontrolleri çalıştırılır (olcutler.py).
Bunun için ayrı staj_deneme veritabanı kullanılır; gerçek başvurulara dokunulmaz.

Sağlayıcıya yalnızca belgenin içeriği ve alan listesi gider. Dosya adı, beklenen.json
ve BENI_OKU.md gönderilmez. Ham sonuçlar veri/okuma_denemesi/ altına yazılır.
"""

import argparse
import hashlib
import json
import sys
import time
from collections.abc import Callable
from datetime import date, datetime
from pathlib import Path

from sqlalchemy.orm import Session

from app.okuma import okuyucu_olustur
from app.okuma.alanlar import BELGELER
from app.okuma.ikinci_bakis import iki_bakisla_oku
from app.okuma.kontrol import VARSAYILAN_ESIK_YUZDE
from app.okuma.temel import Belge, GunlukSinirDoldu, OkumaHatasi, OkumaSonucu, Okuyucu, ServisHatasi
from app.okuma_denemesi.karsilastirma import FormSonucu, bulanik_mi, karsilastir
from app.okuma_denemesi.olcutler import deneme_oturumu, olcut_raporu, vakalari_dene
from app.okuma_denemesi.rapor import rapor_yaz
from app.yapilandirma import yapilandirma

SONUC_DOSYASI = "sonuc.json"
OKUNDU, SERVIS_HATASI, HATA, OKUNMADI = "okundu", "servis_hatasi", "hata", "okunmadi"


def servis_hatali_formlar(onceki_klasor: Path) -> list[str]:
    """Önceki denemede servis hatası alan formların dosya adları."""
    yol = onceki_klasor / SONUC_DOSYASI
    if not yol.exists():
        raise SystemExit(f"{yol} bulunamadı.")
    durumlar = json.loads(yol.read_text(encoding="utf-8"))["formlar"]
    return [f["dosya"] for f in durumlar if f["durum"] == SERVIS_HATASI]


OLCUMLER = ("sure_sn", "giris_token", "cikis_token", "dusunme_token", "goruntu_token", "deneme_sayisi")


def onceki_okumalar(onceki_klasor: Path, model: str) -> dict[str, dict]:
    """Önceki denemede okunmuş formlar: {dosya: kayıt}. Başka modelin sonucu kullanılmaz."""
    yol = onceki_klasor / SONUC_DOSYASI
    if not yol.exists():
        raise SystemExit(f"{yol} bulunamadı.")
    sonuc = json.loads(yol.read_text(encoding="utf-8"))
    if sonuc["model"] != model:
        raise SystemExit(f"Önceki deneme {sonuc['model']} ile yapılmış; --model {sonuc['model']} ile çalıştırın.")
    kayitlar = {}
    for f in sonuc["formlar"]:
        ham = onceki_klasor / "ham" / f"{Path(f['dosya']).stem}.json"
        if f["durum"] == OKUNDU and ham.exists():
            kayitlar[f["dosya"]] = json.loads(ham.read_text(encoding="utf-8"))
    return kayitlar


def yeniden_okunacaklari_cikar(onceki: dict[str, dict], formlar: list[dict], numaralar: str) -> dict[str, dict]:
    """Verilen numaralı formların (ör. "16,20") önceki okumaları çıkarılır; böylece yeniden okunurlar."""
    istenen = {n.strip().zfill(2) for n in numaralar.split(",") if n.strip()}
    bilinmeyen = istenen - {f["vaka"] for f in formlar}
    if bilinmeyen or not istenen:
        raise SystemExit(f"beklenen.json'da olmayan form numarası: {', '.join(sorted(bilinmeyen)) or '(boş)'}")
    dosyalar = {f["dosya"] for f in formlar if f["vaka"] in istenen}
    return {dosya: kayit for dosya, kayit in onceki.items() if dosya not in dosyalar}


def denemeyi_calistir(
    okuyucu: Okuyucu,
    formlar_klasoru: Path,
    cikti_klasoru: Path,
    bekleme_sn: float,
    form_filtresi: str | None = None,
    uyu: Callable[[float], None] = time.sleep,
    yaz: Callable[[str], None] = print,
    dosyalar: list[str] | None = None,
    esik_yuzde: float = VARSAYILAN_ESIK_YUZDE,
    tekrar_komutu: str | None = None,
    onceki: dict[str, dict] | None = None,
    db: Session | None = None,
) -> tuple[list[FormSonucu], Path]:
    """onceki: önceki denemede okunmuş formlar (yeniden okunmaz). db: verilirse okuma ölçütleri için
    bu veritabanında başvurular açılıp kontroller çalıştırılır."""
    beklenen = json.loads((formlar_klasoru / "beklenen.json").read_text(encoding="utf-8"))
    formlar = beklenen["formlar"]
    if form_filtresi:
        formlar = [f for f in formlar if f"_{form_filtresi}_" in f["dosya"]]
        if not formlar:
            raise SystemExit(f"'{form_filtresi}' numaralı form beklenen.json'da yok.")
    if dosyalar is not None:
        formlar = [f for f in formlar if f["dosya"] in dosyalar]

    ham_klasoru = cikti_klasoru / "ham"
    ham_klasoru.mkdir(parents=True, exist_ok=True)

    sonuclar: list[FormSonucu] = []
    durumlar: list[dict] = []
    veriler: dict[str, dict] = {}
    durma_nedeni = None
    istek = 0
    for sira, form in enumerate(formlar):
        tanim = BELGELER[form["belge"]]
        try:
            belge = Belge.dosyadan(formlar_klasoru / form["dosya"])
            ozet = hashlib.sha256(belge.icerik).hexdigest()
            kayit = (onceki or {}).get(form["dosya"])
            if kayit and kayit.get("ozet") == ozet:      # form sonradan değiştiyse yeniden okunur
                yaz(f"[{sira + 1}/{len(formlar)}] {form['dosya']} önceki denemeden alındı.")
                okuma = OkumaSonucu(veri=kayit["okunan"], saglayici=okuyucu.saglayici, model=okuyucu.model,
                                    ham_cevap=kayit["ham_cevap"], **kayit["olcum"])
            elif durma_nedeni:
                durumlar.append({"dosya": form["dosya"], "durum": OKUNMADI})
                continue
            else:
                if istek > 0 and bekleme_sn > 0:
                    uyu(bekleme_sn)          # bedava katmanın dakikalık sınırı için
                istek += 1
                yaz(f"[{sira + 1}/{len(formlar)}] {form['dosya']} okunuyor...")
                okuma = iki_bakisla_oku(okuyucu, belge, tanim, esik_yuzde,
                                        arada=(lambda: uyu(bekleme_sn)) if bekleme_sn > 0 else None)
        except GunlukSinirDoldu as e:
            durma_nedeni = str(e)
            durumlar.append({"dosya": form["dosya"], "durum": OKUNMADI})
            yaz(f"  DURDU: {e}")
            continue
        except ServisHatasi as e:
            sonuclar.append(FormSonucu(form["dosya"], form["belge"], bulanik_mi(form),
                                       hata=str(e), servis_hatasi=True))
            durumlar.append({"dosya": form["dosya"], "durum": SERVIS_HATASI})
            yaz(f"  SERVİS HATASI (okuma bekliyor): {e}")
            continue
        except OkumaHatasi as e:
            sonuclar.append(FormSonucu(form["dosya"], form["belge"], bulanik_mi(form), hata=str(e)))
            durumlar.append({"dosya": form["dosya"], "durum": HATA})
            yaz(f"  HATA: {e}")
            continue

        ham = {k: v for k, v in okuma.ham_cevap.items() if k != "input"}
        (ham_klasoru / f"{Path(form['dosya']).stem}.json").write_text(
            json.dumps({"okunan": okuma.veri, "ham_cevap": ham, "ozet": ozet,
                        "olcum": {k: getattr(okuma, k) for k in OLCUMLER}}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        sonuc = karsilastir(form, okuma.veri, tanim, esik_yuzde)
        for k in OLCUMLER:
            setattr(sonuc, k, getattr(okuma, k))
        veriler[form["dosya"]] = okuma.veri
        sonuclar.append(sonuc)
        durumlar.append({"dosya": form["dosya"], "durum": OKUNDU})
        belge_durumu = "okunuyor" if sonuc.belge_okunuyor else "okunamadı"
        yaz(f"  belge {belge_durumu}; doğru {sonuc.say('dogru')}, yanlış {sonuc.say('yanlis')}, "
            f"okunamadı {sonuc.say('okunamadi')}")

    (cikti_klasoru / SONUC_DOSYASI).write_text(
        json.dumps({"model": okuyucu.model, "formlar": durumlar}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    olcutler = None
    if db is not None:
        # Ölçütler bütün formlara göredir; tek form okunduysa kalanlar "okunmadı" görünür.
        olcutler = olcut_raporu(sonuclar, vakalari_dene(db, beklenen["formlar"], veriler, formlar_klasoru))
    eksik_var = any(d["durum"] in (SERVIS_HATASI, OKUNMADI) for d in durumlar)
    rapor = rapor_yaz(
        sonuclar, okuyucu.saglayici, okuyucu.model, date.today(), durma_nedeni,
        cozunurluk=getattr(okuyucu, "cozunurluk", None),
        tekrar_komutu=tekrar_komutu if eksik_var else None, olcutler=olcutler,
    )
    rapor_yolu = cikti_klasoru / "rapor.md"
    rapor_yolu.write_text(rapor, encoding="utf-8")
    return sonuclar, rapor_yolu


def main(argv: list[str] | None = None) -> int:
    ayar = yapilandirma()
    ap = argparse.ArgumentParser(description="Okuma denemesi")
    ap.add_argument("--form", help="Yalnızca bu numaralı formu oku (ör. 01)")
    ap.add_argument("--model", help="Model adı (.env'deki OKUMA_MODELI yerine)")
    ap.add_argument("--bekleme", type=float, default=ayar.okuma_bekleme_sn,
                    help="İki okuma arasında beklenecek saniye")
    ap.add_argument("--tekrar", metavar="KLASOR",
                    help="Önceki denemenin klasörü; yalnızca orada okunamayan formlar okunur")
    ap.add_argument("--yeniden", metavar="NUMARALAR",
                    help="--tekrar ile: bu formlar okunmuş olsa da yeniden okunur (ör. 16,20)")
    ap.add_argument("--esik", type=float, default=VARSAYILAN_ESIK_YUZDE,
                    help="Belge okunamadı eşiği (yüzde)")
    args = ap.parse_args(argv)
    if args.yeniden and not args.tekrar:
        ap.error("--yeniden yalnızca --tekrar ile kullanılır.")

    if args.model:
        ayar = ayar.model_copy(update={"okuma_modeli": args.model})
    try:
        okuyucu = okuyucu_olustur(ayar)
    except OkumaHatasi as e:
        print(f"Okuyucu hazırlanamadı: {e}", file=sys.stderr)
        return 2

    kok = Path(ayar.veri_klasoru) / "okuma_denemesi"
    onceki = None
    if args.tekrar:
        onceki_klasor = Path(args.tekrar)
        if not onceki_klasor.is_absolute() and not onceki_klasor.exists():
            onceki_klasor = kok / Path(args.tekrar).name
        onceki = onceki_okumalar(onceki_klasor, okuyucu.model)
        if args.yeniden:
            beklenen = json.loads((Path(ayar.ornek_formlar_klasoru) / "beklenen.json").read_text(encoding="utf-8"))
            onceki = yeniden_okunacaklari_cikar(onceki, beklenen["formlar"], args.yeniden)

    zaman = datetime.now().strftime("%Y%m%d_%H%M%S")
    cikti = kok / f"{zaman}_{okuyucu.saglayici}_{okuyucu.model}"
    tekrar_komutu = (
        "docker compose run --rm backend python -m app.okuma_denemesi "
        f"--model {okuyucu.model} --bekleme {args.bekleme:g} --tekrar {cikti.name}"
    )
    print(f"Sağlayıcı: {okuyucu.saglayici}, model: {okuyucu.model}, bekleme: {args.bekleme} sn")
    with deneme_oturumu() as db:         # istek göndermeden önce hazırlanır; hata olursa kota harcanmaz
        _, rapor_yolu = denemeyi_calistir(
            okuyucu, Path(ayar.ornek_formlar_klasoru), cikti, args.bekleme, args.form,
            esik_yuzde=args.esik, tekrar_komutu=tekrar_komutu, onceki=onceki, db=db,
        )
    print()
    print(rapor_yolu.read_text(encoding="utf-8"))
    print(f"\nRapor ve ham sonuçlar: veri/okuma_denemesi/{cikti.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
