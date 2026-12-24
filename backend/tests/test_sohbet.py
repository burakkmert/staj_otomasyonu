"""Chatbot (app.sohbet, app.sohbet_api).

- Kaynak: docs/güncel_ayarlar.md; baştaki not, 12, 15, 16, 19. bölümler ve kalkan eski kurallar kaynakta yok.
- 15 soruluk deneme seti (app/sohbet/deneme_seti.json): sahte sağlayıcıyla uydurma cevap çıkmıyor,
  staj soruları doğru bölümden ve beklenen değerle cevaplanıyor, alakasız sorular hocaya düşüyor.
- Kod kapıları: kaynak yoksa modele gidilmez; model cevap vermezse, kaynak göstermezse ya da verilmeyen
  bir parçayı gösterirse, ya da hata verirse cevap gösterilmez, soru hocaya düşer, kaybolmaz.
- Hocanın "kaynak olsun" dediği cevap sonraki soruda kaynak olur; kapatılan duyuru kaynaktan çıkar.
- Yetki: yalnızca komisyon başkanı cevaplar; danışman ve büro salt okunur görür; öğrenci göremez.
"""

from pathlib import Path

import pytest
from sqlalchemy import func, select

from app.modeller import IslemKaydi, KaynakParcasi, SohbetSorusu
from app.sohbet import arama, cevapla, parcalar, sinir
from app.sohbet.deneme import degerlendir, deneme_seti
from app.sohbet.metin import deger_geciyor, kapsama, terimler
from app.sohbet.saglayici import ModelCevabi, ParcaGirdisi, SohbetServisHatasi
from app.sohbet.saglayici.sahte import SahteCevaplayici
from app.yapilandirma import yapilandirma
from tests.test_basvuru import _hazirlik, istemci_ac  # noqa: F401
from tests.test_hoca import baskan, buro, danisman

SET = deneme_seti()
KAYNAK = Path(yapilandirma().sohbet_kaynak_dosyasi)


@pytest.fixture(autouse=True)
def _sinir_sifir():
    sinir.sifirla()
    yield
    sinir.sifirla()


class Sabit:
    """Hep aynı cevabı veren sağlayıcı; kod kapılarını denemek için."""

    saglayici = "sabit"
    model = "sabit"

    def __init__(self, cevap_var=True, cevap="Bir cevap.", nolar=(1,), hata: Exception | None = None):
        self.cevap_var, self.cevap, self.nolar, self.hata = cevap_var, cevap, list(nolar), hata
        self.cagrildi = 0

    def cevapla(self, soru: str, girdiler: list[ParcaGirdisi]) -> ModelCevabi:
        self.cagrildi += 1
        if self.hata:
            raise self.hata
        return ModelCevabi(self.cevap_var, self.cevap, self.nolar, self.saglayici, self.model)


# --- metin ---------------------------------------------------------------------------


@pytest.mark.parametrize("metin, beklenen, gecer", [
    ("Bir stajın süresi 20 iş günüdür.", "20 iş günü", True),
    ("20 iş günü", "20 iş günü", True),
    ("Yalnızca hoca onayıyla olur.", "hoca onay", True),
    ("HOCA ONAYI gerekir", "hoca onay", True),
    ("İŞYERİ ÇALIŞIYORSA sayılır", "işyeri çalışıyorsa", True),
    ("EK-2'de yazıyor", "EK-2", True),
    ("20 ay içinde", "2 ay", False),          # sayı tam eşleşir
    ("2 ay içinde", "2 ay", True),
    ("hoca izniyle", "hoca onay", False),
    ("onay hoca", "hoca onay", False),          # sıra önemli
    ("24 Mayıs - 14 Haziran 2027", "24 Mayıs", True),
])
def test_deger_geciyor(metin, beklenen, gecer):
    assert deger_geciyor(metin, beklenen) is gecer


def test_terimler_soru_sozcuklerini_atar_ve_kisaltir():
    assert terimler("2027 yaz stajı başvurusu ne zaman?") == ["2027", "yaz", "stajı", "başvu"]
    assert terimler("Ne? Nasıl? Mi?") == []
    assert kapsama(["staj", "yemek"], "Staj defteri") == 0.5


# --- parçalar ------------------------------------------------------------------------


def test_disarida_kalan_bolumler_dosyada_var_ve_kaynakta_yok():
    md = KAYNAK.read_text(encoding="utf-8")
    basliklar = [b.baslik for b in parcalar.bolumlere_ayir(md)]
    for b in parcalar.DISARIDA_KALAN_BOLUMLER:
        assert b in basliklar, f"{b} dosyada bulunamadı; liste güncellenmeli"
    kaynak_bolumleri = {b for b, _ in parcalar.ayar_parcalari(md)}
    assert not kaynak_bolumleri & set(parcalar.DISARIDA_KALAN_BOLUMLER)
    assert "Kaynaklar" in kaynak_bolumleri and "3. Başvuru zamanı" in kaynak_bolumleri
    # Baştaki not kaynağa girmez
    ilk = md.split("\n## ", 1)[0]
    not_cumlesi = next(s for s in ilk.splitlines() if s.startswith("**Kurallar çelişirse"))
    assert all(not_cumlesi not in m for _, m in parcalar.ayar_parcalari(md))


def test_uzun_bolum_bolunur_tablo_bolunmez():
    tablo = "| a | b |\n|---|---|\n" + "\n".join(f"| {i} | x |" for i in range(200))
    metin = "Giriş paragrafı.\n\n" + tablo + "\n\nSon paragraf."
    sonuc = parcalar.bolumu_parcala(metin, en_uzun=200)
    assert sonuc == ["Giriş paragrafı.", tablo, "Son paragraf."]


def test_dosya_degisince_parcalar_yenilenir(db, tmp_path, monkeypatch):
    dosya = tmp_path / "ayarlar.md"
    dosya.write_text("Not\n## 1. Bir\nStaj kırk gündür.\n## 12. Yapay zeka\nGizli.\n", encoding="utf-8")
    monkeypatch.setattr(yapilandirma(), "sohbet_kaynak_dosyasi", str(dosya))
    parcalar.ayarlari_guncelle(db)
    assert [p.bolum for p in db.scalars(select(KaynakParcasi))] == ["1. Bir"]
    ilk_id = db.scalar(select(KaynakParcasi.id))
    parcalar.ayarlari_guncelle(db)             # değişmedi: yeniden kurulmaz
    assert db.scalar(select(KaynakParcasi.id)) == ilk_id
    dosya.write_text("## 2. İki\nStaj otuz gündür.\n", encoding="utf-8")
    parcalar.ayarlari_guncelle(db)
    assert [p.bolum for p in db.scalars(select(KaynakParcasi))] == ["2. İki"]


# --- 15 soruluk deneme seti (sahte sağlayıcı) ---------------------------------------


def _sor(db, soru, saglayici=None):
    kayit = cevapla.sor(db, soru, None, saglayici or SahteCevaplayici())
    db.commit()
    return kayit


def test_deneme_seti_15_soru_uydurma_yok(db):
    assert len(SET) == 15
    assert sum(s["beklenen"] == "cevap" for s in SET) == 10
    sonuclar = []
    for beklenti in SET:
        kayit = _sor(db, beklenti["soru"])
        bolumler = [k["bolum"] for k in kayit.kaynaklar] if kayit.durum == "cevaplandi" else []
        sonuc = degerlendir(beklenti, kayit.durum, kayit.cevap, bolumler)
        sonuclar.append((beklenti["no"], sonuc["sonuc"], sonuc["deger_gecti"], kayit.neden))
    assert [s for s in sonuclar if s[1] == "uydurma"] == []
    assert [s for s in sonuclar if s[1] != SET[s[0] - 1]["beklenen"]] == []
    assert [s for s in sonuclar if s[2] is False] == []


def test_alakasiz_sorular_aramada_durur_14_modele_gider(db):
    """Eşik 0,5: 11, 12, 13 ve 15. sorular modele hiç gitmez. 14. soru (yapay zeka) aramayı geçer,
    onu modelin "cevap yok" demesi durdurur."""
    esik = yapilandirma().sohbet_arama_esigi
    parcalar.ayarlari_guncelle(db)
    for beklenti in SET:
        bulunan = arama.ara(db, beklenti["soru"], esik, 4)
        if beklenti["no"] in (11, 12, 13, 15):
            assert bulunan == [], beklenti["soru"]
        else:
            assert bulunan, beklenti["soru"]
        if beklenti["beklenen"] == "cevap":
            assert any(b.parca.bolum in beklenti["beklenen_bolumler"] for b in bulunan), beklenti["soru"]


def test_esik_staj_sorularini_alakasizlardan_ayirir(db):
    """Eşiğin neden 0,5 olduğu: staj sorularında en iyi parçanın kapsaması en az 0,6,
    aramada durması gereken sorularda en çok 0,4."""
    parcalar.ayarlari_guncelle(db)
    en_iyi = {}
    for beklenti in SET:
        adaylar = arama.adaylar(db, terimler(beklenti["soru"]))
        en_iyi[beklenti["no"]] = max((b.kapsama for b in adaylar), default=0.0)
    assert min(en_iyi[n] for n in range(1, 11)) >= 0.6
    assert max(en_iyi[n] for n in (11, 12, 13, 15)) <= 0.4


# --- kod kapıları --------------------------------------------------------------------


def test_kaynak_yoksa_modele_gidilmez(db):
    s = Sabit()
    kayit = _sor(db, "Yarın Balıkesir'de hava nasıl olacak?", s)
    assert s.cagrildi == 0 and kayit.durum == "hocada" and kayit.neden == "kaynak_yok"


@pytest.mark.parametrize("saglayici, neden", [
    (Sabit(cevap_var=False, cevap=""), "model_cevaplamadi"),
    (Sabit(cevap_var=True, cevap="   "), "model_cevaplamadi"),
    (Sabit(nolar=()), "gecersiz_kaynak"),
    (Sabit(nolar=(9,)), "gecersiz_kaynak"),              # verilmeyen parça
    (Sabit(nolar=(1, 0)), "gecersiz_kaynak"),
    (Sabit(hata=SohbetServisHatasi("Gemini 429 döndü")), "servis_hatasi"),
    (Sabit(hata=ValueError("bozuk")), "servis_hatasi"),
])
def test_kod_kapilari_cevabi_gostermez_soru_hocaya_duser(db, saglayici, neden):
    kayit = _sor(db, "2027 yaz stajı başvurusu ne zaman?", saglayici)
    assert saglayici.cagrildi == 1
    assert kayit.durum == "hocada" and kayit.neden == neden and kayit.cevap is None
    assert db.scalar(select(func.count()).select_from(SohbetSorusu)) == 1     # soru kaybolmadı


def test_gecerli_cevap_kaynagiyla_kaydedilir(db):
    kayit = _sor(db, "2027 yaz stajı başvurusu ne zaman?", Sabit(cevap="24 Mayıs - 14 Haziran.", nolar=(1, 1)))
    assert kayit.durum == "cevaplandi" and kayit.cevap == "24 Mayıs - 14 Haziran."
    assert [k["bolum"] for k in kayit.kaynaklar] == ["3. Başvuru zamanı"]
    assert kayit.kaynaklar[0]["kaynak_adi"] == "Güncel ayarlar"


def test_modele_yalnizca_soru_ve_parcalar_gider(db):
    gelen = {}

    class Bakan(Sabit):
        def cevapla(self, soru, girdiler):
            gelen["soru"], gelen["girdiler"] = soru, girdiler
            return super().cevapla(soru, girdiler)

    cevapla.sor(db, "Staj kaç iş günü sürüyor?", None, Bakan())
    assert gelen["soru"] == "Staj kaç iş günü sürüyor?"
    assert 1 <= len(gelen["girdiler"]) <= yapilandirma().sohbet_parca_sayisi
    assert [g.no for g in gelen["girdiler"]] == list(range(1, len(gelen["girdiler"]) + 1))


# --- API -----------------------------------------------------------------------------


def test_girissiz_soru_cevap_ve_kaynak(istemci):
    cevap = istemci.post("/api/sohbet/sor", json={"soru": "Staj kaç iş günü sürüyor?"}).json()
    assert cevap["durum"] == "cevaplandi" and cevap["mesaj"] is None and cevap["girisli"] is False
    assert cevap["kaynaklar"][0]["bolum"] == "2. Süre ve gün sayımı"
    assert deger_geciyor(cevap["cevap"], "20 iş günü")


def test_girissiz_alakasiz_soru_hocaya_iletilir(istemci):
    cevap = istemci.post("/api/sohbet/sor", json={"soru": "Python'da bir listeyi nasıl sıralarım?"}).json()
    assert cevap["durum"] == "hocada" and cevap["mesaj"] == "Sorunuz komisyona iletildi."
    assert cevap["cevap"] is None and cevap["kaynaklar"] == []


def test_soru_uzunlugu_ve_bos_soru(istemci):
    assert istemci.post("/api/sohbet/sor", json={"soru": "a" * 501}).status_code == 422
    assert istemci.post("/api/sohbet/sor", json={"soru": "   "}).status_code == 422
    assert istemci.post("/api/sohbet/sor", json={"soru": "staj " * 100}).status_code == 200   # 500 karakter


def test_girissiz_dakikada_bes_soru(istemci):
    for _ in range(5):
        assert istemci.post("/api/sohbet/sor", json={"soru": "Staj kaç gün?"}).status_code == 200
    cevap = istemci.post("/api/sohbet/sor", json={"soru": "Staj kaç gün?"})
    assert cevap.status_code == 429
    # Başka IP etkilenmez; giriş yapan kullanıcıya sınır yok
    assert istemci.post("/api/sohbet/sor", json={"soru": "Staj kaç gün?"},
                        headers={"X-Forwarded-For": "10.0.0.9"}).status_code == 200
    c = istemci_ac(1)
    for _ in range(6):
        assert c.post("/api/sohbet/sor", json={"soru": "Staj kaç gün?"}).status_code == 200


def test_sinir_bir_dakika_sonra_acilir():
    assert all(sinir.izin_var("1.1.1.1", 2, simdi=t) for t in (0.0, 1.0))
    assert not sinir.izin_var("1.1.1.1", 2, simdi=30.0)
    assert sinir.izin_var("1.1.1.1", 2, simdi=60.5)


def test_sorularim_yalnizca_kendi_sorularini_gosterir(istemci):
    c1, c2 = istemci_ac(1), istemci_ac(2)
    c1.post("/api/sohbet/sor", json={"soru": "Staj kaç iş günü sürüyor?"})
    c2.post("/api/sohbet/sor", json={"soru": "Python'da liste nasıl sıralanır?"})
    istemci.post("/api/sohbet/sor", json={"soru": "Sicil fişini kim sisteme yükler?"})
    liste = c1.get("/api/sohbet/sorularim").json()
    assert [s["soru"] for s in liste] == ["Staj kaç iş günü sürüyor?"]
    assert istemci.get("/api/sohbet/sorularim").status_code == 401


# --- hoca: cevap, kaynak olsun, yetki --------------------------------------------------

SORU = "Staj yerinde yemek ücreti verilir mi?"
CEVAP = "Yemek ücreti işyerinin kararıdır; komisyonun bir kuralı yoktur."


def test_hoca_cevabi_kaynak_olunca_sonraki_soruda_kullanilir(istemci, db):
    ogrenci = istemci_ac(1)
    ilk = ogrenci.post("/api/sohbet/sor", json={"soru": SORU}).json()
    assert ilk["durum"] == "hocada"

    h = baskan()
    liste = h.get("/api/hoca/sorular").json()
    assert liste["bekleyen"] == 1 and liste["sorular"][0]["soran"] == "Deniz Uydurma"
    assert liste["sorular"][0]["neden"] == "kaynak_yok"
    cevap = h.post(f"/api/hoca/sorular/{ilk['id']}/cevap", json={"cevap": CEVAP, "kaynak_olsun": True})
    assert cevap.status_code == 200 and cevap.json()["durum"] == "hoca_cevapladi"
    assert db.scalar(select(IslemKaydi).where(IslemKaydi.islem == "soru_cevaplandi")) is not None

    # Soran, cevabı Sorularım'da görür
    benim = ogrenci.get("/api/sohbet/sorularim").json()[0]
    assert benim["cevap"] == CEVAP and benim["cevaplayan"] == "komisyon"

    # Aynı soru girişsiz sorulunca hocanın cevabı kaynak olur
    ikinci = istemci.post("/api/sohbet/sor", json={"soru": SORU}).json()
    assert ikinci["durum"] == "cevaplandi" and ikinci["cevap"] == CEVAP
    assert ikinci["kaynaklar"] == [{"kaynak": "hoca_cevabi", "kaynak_adi": "Komisyonun cevabı", "bolum": SORU}]

    # Kaynak olmaktan çıkarılınca bir daha kullanılmaz
    h.post(f"/api/hoca/sorular/{ilk['id']}/cevap", json={"cevap": CEVAP, "kaynak_olsun": False})
    ucuncu = istemci.post("/api/sohbet/sor", json={"soru": SORU}).json()
    assert ucuncu["durum"] == "hocada"


def test_kutu_isaretlenmezse_cevap_kaynak_olmaz(istemci):
    ilk = istemci.post("/api/sohbet/sor", json={"soru": SORU}).json()
    baskan().post(f"/api/hoca/sorular/{ilk['id']}/cevap", json={"cevap": CEVAP})
    assert istemci.post("/api/sohbet/sor", json={"soru": SORU}).json()["durum"] == "hocada"


def test_girissiz_sorunun_cevabi_soranda_gorunmez(istemci):
    """Girişsiz sorunun cevabı yalnızca kaynak yapılırsa herkese ulaşır; Sorularım'a bağlanmaz."""
    ilk = istemci.post("/api/sohbet/sor", json={"soru": SORU}).json()
    assert ilk["girisli"] is False
    h = baskan()
    assert h.get("/api/hoca/sorular").json()["sorular"][0]["soran"] is None


@pytest.mark.parametrize("istemci_yap", [danisman, buro])
def test_danisman_ve_buro_sorulari_gorur_cevaplayamaz(istemci, istemci_yap):
    ilk = istemci.post("/api/sohbet/sor", json={"soru": SORU}).json()
    c = istemci_yap()
    assert c.get("/api/hoca/sorular").json()["bekleyen"] == 1
    assert c.post(f"/api/hoca/sorular/{ilk['id']}/cevap", json={"cevap": "x"}).status_code == 403


def test_ogrenci_hoca_sorularini_goremez():
    c = istemci_ac(1)
    assert c.get("/api/hoca/sorular").status_code == 403
    assert c.post("/api/hoca/sorular/1/cevap", json={"cevap": "x"}).status_code == 403


def test_hoca_sorular_sekmeleri(istemci):
    istemci.post("/api/sohbet/sor", json={"soru": "Staj kaç iş günü sürüyor?"})
    istemci.post("/api/sohbet/sor", json={"soru": SORU})
    h = baskan()
    assert [s["durum"] for s in h.get("/api/hoca/sorular?durum=hepsi").json()["sorular"]] == ["hocada", "cevaplandi"]
    assert len(h.get("/api/hoca/sorular?durum=cevaplandi").json()["sorular"]) == 1
    assert h.get("/api/hoca/sorular?durum=yok").status_code == 422


def test_kaynak_dosyasi_yoksa_soru_yine_kaydedilir(db, monkeypatch, tmp_path):
    parcalar.ayarlari_guncelle(db)
    db.commit()
    monkeypatch.setattr(yapilandirma(), "sohbet_kaynak_dosyasi", str(tmp_path / "yok.md"))
    kayit = _sor(db, "Staj kaç iş günü sürüyor?")
    assert kayit.durum == "cevaplandi"          # var olan parçalarla cevaplandı
    assert db.scalar(select(func.count()).select_from(SohbetSorusu)) == 1


def test_sahte_cevap_tabloyu_okunur_yazar():
    from app.sohbet.saglayici.sahte import _temiz
    metin = "Giriş **kalın**.\n\n| Ayar | Değer | Durum |\n|---|---|---|\n| Bir stajın süresi | 20 iş günü | Karar |"
    assert _temiz(metin) == "Giriş kalın.\n\n• Bir stajın süresi — Değer: 20 iş günü, Durum: Karar"
