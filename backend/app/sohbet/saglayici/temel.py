"""Bütün soru-cevap sağlayıcılarının uyduğu ortak arayüz.

Uygulamanın geri kalanı yalnızca bunu bilir. Sağlayıcı, belge okuyucusuyla aynı ayardan gelir
(OKUMA_SAGLAYICI, OKUMA_MODELI); yeni bir sağlayıcı bu klasöre bir dosya ve saglayici/__init__.py'ye
bir satır ekler.

Modelden iki şey istenir:
1. benzer: yeni soru, daha önce onaylanmış sorulardan biriyle aynı mı? (aynı_soru_no ya da 0)
2. cevapla: verilen kaynak parçalarından cevap; karar "cevap", "emin_degil" ya da "alakasiz".
Cevabın gösterilip gösterilmeyeceğine yine kod karar verir (sohbet.cevapla).
"""

from dataclasses import dataclass, field
from typing import Protocol

from app.sohbet.istem import (
    BENZER_SEMASI, BENZER_TALIMAT, CEVAP_SEMASI, TALIMAT, benzer_istemi, benzeri_coz, cevabi_coz, istem_metni,
)

CEVAP, EMIN_DEGIL, ALAKASIZ = "cevap", "emin_degil", "alakasiz"
KARARLAR = (CEVAP, EMIN_DEGIL, ALAKASIZ)


class SohbetServisHatasi(Exception):
    """Model cevap veremedi (bağlantı, kota, zaman aşımı, bozuk cevap). Soru komisyona düşer.
    Mesaj hiçbir zaman API anahtarını içermez."""


@dataclass
class ParcaGirdisi:
    """Modele giden bir kaynak parçası. no: istemdeki numarası (1'den başlar)."""

    no: int
    kaynak: str          # ayarlar, belge, duyuru, hoca_cevabi
    bolum: str
    metin: str


@dataclass
class BenzerGirdisi:
    """Daha önce onaylanmış bir soru ve cevabı. no: istemdeki numarası (1'den başlar)."""

    no: int
    soru: str
    cevap: str


@dataclass
class Kullanim:
    saglayici: str
    model: str
    giris_token: int = 0
    cikis_token: int = 0


@dataclass
class ModelCevabi:
    karar: str                    # cevap, emin_degil, alakasiz
    cevap: str
    kaynak_nolari: list[int]
    saglayici: str
    model: str
    giris_token: int = 0
    cikis_token: int = 0
    ham: dict = field(default_factory=dict)

    @property
    def cevap_var(self) -> bool:
        return self.karar == CEVAP


@dataclass
class BenzerKarari:
    ayni_soru_no: int             # 0: hiçbiri aynı değil
    saglayici: str
    model: str
    giris_token: int = 0
    cikis_token: int = 0


class Cevaplayici(Protocol):
    saglayici: str
    model: str

    def benzer(self, soru: str, adaylar: list[BenzerGirdisi]) -> BenzerKarari: ...

    def cevapla(self, soru: str, parcalar: list[ParcaGirdisi]) -> ModelCevabi: ...


class JsonCevaplayici:
    """Bir talimat ve metin gönderip şemaya uyan JSON alan sağlayıcıların ortak kısmı."""

    saglayici = ""
    model = ""

    def _json(self, sistem: str, metin: str, sema: dict) -> tuple[object, Kullanim, dict]:
        raise NotImplementedError

    def benzer(self, soru: str, adaylar: list[BenzerGirdisi]) -> BenzerKarari:
        veri, k, _ = self._json(BENZER_TALIMAT, benzer_istemi(soru, adaylar), BENZER_SEMASI)
        no = benzeri_coz(veri)
        if no is None:
            raise SohbetServisHatasi("Benzer soru cevabı şemaya uymuyor.")
        return BenzerKarari(no, self.saglayici, self.model, k.giris_token, k.cikis_token)

    def cevapla(self, soru: str, parcalar: list[ParcaGirdisi]) -> ModelCevabi:
        veri, k, ham = self._json(TALIMAT, istem_metni(soru, parcalar), CEVAP_SEMASI)
        cozulen = cevabi_coz(veri)
        if cozulen is None:
            raise SohbetServisHatasi("Cevap şemaya uymuyor.")
        karar, cevap, nolar = cozulen
        return ModelCevabi(karar, cevap, nolar, self.saglayici, self.model, k.giris_token, k.cikis_token, ham)
