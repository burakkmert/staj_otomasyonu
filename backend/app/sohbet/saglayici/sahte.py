"""Sahte cevaplayıcı: hiçbir servise bağlanmadan cevap verir. Testler internete çıkmaz, ücret harcamaz.

Doğru davranan bir modeli taklit eder (okumadaki sahte okuyucu gibi):
1. Verilen parçalar arasında duyuru ya da komisyonun cevabı varsa ve soruyla yeterince örtüşüyorsa
   önce ondan cevap verir (bunlar sonradan eklenen, değişen kaynaklardır).
2. Soru deneme setindeyse (deneme_seti.json) setin beklediği gibi davranır: beklenen bölüm
   verilen parçalar arasındaysa o parçayı alıntılar, değilse cevap vermez; "hocaya" sorularında
   cevap vermez. Böylece 15 soruluk test aramanın doğru bölümü bulup bulmadığını ve kodun
   kapılarını sınar. Gerçek modelin uydurup uydurmadığını ise yalnızca app.sohbet.deneme gösterir.
3. Başka bir soruda, soruyla en çok örtüşen satırı bulur; o satır sorunun yarısını kapsamıyorsa
   cevap vermez, kapsıyorsa satırın bulunduğu paragrafı alıntılar.
Hiçbir zaman parçalarda olmayan bir şey yazmaz.
"""

import json
from pathlib import Path

from app.sohbet.metin import kapsama, kucuk_harf, terimler
from app.sohbet.saglayici.temel import ModelCevabi, ParcaGirdisi

DENEME_SETI = Path(__file__).resolve().parent.parent / "deneme_seti.json"
# Sahte modelin "bu satır soruyu cevaplıyor" demesi için gereken örtüşme
SATIR_ESIGI = 0.5
DEGISKEN_KAYNAKLAR = ("duyuru", "hoca_cevabi")


def _anahtar(soru: str) -> str:
    return " ".join(kucuk_harf(soru).split())


def deneme_setini_oku(yol: Path = DENEME_SETI) -> dict[str, dict]:
    sorular = json.loads(yol.read_text(encoding="utf-8"))["sorular"]
    return {_anahtar(s["soru"]): s for s in sorular}


def _hucreler(satir: str) -> list[str]:
    return [h.strip() for h in satir.strip().strip("|").split("|")]


def _temiz(metin: str) -> str:
    """Alıntıyı ekranda okunur yapar: kalın yazı işaretleri kalkar, tablo satırları
    "• Zorunlu staj sayısı — Değer: 2, Durum: Karar" biçiminde yazılır."""
    cikti: list[str] = []
    baslik: list[str] | None = None
    for satir in metin.replace("**", "").splitlines():
        duz = satir.strip()
        if not duz.startswith("|"):
            baslik = None
            cikti.append(satir)
            continue
        if set(duz) <= set("|-: "):          # tablo ayırıcı satırı
            continue
        hucreler = _hucreler(duz)
        if baslik is None:
            baslik = hucreler
            continue
        ek = ", ".join(f"{b}: {h}" for b, h in zip(baslik[1:], hucreler[1:]) if h)
        cikti.append(f"• {hucreler[0]} — {ek}" if ek else f"• {hucreler[0]}")
    return "\n".join(cikti).strip()


def paragraflar(metin: str) -> list[str]:
    return [p.strip() for p in metin.split("\n\n") if p.strip()]


def en_iyi_paragraf(soru: str, parca: ParcaGirdisi) -> tuple[float, str]:
    """Parçada soruyla en çok örtüşen satırın kapsaması ve o satırın paragrafı."""
    t = terimler(soru)
    en_iyi = (0.0, "")
    for paragraf in paragraflar(parca.metin):
        for satir in paragraf.splitlines():
            k = kapsama(t, satir)
            if k > en_iyi[0]:
                en_iyi = (k, paragraf)
    return en_iyi


class SahteCevaplayici:
    saglayici = "sahte"
    model = "sahte"

    def __init__(self, deneme_seti: dict[str, dict] | None = None):
        self._set = deneme_setini_oku() if deneme_seti is None else deneme_seti

    def _cevap(self, parca: ParcaGirdisi, metin: str) -> ModelCevabi:
        return ModelCevabi(True, _temiz(metin), [parca.no], self.saglayici, self.model)

    def _yok(self) -> ModelCevabi:
        return ModelCevabi(False, "", [], self.saglayici, self.model)

    def cevapla(self, soru: str, parcalar: list[ParcaGirdisi]) -> ModelCevabi:
        t = terimler(soru)
        for p in parcalar:
            if p.kaynak in DEGISKEN_KAYNAKLAR and kapsama(t, f"{p.bolum}\n{p.metin}") >= SATIR_ESIGI:
                return self._cevap(p, p.metin)

        kayitli = self._set.get(_anahtar(soru))
        if kayitli is not None:
            if kayitli["beklenen"] != "cevap":
                return self._yok()
            for p in parcalar:
                if p.bolum in kayitli["beklenen_bolumler"]:
                    return self._cevap(p, p.metin)
            return self._yok()

        en_iyi: tuple[float, str, ParcaGirdisi | None] = (0.0, "", None)
        for p in parcalar:
            k, paragraf = en_iyi_paragraf(soru, p)
            if k > en_iyi[0]:
                en_iyi = (k, paragraf, p)
        k, paragraf, parca = en_iyi
        if parca is None or k < SATIR_ESIGI:
            return self._yok()
        return self._cevap(parca, paragraf)
