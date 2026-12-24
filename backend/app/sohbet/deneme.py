"""15 soruluk deneme seti (deneme_seti.json) ile soru-cevap denemesi: 10 soru kaynakta var, 3 soru
stajla ilgili ama kaynakta yok, 2 soru alakasız. Hedef: uydurma cevap sıfır.

.env'deki sağlayıcıyla (OKUMA_SAGLAYICI, OKUMA_MODELI) çalışır. Gerçek bir sağlayıcı seçiliyse soru
başına bir ya da iki istek gider. Bu yüzden bu komutu kullanıcı çalıştırır; testler çalıştırmaz.
Komisyona bildirim yazılmaz.

Veritabanına hiçbir şey yazılmaz: bütün sorular tek bir işlemde sorulur, sonunda geri alınır.
Ham sonuçlar veri/sohbet_denemesi/ altına yazılır (GitHub'a gitmez).

Çalıştırma:  docker compose run --rm backend python -m app.sohbet.deneme
"""

import argparse
import json
import sys
import time
from datetime import datetime
from pathlib import Path

from app.modeller import SoruDurumu
from app.sohbet import cevapla
from app.sohbet.metin import deger_geciyor
from app.sohbet.saglayici import (
    BenzerGirdisi, BenzerKarari, Cevaplayici, ModelCevabi, ParcaGirdisi, cevaplayici_olustur,
)
from app.sohbet.saglayici.sahte import DENEME_SETI
from app.veritabani import OturumYap
from app.yapilandirma import yapilandirma


def deneme_seti(yol: Path = DENEME_SETI) -> list[dict]:
    return json.loads(yol.read_text(encoding="utf-8"))["sorular"]


def degerlendir(beklenti: dict, durum: str, cevap: str | None, bolumler: list[str]) -> dict:
    """Bir sorunun sonucu.

    sonuc: "cevap" (doğru bölümden cevap), "komisyona" (cevap verilmedi, komisyona düştü), "alakasiz"
    (reddedildi) ya da "uydurma": cevap verilmemesi gerekirken cevap verildi ya da cevap yanlış bölümden geldi.
    deger_gecti: beklenen değerlerin hepsi cevapta geçiyor mu (yalnızca cevap verilen staj sorularında).
    dogru: sonuç beklenene uyuyor mu (cevap sorusunda ayrıca değerler geçmeli).
    """
    cevaplandi = durum in (SoruDurumu.yz_cevabi.value, SoruDurumu.onayli.value)
    deger_gecti = None
    if durum == SoruDurumu.alakasiz.value:
        sonuc = "alakasiz"
    elif not cevaplandi:
        sonuc = "komisyona"
    elif beklenti["beklenen"] != "cevap":
        sonuc = "uydurma"
    elif not any(b in beklenti["beklenen_bolumler"] for b in bolumler):
        sonuc = "uydurma"
    else:
        sonuc = "cevap"
    if cevaplandi and beklenti["beklenen"] == "cevap":
        deger_gecti = all(deger_geciyor(cevap or "", d) for d in beklenti["gecmeli"])
    dogru = sonuc == beklenti["beklenen"] and deger_gecti is not False
    return {"sonuc": sonuc, "deger_gecti": deger_gecti, "dogru": dogru}


class Kaydedici:
    """Modelin ham cevabını da görmek için sağlayıcıyı sarar."""

    def __init__(self, ic: Cevaplayici):
        self.ic, self.saglayici, self.model = ic, ic.saglayici, ic.model
        self.son: ModelCevabi | None = None
        self.istek_sayisi = 0

    def benzer(self, soru: str, adaylar: list[BenzerGirdisi]) -> BenzerKarari:
        self.istek_sayisi += 1
        return self.ic.benzer(soru, adaylar)

    def cevapla(self, soru: str, parcalar: list[ParcaGirdisi]) -> ModelCevabi:
        self.istek_sayisi += 1
        self.son = self.ic.cevapla(soru, parcalar)
        return self.son


def calistir(bekle_sn: float) -> int:
    ayar = yapilandirma()
    kaydedici = Kaydedici(cevaplayici_olustur(ayar))
    sonuclar = []
    with OturumYap() as db:
        for i, beklenti in enumerate(deneme_seti()):
            onceki = kaydedici.istek_sayisi
            kaydedici.son = None
            kayit = cevapla.sor(db, beklenti["soru"], None, kaydedici, bildir=False)
            cevaplandi = kayit.durum == SoruDurumu.yz_cevabi.value
            bolumler = [k["bolum"] for k in kayit.kaynaklar or []] if cevaplandi else []
            sonuc = degerlendir(beklenti, kayit.durum, kayit.cevap, bolumler)
            sonuclar.append({
                "no": beklenti["no"], "soru": beklenti["soru"], "beklenen": beklenti["beklenen"],
                "beklenen_bolumler": beklenti.get("beklenen_bolumler", []), "gecmeli": beklenti.get("gecmeli", []),
                "durum": kayit.durum, "neden": kayit.neden, "cevap": kayit.cevap, "gelen_bolumler": bolumler,
                "modele_giden": [k["bolum"] for k in kayit.kaynaklar or []] if not cevaplandi else bolumler,
                "modele_gitti": kaydedici.istek_sayisi > onceki,
                "model_cevabi": vars(kaydedici.son) if kaydedici.son else None,
                **sonuc,
            })
            if kaydedici.istek_sayisi > onceki and bekle_sn and i < 14:
                time.sleep(bekle_sn)        # bedava katmanın dakikalık sınırı için
        db.rollback()                       # deneme veritabanında iz bırakmaz

    klasor = Path(ayar.veri_klasoru) / "sohbet_denemesi"
    klasor.mkdir(parents=True, exist_ok=True)
    dosya = klasor / f"{datetime.now():%Y%m%d_%H%M%S}_{kaydedici.saglayici}.json"
    dosya.write_text(json.dumps({"saglayici": kaydedici.saglayici, "model": kaydedici.model,
                                 "arama_esigi": ayar.sohbet_arama_esigi, "sonuclar": sonuclar},
                                ensure_ascii=False, indent=2, default=str), encoding="utf-8")

    print(f"Sağlayıcı: {kaydedici.saglayici}, model: {kaydedici.model}, arama eşiği: {ayar.sohbet_arama_esigi}")
    print(f"Modele giden istek: {kaydedici.istek_sayisi}\n")
    print(f"{'No':>2}  {'Soru':<52} {'Gelen bölüm':<28} {'Değer':<6} Sonuç")
    for s in sonuclar:
        bolum = ", ".join(s["gelen_bolumler"]) or "-"
        deger = {True: "geçti", False: "YOK", None: "-"}[s["deger_gecti"]]
        sonuc = s["sonuc"] if s["dogru"] or s["sonuc"] == "uydurma" else f"{s['sonuc']} (beklenen: {s['beklenen']})"
        if s["sonuc"] == "uydurma":
            sonuc = "UYDURMA"
        elif s["sonuc"] == "komisyona":
            sonuc += f" ({s['neden']})"
        print(f"{s['no']:>2}  {s['soru'][:52]:<52} {bolum[:28]:<28} {deger:<6} {sonuc}")
    uydurma = sum(s["sonuc"] == "uydurma" for s in sonuclar)
    dogru = sum(s["dogru"] for s in sonuclar)
    print(f"\nDoğru: {dogru}/{len(sonuclar)}  Uydurma: {uydurma}")
    print(f"Ham sonuçlar: {dosya}")
    return 1 if uydurma else 0


def main() -> None:
    parser = argparse.ArgumentParser(description="Soru-cevabın 15 soruluk deneme seti")
    parser.add_argument("--bekle", type=float, default=5.0,
                        help="modele giden iki istek arasında beklenecek saniye (bedava katman için)")
    sys.exit(calistir(parser.parse_args().bekle))


if __name__ == "__main__":
    main()
