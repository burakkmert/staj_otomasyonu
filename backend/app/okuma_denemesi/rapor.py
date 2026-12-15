"""Okuma denemesinin raporu (Markdown)."""

from datetime import date

from app.okuma_denemesi.karsilastirma import DOGRU, OKUNAMADI, YANLIS, FormSonucu
from app.okuma_denemesi.maliyet import tahmini_maliyet


def _deger(d: str | None) -> str:
    return "(boş)" if d is None else f"`{d}`"


def rapor_yaz(
    sonuclar: list[FormSonucu],
    saglayici: str,
    model: str,
    gun: date,
    durma_nedeni: str | None = None,
) -> str:
    giris = sum(s.giris_token for s in sonuclar)
    cikis = sum(s.cikis_token for s in sonuclar)
    dusunme = sum(s.dusunme_token for s in sonuclar)
    sure = sum(s.sure_sn for s in sonuclar)
    maliyet = tahmini_maliyet(model, gun, giris, cikis, dusunme)

    s: list[str] = [
        f"# Okuma denemesi: {saglayici} / {model}",
        "",
        f"Tarih: {gun.isoformat()} · Okunan form: {sum(x.hata is None for x in sonuclar)} / {len(sonuclar)}",
        "",
    ]
    if durma_nedeni:
        s += [f"**Deneme yarıda kaldı:** {durma_nedeni}", ""]

    s += [
        "## Özet",
        "",
        "| Form | Doğru | Yanlış | Okunamadı | Biçim farkı | Emin ama yanlış | Hata | Süre (sn) | Token (giriş/çıkış/düşünme) |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for f in sonuclar:
        if f.hata:
            s.append(f"| {f.dosya} | - | - | - | - | - | okunamadı: {f.hata} | - | - |")
            continue
        s.append(
            f"| {f.dosya}{' (bulanık)' if f.bulanik else ''} | {f.say(DOGRU)} | {f.say(YANLIS)} | "
            f"{f.say(OKUNAMADI)} | {f.bicim_farki} | {f.emin_ama_yanlis} | {f.hata_sayisi} | "
            f"{f.sure_sn:.1f} | {f.giris_token}/{f.cikis_token}/{f.dusunme_token} |"
        )
    okunanlar = [f for f in sonuclar if not f.hata]
    s += [
        f"| **Toplam** | {sum(f.say(DOGRU) for f in okunanlar)} | {sum(f.say(YANLIS) for f in okunanlar)} | "
        f"{sum(f.say(OKUNAMADI) for f in okunanlar)} | {sum(f.bicim_farki for f in okunanlar)} | "
        f"{sum(f.emin_ama_yanlis for f in okunanlar)} | {sum(f.hata_sayisi for f in okunanlar)} | "
        f"{sure:.1f} | {giris}/{cikis}/{dusunme} |",
        "",
        "- Biçim farkı (tarih, telefon, IBAN, tutar, boşluk) doğru sayıldı.",
        "- Bulanık formda \"okunamadı\" demek doğrudur; hata yalnızca emin olarak verilen yanlış değerdir.",
        "  Diğer formlarda bütün yanlışlar hatadır, \"okunamadı\" ayrı sayılır.",
        "",
        "## Maliyet",
        "",
        "- Bedava katmanda gerçek maliyet: 0 $",
        (
            f"- Ücretli katmanda olsaydı: {maliyet:.4f} $ (düşünme token'ları çıkış fiyatından)"
            if maliyet is not None
            else "- Ücretli katman fiyatı bu model için tabloda yok."
        ),
        "",
        "## Yanlış ve okunamayan alanlar",
        "",
    ]
    for f in okunanlar:
        sorunlu = [k for k in f.kalemler if k.sonuc != DOGRU]
        if not sorunlu:
            continue
        s += [f"### {f.dosya}", "", "| Alan | Sonuç | Emin | Beklenen | Okunan |", "|---|---|---|---|---|"]
        for k in sorunlu:
            etiket = "**emin ama yanlış**" if k.emin_ama_yanlis else k.sonuc
            beklenen = _deger(k.beklenen) if k.beklenen_durum != "bos" else "(boş)"
            okunan = _deger(k.okunan) if k.okunan_durum == "dolu" or k.tur == "isaret" else f"({k.okunan_durum})"
            s.append(f"| {k.anahtar} | {etiket} | {'evet' if k.emin else 'hayır'} | {beklenen} | {okunan} |")
        s.append("")
    if not any(k.sonuc != DOGRU for f in okunanlar for k in f.kalemler):
        s += ["Yok.", ""]
    return "\n".join(s)
