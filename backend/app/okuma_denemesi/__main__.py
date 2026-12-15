"""Okuma denemesi: ornek_formlar içindeki belgeleri okutur ve beklenen.json ile karşılaştırır.

Çalıştırma (Docker içinde):
    docker compose run --rm backend python -m app.okuma_denemesi
    docker compose run --rm backend python -m app.okuma_denemesi --form 01
    docker compose run --rm backend python -m app.okuma_denemesi --model gemini-3.8-flash
    docker compose run --rm backend python -m app.okuma_denemesi --tekrar <önceki klasör>

--tekrar yalnızca önceki denemede servis hatası alan formları yeniden okur.

Sağlayıcıya yalnızca belgenin içeriği ve alan listesi gider. Dosya adı, beklenen.json
ve BENI_OKU.md gönderilmez. Ham sonuçlar veri/okuma_denemesi/ altına yazılır.
"""

import argparse
import json
import sys
import time
from collections.abc import Callable
from datetime import date, datetime
from pathlib import Path

from app.okuma import okuyucu_olustur
from app.okuma.alanlar import BELGELER
from app.okuma.kontrol import VARSAYILAN_ESIK_YUZDE
from app.okuma.temel import Belge, GunlukSinirDoldu, OkumaHatasi, Okuyucu, ServisHatasi
from app.okuma_denemesi.karsilastirma import FormSonucu, bulanik_mi, karsilastir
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
) -> tuple[list[FormSonucu], Path]:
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
    durma_nedeni = None
    for sira, form in enumerate(formlar):
        if durma_nedeni:
            durumlar.append({"dosya": form["dosya"], "durum": OKUNMADI})
            continue
        tanim = BELGELER[form["belge"]]
        if sira > 0 and bekleme_sn > 0:
            uyu(bekleme_sn)          # bedava katmanın dakikalık sınırı için
        yaz(f"[{sira + 1}/{len(formlar)}] {form['dosya']} okunuyor...")

        try:
            belge = Belge.dosyadan(formlar_klasoru / form["dosya"])
            okuma = okuyucu.oku(belge, tanim)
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
            json.dumps({"okunan": okuma.veri, "ham_cevap": ham}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        sonuc = karsilastir(form, okuma.veri, tanim, esik_yuzde)
        sonuc.sure_sn = okuma.sure_sn
        sonuc.giris_token = okuma.giris_token
        sonuc.cikis_token = okuma.cikis_token
        sonuc.dusunme_token = okuma.dusunme_token
        sonuc.goruntu_token = okuma.goruntu_token
        sonuc.deneme_sayisi = okuma.deneme_sayisi
        sonuclar.append(sonuc)
        durumlar.append({"dosya": form["dosya"], "durum": OKUNDU})
        belge_durumu = "okunuyor" if sonuc.belge_okunuyor else "okunamadı"
        yaz(f"  belge {belge_durumu}; doğru {sonuc.say('dogru')}, yanlış {sonuc.say('yanlis')}, "
            f"okunamadı {sonuc.say('okunamadi')}")

    servis_var = any(d["durum"] == SERVIS_HATASI for d in durumlar)
    rapor = rapor_yaz(
        sonuclar, okuyucu.saglayici, okuyucu.model, date.today(), durma_nedeni,
        cozunurluk=getattr(okuyucu, "cozunurluk", None),
        tekrar_komutu=tekrar_komutu if servis_var else None,
    )
    (cikti_klasoru / SONUC_DOSYASI).write_text(
        json.dumps({"model": okuyucu.model, "formlar": durumlar}, ensure_ascii=False, indent=2),
        encoding="utf-8",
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
                    help="Önceki denemenin klasörü; yalnızca servis hatası alan formlar okunur")
    ap.add_argument("--esik", type=float, default=VARSAYILAN_ESIK_YUZDE,
                    help="Belge okunamadı eşiği (yüzde)")
    args = ap.parse_args(argv)

    if args.model:
        ayar = ayar.model_copy(update={"okuma_modeli": args.model})
    try:
        okuyucu = okuyucu_olustur(ayar)
    except OkumaHatasi as e:
        print(f"Okuyucu hazırlanamadı: {e}", file=sys.stderr)
        return 2

    kok = Path(ayar.veri_klasoru) / "okuma_denemesi"
    dosyalar = None
    if args.tekrar:
        onceki = Path(args.tekrar)
        if not onceki.is_absolute() and not onceki.exists():
            onceki = kok / Path(args.tekrar).name
        dosyalar = servis_hatali_formlar(onceki)
        if not dosyalar:
            print("Önceki denemede servis hatası alan form yok.")
            return 0
        print(f"Yeniden okunacak formlar: {', '.join(dosyalar)}")

    zaman = datetime.now().strftime("%Y%m%d_%H%M%S")
    cikti = kok / f"{zaman}_{okuyucu.saglayici}_{okuyucu.model}"
    tekrar_komutu = (
        "docker compose run --rm backend python -m app.okuma_denemesi "
        f"--model {okuyucu.model} --tekrar {cikti.name}"
    )
    print(f"Sağlayıcı: {okuyucu.saglayici}, model: {okuyucu.model}, bekleme: {args.bekleme} sn")
    _, rapor_yolu = denemeyi_calistir(
        okuyucu, Path(ayar.ornek_formlar_klasoru), cikti, args.bekleme, args.form,
        dosyalar=dosyalar, esik_yuzde=args.esik, tekrar_komutu=tekrar_komutu,
    )
    print()
    print(rapor_yolu.read_text(encoding="utf-8"))
    print(f"\nRapor ve ham sonuçlar: veri/okuma_denemesi/{cikti.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
