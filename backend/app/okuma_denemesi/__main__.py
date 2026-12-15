"""Okuma denemesi: ornek_formlar içindeki belgeleri okutur ve beklenen.json ile karşılaştırır.

Çalıştırma (Docker içinde):
    docker compose run --rm backend python -m app.okuma_denemesi
    docker compose run --rm backend python -m app.okuma_denemesi --form 01
    docker compose run --rm backend python -m app.okuma_denemesi --model gemini-3.8-flash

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
from app.okuma.temel import Belge, GunlukSinirDoldu, OkumaHatasi, Okuyucu
from app.okuma_denemesi.karsilastirma import FormSonucu, bulanik_mi, karsilastir
from app.okuma_denemesi.rapor import rapor_yaz
from app.yapilandirma import yapilandirma


def denemeyi_calistir(
    okuyucu: Okuyucu,
    formlar_klasoru: Path,
    cikti_klasoru: Path,
    bekleme_sn: float,
    form_filtresi: str | None = None,
    uyu: Callable[[float], None] = time.sleep,
    yaz: Callable[[str], None] = print,
) -> tuple[list[FormSonucu], Path]:
    beklenen = json.loads((formlar_klasoru / "beklenen.json").read_text(encoding="utf-8"))
    formlar = beklenen["formlar"]
    if form_filtresi:
        formlar = [f for f in formlar if f"_{form_filtresi}_" in f["dosya"]]
        if not formlar:
            raise SystemExit(f"'{form_filtresi}' numaralı form beklenen.json'da yok.")

    ham_klasoru = cikti_klasoru / "ham"
    ham_klasoru.mkdir(parents=True, exist_ok=True)

    sonuclar: list[FormSonucu] = []
    durma_nedeni = None
    for sira, form in enumerate(formlar):
        tanim = BELGELER[form["belge"]]
        if sira > 0 and bekleme_sn > 0:
            uyu(bekleme_sn)          # bedava katmanın dakikalık sınırı için
        yaz(f"[{sira + 1}/{len(formlar)}] {form['dosya']} okunuyor...")

        try:
            belge = Belge.dosyadan(formlar_klasoru / form["dosya"])
            okuma = okuyucu.oku(belge, tanim)
        except GunlukSinirDoldu as e:
            durma_nedeni = str(e)
            yaz(f"  DURDU: {e}")
            break
        except OkumaHatasi as e:
            sonuclar.append(FormSonucu(form["dosya"], form["belge"], bulanik_mi(form), hata=str(e)))
            yaz(f"  HATA: {e}")
            continue

        ham = {k: v for k, v in okuma.ham_cevap.items() if k != "input"}
        (ham_klasoru / f"{Path(form['dosya']).stem}.json").write_text(
            json.dumps({"okunan": okuma.veri, "ham_cevap": ham}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        sonuc = karsilastir(form, okuma.veri, tanim)
        sonuc.sure_sn = okuma.sure_sn
        sonuc.giris_token = okuma.giris_token
        sonuc.cikis_token = okuma.cikis_token
        sonuc.dusunme_token = okuma.dusunme_token
        sonuc.deneme_sayisi = okuma.deneme_sayisi
        sonuclar.append(sonuc)
        yaz(f"  doğru {sonuc.say('dogru')}, yanlış {sonuc.say('yanlis')}, okunamadı {sonuc.say('okunamadi')}")

    rapor = rapor_yaz(sonuclar, okuyucu.saglayici, okuyucu.model, date.today(), durma_nedeni)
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
    args = ap.parse_args(argv)

    if args.model:
        ayar = ayar.model_copy(update={"okuma_modeli": args.model})
    try:
        okuyucu = okuyucu_olustur(ayar)
    except OkumaHatasi as e:
        print(f"Okuyucu hazırlanamadı: {e}", file=sys.stderr)
        return 2

    zaman = datetime.now().strftime("%Y%m%d_%H%M%S")
    cikti = Path(ayar.veri_klasoru) / "okuma_denemesi" / f"{zaman}_{okuyucu.saglayici}_{okuyucu.model}"
    print(f"Sağlayıcı: {okuyucu.saglayici}, model: {okuyucu.model}, bekleme: {args.bekleme} sn")
    _, rapor_yolu = denemeyi_calistir(
        okuyucu, Path(ayar.ornek_formlar_klasoru), cikti, args.bekleme, args.form
    )
    print()
    print(rapor_yolu.read_text(encoding="utf-8"))
    print(f"\nRapor ve ham sonuçlar: {cikti}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
