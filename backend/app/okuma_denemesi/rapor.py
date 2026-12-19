"""Okuma denemesinin raporu (Markdown)."""

from datetime import date

from app.okuma_denemesi.karsilastirma import DOGRU, OKUNAMADI, YANLIS, FormSonucu
from app.okuma_denemesi.maliyet import tahmini_maliyet


def _deger(d: str | None) -> str:
    return "(boş)" if d is None else f"`{d}`"


def _belge_kontrolu_metni(f: FormSonucu) -> str:
    durum = "okunuyor" if f.belge_okunuyor else "**okunamadı**"
    if f.belge_kontrolu_dogru:
        return f"{durum} (doğru)"
    return f"{durum} (**beklenmeyen**)"


def _ikinci_bakis_bolumu(okunanlar: list[FormSonucu]) -> list[str]:
    """Kaç kutuda iki okuma uyuştu, uyuşmayanlar hangileri, kaçı boşuna hocaya düşüyor."""
    bakilan = [f for f in okunanlar if f.ikinci_bakis is not None]
    bakilmayan = [f for f in okunanlar if f.ikinci_bakis is None and f.belge_okunuyor]
    satirlar = [(f.dosya, k, *d) for f in bakilan for k, d in f.ikinci_bakis.items()]
    farkli = [s for s in satirlar if s[3] != s[4]]
    s = [
        "## İmza ve kaşeye ikinci bakış",
        "",
        f"- İkinci kez bakılan form: {len(bakilan)}, işaret: {len(satirlar)}",
        f"- İki okuma uyuşmadı (hocaya düşer): {len(farkli)}",
        f"- Bunlardan ilk okuma doğruydu (boşuna hocaya düşen): {sum(b == ilk for _, _, b, ilk, _ in farkli)}",
        f"- İki okuma da aynı yanlışı yaptı (kaçan): {sum(ilk == iki != b for _, _, b, ilk, iki in satirlar)}",
    ]
    if bakilmayan:
        s.append(f"- İkinci bakış yapılmamış form (önceki denemeden alınan): {len(bakilmayan)}")
    if any(ilk != b or iki != b for _, _, b, ilk, iki in satirlar):
        s += ["", "| Form | İşaret | Beklenen | İlk okuma | İkinci bakış |", "|---|---|---|---|---|"]
        s += [f"| {d} | {k} | {b} | {ilk} | {iki} |" for d, k, b, ilk, iki in satirlar if ilk != b or iki != b]
    return s + [""]


def rapor_yaz(
    sonuclar: list[FormSonucu],
    saglayici: str,
    model: str,
    gun: date,
    durma_nedeni: str | None = None,
    cozunurluk: str | None = None,
    tekrar_komutu: str | None = None,
    olcutler: list[str] | None = None,
) -> str:
    okunanlar = [f for f in sonuclar if not f.hata]
    servis = [f for f in sonuclar if f.servis_hatasi]
    diger_hatalar = [f for f in sonuclar if f.hata and not f.servis_hatasi]

    giris = sum(f.giris_token for f in sonuclar)
    cikis = sum(f.cikis_token for f in sonuclar)
    dusunme = sum(f.dusunme_token for f in sonuclar)
    sure = sum(f.sure_sn for f in sonuclar)
    maliyet = tahmini_maliyet(model, gun, giris, cikis, dusunme)

    s: list[str] = [
        f"# Okuma denemesi: {saglayici} / {model}",
        "",
        f"Tarih: {gun.isoformat()} · Çözünürlük: {cozunurluk or 'model varsayılanı'} · "
        f"Okunan form: {len(okunanlar)} / {len(sonuclar)}",
        "",
    ]
    if durma_nedeni:
        s += [f"**Deneme yarıda kaldı:** {durma_nedeni}", ""]
        if tekrar_komutu:
            s += ["Kalan formları sonra okumak için (okunanlar yeniden okunmaz):", "", f"    {tekrar_komutu}", ""]
    s += olcutler or []
    s += _ikinci_bakis_bolumu(okunanlar)

    s += [
        "## Özet",
        "",
        "| Form | Belge kontrolü | Doğru | Yanlış | Okunamadı | Biçim farkı | Model emin ama yanlış "
        "| Kontrolden sonra emin ama yanlış | Hata | Süre (sn) | Token (giriş/görüntü/çıkış/düşünme) |",
        "|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for f in okunanlar:
        s.append(
            f"| {f.dosya}{' (bulanık)' if f.bulanik else ''} | {_belge_kontrolu_metni(f)} | "
            f"{f.say(DOGRU)} | {f.say(YANLIS)} | {f.say(OKUNAMADI)} | {f.bicim_farki} | "
            f"{f.emin_ama_yanlis} | {f.kontrolden_sonra_emin_ama_yanlis} | {f.hata_sayisi} | "
            f"{f.sure_sn:.1f} | {f.giris_token}/{f.goruntu_token}/{f.cikis_token}/{f.dusunme_token} |"
        )
    s += [
        f"| **Toplam** | {sum(bool(f.belge_kontrolu_dogru) for f in okunanlar)} / {len(okunanlar)} doğru | "
        f"{sum(f.say(DOGRU) for f in okunanlar)} | {sum(f.say(YANLIS) for f in okunanlar)} | "
        f"{sum(f.say(OKUNAMADI) for f in okunanlar)} | {sum(f.bicim_farki for f in okunanlar)} | "
        f"{sum(f.emin_ama_yanlis for f in okunanlar)} | "
        f"{sum(f.kontrolden_sonra_emin_ama_yanlis for f in okunanlar)} | "
        f"{sum(f.hata_sayisi for f in okunanlar)} | {sure:.1f} | "
        f"{giris}/{sum(f.goruntu_token for f in sonuclar)}/{cikis}/{dusunme} |",
        "",
        "- Biçim farkı (tarih, telefon, IBAN, tutar, boşluk, büyük/küçük harf) doğru sayıldı.",
        "- Belge kontrolü kodda yapılır: model belgenin okunmadığını söylerse, doküman no okunamazsa "
        "ya da alanların eşikten fazlası okunamadı veya emin değilse belge \"okunamadı\" olur.",
        "- Bulanık formun \"okunamadı\" çıkması doğru sonuçtur; o zaman değerleri kullanılmaz, hata sayılmaz.",
        "- \"Kontrolden sonra\": biçimi tutmayan TC, IBAN, vergi ve SGK no model emin dese de emin değil sayılır.",
        "",
    ]

    if servis:
        s += [
            "## Servis hatası (belge sorunu değil)",
            "",
            "Bu formlar sağlayıcıya ulaşılamadığı için okunmadı. Belge okunamadı sayılmaz.",
            "",
        ]
        s += [f"- {f.dosya}: {f.hata}" for f in servis]
        if tekrar_komutu:
            s += ["", "Yalnızca bu formları yeniden çalıştırmak için:", "", f"    {tekrar_komutu}"]
        s.append("")
    if diger_hatalar:
        s += ["## Diğer hatalar", ""]
        s += [f"- {f.dosya}: {f.hata}" for f in diger_hatalar]
        s.append("")

    s += [
        "## Maliyet",
        "",
        "- Bedava katmanda gerçek maliyet: 0 $",
        (
            f"- Ücretli katmanda olsaydı: {maliyet:.4f} $ (düşünme token'ları çıkış fiyatından)"
            if maliyet is not None
            else "- Ücretli katman fiyatı bu model için tabloda yok."
        ),
        "",
        "## Belge kontrolü ayrıntısı",
        "",
    ]
    for f in okunanlar:
        nedenler = "; ".join(f.belge_nedenleri) if f.belge_nedenleri else "-"
        s.append(f"- {f.dosya}: {_belge_kontrolu_metni(f)}. Nedenler: {nedenler}")
    s += ["", "## Yanlış ve okunamayan alanlar", ""]

    sorunlu_var = False
    for f in okunanlar:
        sorunlu = [k for k in f.kalemler if k.sonuc != DOGRU]
        if not sorunlu:
            continue
        sorunlu_var = True
        not_ = " (belge okunamadı; bu değerler kullanılmaz)" if f.belge_okunuyor is False else ""
        s += [
            f"### {f.dosya}{not_}",
            "",
            "| Alan | Sonuç | Model emin | Kontrolden sonra emin | Beklenen | Okunan |",
            "|---|---|---|---|---|---|",
        ]
        for k in sorunlu:
            etiket = "**emin ama yanlış**" if k.emin_ama_yanlis else k.sonuc
            kod_emin = "-" if k.kod_emin is None else ("evet" if k.kod_emin else "hayır")
            beklenen = _deger(k.beklenen) if k.beklenen_durum != "bos" else "(boş)"
            okunan = _deger(k.okunan) if k.okunan_durum == "dolu" or k.tur == "isaret" else f"({k.okunan_durum})"
            s.append(
                f"| {k.anahtar} | {etiket} | {'evet' if k.emin else 'hayır'} | {kod_emin} | {beklenen} | {okunan} |"
            )
        s.append("")
    if not sorunlu_var:
        s += ["Yok.", ""]
    return "\n".join(s)
