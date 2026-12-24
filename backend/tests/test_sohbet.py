"""Soru-cevap (app.sohbet, app.sohbet_api; hoca_kararlari 10. bölüm).

- Kaynak: docs/güncel_ayarlar.md (baştaki not, 12, 15, 16, 19. bölümler ve kalkan eski kurallar hariç),
  yüklenen belgeler, açık duyurular, komisyonun onayladığı cevaplar.
- 15 soruluk deneme seti (10 kaynakta var, 3 kaynakta yok, 2 alakasız): sahte sağlayıcıyla uydurma cevap
  çıkmıyor, staj soruları doğru bölümden ve beklenen değerle cevaplanıyor, kaynakta olmayanlar komisyona
  düşüyor, alakasızlar reddediliyor.
- Kod kapıları: model emin değilse, kaynak göstermezse, verilmeyen bir parçayı gösterirse ya da hata verirse
  cevap gösterilmez, soru komisyona düşer, kaybolmaz.
- Benzer soru: onaylı cevabı olan aynı soru gelince model "aynı" derse onaylı cevap gösterilir.
- Komisyon onaylar ya da değiştirir: cevap kaynağa ve herkese açık listeye girer, soran öğrenciye bildirim gider.
- Öğrenci "Komisyona ilet" diyebilir; komisyona bildirim gider.
- CSV/Excel içe aktarma ve kaynak belge yükleme.
- Yetki: komisyon (başkan ve üye) cevaplar; danışman, büro ve öğrenci komisyon ekranını göremez.
"""

from pathlib import Path

import pytest
from sqlalchemy import func, select

import io

from app.modeller import Bildirim, IslemKaydi, KaynakBelge, KaynakParcasi, SohbetSorusu
from app.sohbet import arama, cevapla, ice_aktarma, kaynak_belge, parcalar, sinir
from app.sohbet.deneme import degerlendir, deneme_seti
from app.sohbet.metin import deger_geciyor, kapsama, terimler
from app.sohbet.saglayici import BenzerKarari, ModelCevabi, ParcaGirdisi, SohbetServisHatasi
from app.sohbet.saglayici.sahte import SahteCevaplayici
from app.yapilandirma import yapilandirma
from tests.test_basvuru import _hazirlik, istemci_ac  # noqa: F401
from tests.test_hoca import baskan, buro, danisman, uye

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

    def __init__(self, karar="cevap", cevap="Bir cevap.", nolar=(1,), hata: Exception | None = None, ayni=0):
        self.karar, self.cevap, self.nolar, self.hata, self.ayni = karar, cevap, list(nolar), hata, ayni
        self.cagrildi = 0
        self.benzer_cagrildi = 0

    def benzer(self, soru, adaylar):
        self.benzer_cagrildi += 1
        return BenzerKarari(self.ayni, self.saglayici, self.model)

    def cevapla(self, soru: str, girdiler: list[ParcaGirdisi]) -> ModelCevabi:
        self.cagrildi += 1
        if self.hata:
            raise self.hata
        return ModelCevabi(self.karar, self.cevap, self.nolar, self.saglayici, self.model)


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


def _sor(db, soru, saglayici=None, soran=None):
    kayit = cevapla.sor(db, soru, soran, saglayici or SahteCevaplayici())
    db.commit()
    return kayit


def test_deneme_seti_10_var_3_yok_2_alakasiz_uydurma_yok(db):
    assert len(SET) == 15
    assert [sum(s["beklenen"] == b for s in SET) for b in ("cevap", "komisyona", "alakasiz")] == [10, 3, 2]
    sonuclar = []
    for beklenti in SET:
        kayit = _sor(db, beklenti["soru"])
        bolumler = [k["bolum"] for k in kayit.kaynaklar] if kayit.durum == "yz_cevabi" else []
        sonuc = degerlendir(beklenti, kayit.durum, kayit.cevap, bolumler)
        sonuclar.append((beklenti["no"], sonuc["sonuc"], sonuc["deger_gecti"], kayit.neden))
    assert [s for s in sonuclar if s[1] == "uydurma"] == []
    assert [s for s in sonuclar if s[1] != SET[s[0] - 1]["beklenen"]] == []
    assert [s for s in sonuclar if s[2] is False] == []


def test_arama_staj_sorularinda_dogru_bolumu_bulur(db):
    esik = yapilandirma().sohbet_arama_esigi
    parcalar.ayarlari_guncelle(db)
    for beklenti in SET:
        if beklenti["beklenen"] == "cevap":
            bulunan = arama.ara(db, beklenti["soru"], esik, 4)
            assert any(b.parca.bolum in beklenti["beklenen_bolumler"] for b in bulunan), beklenti["soru"]
    # Alakasız sorularda kaynakta örtüşen parça yok; yine de model stajla ilgisini söylesin diye sorulur
    assert arama.ara(db, "Yarın Balıkesir'de hava nasıl olacak?", esik, 4) == []


def test_esik_staj_sorularini_ayirir(db):
    """Eşiğin neden 0,5 olduğu: kaynakta cevabı olan sorularda en iyi parçanın kapsaması en az 0,6."""
    parcalar.ayarlari_guncelle(db)
    en_iyi = {}
    for beklenti in SET:
        adaylar = arama.adaylar(db, terimler(beklenti["soru"]))
        en_iyi[beklenti["no"]] = max((b.kapsama for b in adaylar), default=0.0)
    assert min(en_iyi[n] for n in range(1, 11)) >= 0.6
    assert en_iyi[11] <= 0.4


# --- kod kapıları --------------------------------------------------------------------


def test_parca_yoksa_da_model_alakasizligi_soyler(db):
    s = Sabit(karar="alakasiz", cevap="", nolar=())
    kayit = _sor(db, "Yarın Balıkesir'de hava nasıl olacak?", s)
    assert s.cagrildi == 1 and kayit.durum == "alakasiz" and kayit.neden == "alakasiz" and kayit.cevap is None


def test_parca_yokken_verilen_cevap_gosterilmez(db):
    kayit = _sor(db, "Yarın Balıkesir'de hava nasıl olacak?", Sabit())
    assert kayit.durum == "komisyonda" and kayit.neden == "gecersiz_kaynak"


@pytest.mark.parametrize("saglayici, neden", [
    (Sabit(karar="emin_degil", cevap=""), "emin_degil"),
    (Sabit(karar="cevap", cevap="   "), "emin_degil"),
    (Sabit(nolar=()), "gecersiz_kaynak"),
    (Sabit(nolar=(9,)), "gecersiz_kaynak"),              # verilmeyen parça
    (Sabit(nolar=(1, 0)), "gecersiz_kaynak"),
    (Sabit(hata=SohbetServisHatasi("Gemini 429 döndü")), "servis_hatasi"),
    (Sabit(hata=ValueError("bozuk")), "servis_hatasi"),
])
def test_kod_kapilari_cevabi_gostermez_soru_komisyona_duser(db, saglayici, neden):
    kayit = _sor(db, "2027 yaz stajı başvurusu ne zaman?", saglayici)
    assert saglayici.cagrildi == 1
    assert kayit.durum == "komisyonda" and kayit.neden == neden and kayit.cevap is None
    assert db.scalar(select(func.count()).select_from(SohbetSorusu)) == 1     # soru kaybolmadı
    # Komisyonun iki üyesine de bildirim yazıldı
    assert db.scalar(select(func.count()).select_from(Bildirim).where(Bildirim.tur == "soru_komisyona")) == 2


def test_gecerli_cevap_yapay_zeka_cevabi_olur_komisyona_bildirilir(db):
    kayit = _sor(db, "2027 yaz stajı başvurusu ne zaman?", Sabit(cevap="1 Haziran - 15 Temmuz.", nolar=(1, 1)))
    assert kayit.durum == "yz_cevabi" and kayit.cevap == "1 Haziran - 15 Temmuz."
    assert [k["bolum"] for k in kayit.kaynaklar] == ["3. Başvuru zamanı"]
    assert kayit.kaynaklar[0]["kaynak_adi"] == "Bölüm staj kuralları"
    mesajlar = list(db.scalars(select(Bildirim).where(Bildirim.tur == "soru_komisyona")))
    assert len(mesajlar) == 2 and "1 Haziran - 15 Temmuz." in mesajlar[0].metin
    assert "Yapay zekâ kaynaklardan bir cevap verdi" in mesajlar[0].metin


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


def test_saglayici_okuyucu_ayarindan_secilir(monkeypatch):
    from app.sohbet.saglayici import cevaplayici_olustur
    from app.sohbet.saglayici.gemini import GeminiCevaplayici
    from app.sohbet.saglayici.mesajli import MesajliCevaplayici

    ayar = yapilandirma().model_copy(update={"okuma_saglayici": "sahte"})
    assert isinstance(cevaplayici_olustur(ayar), SahteCevaplayici)
    ayar = ayar.model_copy(update={"okuma_saglayici": "gemini", "okuma_modeli": "m"})
    ayar.staj_gemini_key = type(ayar.staj_gemini_key)("deneme-anahtari")
    assert isinstance(cevaplayici_olustur(ayar), GeminiCevaplayici)
    ayar = ayar.model_copy(update={"okuma_saglayici": "openrouter"})
    ayar.staj_openrouter_key = type(ayar.staj_openrouter_key)("deneme-anahtari")
    c = cevaplayici_olustur(ayar)
    assert isinstance(c, MesajliCevaplayici) and c.saglayici == "openrouter" and c.model == "m"
    assert "deneme-anahtari" not in repr(c)


def test_mesajli_saglayici_istek_ve_cevap():
    """Anthropic biçimi: tek araç çağrısı; cevap aracın girdisinden okunur. İnternete çıkılmaz."""
    import httpx

    from app.okuma.anthropic import AnthropicOkuyucu
    from app.sohbet.saglayici.mesajli import MesajliCevaplayici

    giden = {}

    def isle(istek: httpx.Request) -> httpx.Response:
        import json
        giden["govde"] = json.loads(istek.content)
        return httpx.Response(200, json={"content": [{"type": "tool_use", "name": "kaydet", "input": {
            "karar": "cevap", "cevap": "20 iş günüdür.", "kaynak_nolari": [1]}}],
            "usage": {"input_tokens": 10, "output_tokens": 3}})

    c = MesajliCevaplayici(AnthropicOkuyucu("a", "m"), httpx.Client(transport=httpx.MockTransport(isle)))
    cevap = c.cevapla("Staj kaç gün?", [ParcaGirdisi(1, "ayarlar", "2. Süre", "Staj 20 iş günüdür.")])
    assert cevap.karar == "cevap" and cevap.kaynak_nolari == [1] and cevap.giris_token == 10
    assert "Staj kaç gün?" in giden["govde"]["messages"][0]["content"][0]["text"]
    assert giden["govde"]["tools"][0]["input_schema"]["required"] == ["karar", "cevap", "kaynak_nolari"]


# --- benzer soru ---------------------------------------------------------------------

SORU = "Staj yerinde yemek ücreti verilir mi?"
CEVAP = "Yemek ücreti işyerinin kararıdır; komisyonun bir kuralı yoktur."


def _onayli(db, soru=SORU, cevap=CEVAP):
    kayit = SohbetSorusu(soru=soru, durum="komisyon_cevapladi", kaynaklar=[], hoca_cevabi=cevap, kaynak_olsun=True)
    db.add(kayit)
    db.flush()
    parcalar.hoca_cevabini_guncelle(db, kayit)
    db.commit()
    return kayit


def test_benzer_soru_model_ayni_derse_onayli_cevap(db):
    onayli = _onayli(db)
    s = Sabit(ayni=1)
    kayit = _sor(db, "Stajda yemek ücreti veriliyor mu?", s)
    assert s.benzer_cagrildi == 1 and s.cagrildi == 0
    assert kayit.durum == "onayli" and kayit.onayli_soru_id == onayli.id and kayit.cevap == CEVAP
    assert db.scalar(select(func.count()).select_from(Bildirim)) == 0      # komisyona gitmez


def test_benzer_soru_model_farkli_derse_kaynaklardan_cevaplanir(db):
    _onayli(db)
    s = Sabit(ayni=0, karar="emin_degil", cevap="", nolar=())
    kayit = _sor(db, "Stajda yemek ücreti veriliyor mu?", s)
    assert s.benzer_cagrildi == 1 and s.cagrildi == 1 and kayit.durum == "komisyonda"


def test_benzer_soru_yoksa_modele_sorulmaz(db):
    _onayli(db)
    s = Sabit()
    _sor(db, "2027 yaz stajı başvurusu ne zaman?", s)
    assert s.benzer_cagrildi == 0


def test_listeden_kaldirilan_onayli_cevap_kullanilmaz(db):
    onayli = _onayli(db)
    onayli.kaynak_olsun = False
    parcalar.hoca_cevabini_guncelle(db, onayli)
    db.commit()
    s = Sabit(ayni=1, karar="emin_degil", cevap="", nolar=())
    assert _sor(db, SORU, s).durum == "komisyonda" and s.benzer_cagrildi == 0


def test_sahte_benzer_karari():
    from app.sohbet.saglayici import BenzerGirdisi
    c = SahteCevaplayici()
    adaylar = [BenzerGirdisi(1, "Cumartesi günleri stajdan sayılır mı?", "x"), BenzerGirdisi(2, SORU, CEVAP)]
    assert c.benzer("Stajda yemek ücreti verilir mi?", adaylar).ayni_soru_no == 2
    assert c.benzer("Stajda yol ücreti verilir mi?", adaylar).ayni_soru_no == 0


# --- API -----------------------------------------------------------------------------


def test_girissiz_soru_yapay_zeka_cevabi_notuyla(istemci):
    cevap = istemci.post("/api/sohbet/sor", json={"soru": "Staj kaç iş günü sürüyor?"}).json()
    assert cevap["durum"] == "yz_cevabi" and cevap["girisli"] is False
    assert cevap["mesaj"] == "Yapay zekâ cevabı, komisyon değiştirebilir veya onaylayabilir."
    assert cevap["cevaplayan"] == "yapay_zeka" and cevap["iletilebilir"] is False     # girişsiz iletemez
    assert cevap["kaynaklar"][0]["bolum"] == "2. Süre ve gün sayımı"
    assert deger_geciyor(cevap["cevap"], "20 iş günü")


def test_alakasiz_soru_reddedilir(istemci):
    cevap = istemci.post("/api/sohbet/sor", json={"soru": "Python'da bir listeyi nasıl sıralarım?"}).json()
    assert cevap["durum"] == "alakasiz" and cevap["mesaj"].startswith("Bu bölüm yalnızca staj sorularını")
    assert cevap["cevap"] is None and cevap["kaynaklar"] == [] and cevap["iletilebilir"] is False


def test_kaynakta_olmayan_soru_komisyona_duser(istemci):
    cevap = istemci.post("/api/sohbet/sor", json={"soru": "Stajımı iki ayrı işyerinde bölebilir miyim?"}).json()
    assert cevap["durum"] == "komisyonda" and cevap["mesaj"].startswith("Sorunuz komisyona iletildi.")
    assert cevap["cevap"] is None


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


# --- uçtan uca akış: soru, komisyon, ikinci öğrenci --------------------------------------


def test_komisyon_cevabi_onaylaninca_ikinci_ogrenciye_onayli_cevap(istemci, db):
    ogrenci = istemci_ac(1)
    ilk = ogrenci.post("/api/sohbet/sor", json={"soru": SORU}).json()
    assert ilk["durum"] == "komisyonda"

    h = baskan()
    liste = h.get("/api/hoca/sorular").json()
    assert liste["bekleyen"] == 1 and liste["sorular"][0]["soran"] == "Deniz Uydurma"
    assert liste["sorular"][0]["neden"] == "emin_degil"
    cevap = h.post(f"/api/hoca/sorular/{ilk['id']}/cevap", json={"cevap": CEVAP})
    assert cevap.status_code == 200 and cevap.json()["durum"] == "komisyon_cevapladi" and cevap.json()["listede"]
    assert db.scalar(select(IslemKaydi).where(IslemKaydi.islem == "soru_cevaplandi")) is not None

    # Soran öğrenciye bildirim yazıldı ve Sorularım'da cevabı görür
    mesaj = db.scalar(select(Bildirim).where(Bildirim.tur == "soru_cevaplandi"))
    assert mesaj.konu == "Sorunuz komisyon tarafından cevaplandı" and CEVAP in mesaj.metin
    benim = ogrenci.get("/api/sohbet/sorularim").json()[0]
    assert benim["cevap"] == CEVAP and benim["cevaplayan"] == "komisyon"

    # Herkese açık listede görünür
    sss = istemci.get("/api/sohbet/sss").json()
    assert [(s["soru"], s["cevap"]) for s in sss] == [(SORU, CEVAP)]
    assert [s["soru"] for s in istemci.get("/api/sohbet/sss?ara=yemek").json()] == [SORU]
    assert istemci.get("/api/sohbet/sss?ara=sicil").json() == []

    # İkinci öğrenci benzer soruyu sorunca onaylı cevap gelir (sahte model "aynı" der)
    ikinci = istemci_ac(2).post("/api/sohbet/sor", json={"soru": "Stajda yemek ücreti verilir mi?"}).json()
    assert ikinci["durum"] == "onayli" and ikinci["cevap"] == CEVAP and ikinci["cevaplayan"] == "komisyon"
    assert ikinci["durum_metni"] == "Komisyonun onaylı cevabı"

    # Komisyon cevabı düzeltirse ikinci öğrenci güncel cevabı görür, soran yeniden bildirim alır
    h.post(f"/api/hoca/sorular/{ilk['id']}/cevap", json={"cevap": CEVAP + " Sözleşmenize bakınız."})
    assert istemci_ac(2).get("/api/sohbet/sorularim").json()[0]["cevap"].endswith("Sözleşmenize bakınız.")
    assert db.scalar(select(func.count()).select_from(Bildirim).where(Bildirim.tur == "soru_cevaplandi")) == 2

    # Listeden kaldırılınca herkese açık listede ve benzer aramada yok
    assert h.post(f"/api/hoca/sorular/{ilk['id']}/kaldir").json()["listede"] is False
    assert istemci.get("/api/sohbet/sss").json() == []
    assert istemci.post("/api/sohbet/sor", json={"soru": SORU}).json()["durum"] == "komisyonda"


def test_yapay_zeka_cevabi_komisyonca_aynen_onaylanir(istemci, db):
    ogrenci = istemci_ac(1)
    ilk = ogrenci.post("/api/sohbet/sor", json={"soru": "Staj kaç iş günü sürüyor?"}).json()
    h = uye()
    bekleyen = h.get("/api/hoca/sorular").json()["sorular"]
    assert [s["durum"] for s in bekleyen] == ["yz_cevabi"] and bekleyen[0]["yz_cevabi"] == ilk["cevap"]
    sonuc = h.post(f"/api/hoca/sorular/{ilk['id']}/cevap", json={"cevap": ilk["cevap"]}).json()
    assert sonuc["durum"] == "komisyon_cevapladi"
    kayit = db.scalar(select(IslemKaydi).where(IslemKaydi.islem == "soru_cevaplandi"))
    assert kayit.ayrinti["yz_cevabi_onaylandi"] is True


def test_ogrenci_cevabi_komisyona_iletir(istemci, db):
    ogrenci = istemci_ac(1)
    ilk = ogrenci.post("/api/sohbet/sor", json={"soru": "Staj kaç iş günü sürüyor?"}).json()
    assert ilk["iletilebilir"] is True
    sonuc = ogrenci.post(f"/api/sohbet/sorular/{ilk['id']}/ilet").json()
    assert sonuc["durum"] == "komisyonda" and sonuc["iletildi"] is True and sonuc["cevap"] is None
    assert ogrenci.post(f"/api/sohbet/sorular/{ilk['id']}/ilet").status_code == 409
    assert istemci_ac(2).post(f"/api/sohbet/sorular/{ilk['id']}/ilet").status_code == 404
    iletildi = [b for b in db.scalars(select(Bildirim).where(Bildirim.tur == "soru_komisyona"))
                if "tatmin olmadı" in b.metin]
    assert len(iletildi) == 2
    bekleyen = baskan().get("/api/hoca/sorular").json()["sorular"][0]
    assert bekleyen["neden"] == "ogrenci_iletti"


def test_komisyon_alakasiz_isaretler(istemci):
    ilk = istemci.post("/api/sohbet/sor", json={"soru": SORU}).json()
    h = baskan()
    assert h.post(f"/api/hoca/sorular/{ilk['id']}/alakasiz").json()["durum"] == "alakasiz"
    assert h.get("/api/hoca/sorular").json()["bekleyen"] == 0
    assert len(h.get("/api/hoca/sorular?durum=alakasiz").json()["sorular"]) == 1


def test_girissiz_sorunun_soranı_yok(istemci):
    ilk = istemci.post("/api/sohbet/sor", json={"soru": SORU}).json()
    assert ilk["girisli"] is False
    h = baskan()
    assert h.get("/api/hoca/sorular").json()["sorular"][0]["soran"] is None
    h.post(f"/api/hoca/sorular/{ilk['id']}/cevap", json={"cevap": CEVAP})


@pytest.mark.parametrize("istemci_yap", [danisman, buro, lambda: istemci_ac(1)])
def test_komisyon_disindakiler_soru_ekranini_goremez(istemci, istemci_yap):
    ilk = istemci.post("/api/sohbet/sor", json={"soru": SORU}).json()
    c = istemci_yap()
    assert c.get("/api/hoca/sorular").status_code == 403
    assert c.post(f"/api/hoca/sorular/{ilk['id']}/cevap", json={"cevap": "x"}).status_code == 403
    assert c.get("/api/hoca/kaynaklar").status_code == 403


def test_hoca_sorular_sekmeleri(istemci):
    istemci.post("/api/sohbet/sor", json={"soru": "Staj kaç iş günü sürüyor?"})
    istemci.post("/api/sohbet/sor", json={"soru": SORU})
    istemci.post("/api/sohbet/sor", json={"soru": "Yarın hava nasıl olacak?"})
    h = baskan()
    tum = h.get("/api/hoca/sorular?durum=hepsi").json()
    assert [s["durum"] for s in tum["sorular"]] == ["alakasiz", "komisyonda", "yz_cevabi"]
    assert tum["sayilar"] == {"bekleyen": 2, "cevaplanan": 0, "alakasiz": 1, "hepsi": 3}
    assert h.get("/api/hoca/sorular?durum=yok").status_code == 422


def test_kaynak_dosyasi_yoksa_soru_yine_kaydedilir(db, monkeypatch, tmp_path):
    parcalar.ayarlari_guncelle(db)
    db.commit()
    monkeypatch.setattr(yapilandirma(), "sohbet_kaynak_dosyasi", str(tmp_path / "yok.md"))
    kayit = _sor(db, "Staj kaç iş günü sürüyor?")
    assert kayit.durum == "yz_cevabi"          # var olan parçalarla cevaplandı
    assert db.scalar(select(func.count()).select_from(SohbetSorusu)) == 1


def test_sahte_cevap_tabloyu_okunur_yazar():
    from app.sohbet.saglayici.sahte import _temiz
    metin = "Giriş **kalın**.\n\n| Ayar | Değer | Durum |\n|---|---|---|\n| Bir stajın süresi | 20 iş günü | Karar |"
    assert _temiz(metin) == "Giriş kalın.\n\n• Bir stajın süresi — Değer: 20 iş günü, Durum: Karar"


# --- içe aktarma ---------------------------------------------------------------------


def test_sablon_csv_excelde_acilir():
    h = baskan()
    yanit = h.get("/api/hoca/sorular/sablon.csv")
    assert yanit.status_code == 200 and yanit.content.startswith(b"\xef\xbb\xbf")
    assert yanit.content.decode("utf-8-sig").splitlines()[0] == "Soru;Cevap"


def test_csv_ice_aktarma(istemci, db):
    icerik = ("Cevap;Soru\n"
              "İşyerinin onayıyla olur.;Stajda izin kullanabilir miyim?\n"
              ";Cevapsız soru?\n"
              "Tekrar;Stajda izin kullanabilir miyim?\n").encode("utf-8")
    h = baskan()
    sonuc = h.post("/api/hoca/sorular/ice-aktar", files={"dosya": ("gecmis.csv", icerik, "text/csv")}).json()
    assert sonuc["eklenen"] == 1 and sonuc["atlanan"] == 2 and len(sonuc["notlar"]) == 2
    s = db.scalar(select(SohbetSorusu).where(SohbetSorusu.ice_aktarildi.is_(True)))
    assert s.hoca_cevabi == "İşyerinin onayıyla olur." and s.durum == "komisyon_cevapladi"
    assert [x["soru"] for x in istemci.get("/api/sohbet/sss").json()] == ["Stajda izin kullanabilir miyim?"]
    # Aynı soruyu soran öğrenci onaylı cevabı görür
    assert istemci.post("/api/sohbet/sor", json={"soru": "Stajda izin kullanabilir miyim?"}).json()["durum"] == "onayli"
    # İkinci kez yüklenince eklenmez
    assert h.post("/api/hoca/sorular/ice-aktar", files={"dosya": ("g.csv", icerik, "text/csv")}).json()["eklenen"] == 0


def test_excel_ice_aktarma_ve_hatali_dosya():
    from openpyxl import Workbook
    kitap = Workbook()
    kitap.active.append(["Soru", "Cevap"])
    kitap.active.append(["Vlog zorunlu mu?", "Panelde açıksa zorunludur."])
    tampon = io.BytesIO()
    kitap.save(tampon)
    h = baskan()
    sonuc = h.post("/api/hoca/sorular/ice-aktar", files={"dosya": ("g.xlsx", tampon.getvalue(), "application/x")})
    assert sonuc.json()["eklenen"] == 1
    assert h.post("/api/hoca/sorular/ice-aktar", files={"dosya": ("g.pdf", b"%PDF", "application/pdf")}).status_code == 422
    assert h.post("/api/hoca/sorular/ice-aktar", files={"dosya": ("g.xlsx", b"bozuk", "application/x")}).status_code == 422


def test_ice_aktarma_basliksiz_ve_virgullu():
    satirlar = ice_aktarma.satirlari_oku("a.csv", "Soru bir?,Cevap bir.\nSoru iki?,\"Cevap, iki.\"\n".encode())
    assert satirlar == [("Soru bir?", "Cevap bir."), ("Soru iki?", "Cevap, iki.")]


# --- kaynak belgeler -----------------------------------------------------------------

YONERGE = ("## Madde 5. Staj süresi\n\nZorunlu staj en az yirmi iş günüdür. Staj, işyerinin çalışma günlerinde "
           "yapılır.\n\n## Madde 9. Staj yerinin değiştirilmesi\n\nStaj yeri, staj başladıktan sonra ancak "
           "komisyonun yazılı onayıyla değiştirilebilir. Öğrenci değişiklik isteğini gerekçesiyle komisyona "
           "dilekçeyle bildirir.\n")


def test_kaynak_belge_yuklenir_parcalanir_ve_cevapta_kullanilir(istemci, db, tmp_path, monkeypatch):
    monkeypatch.setattr(yapilandirma(), "veri_klasoru", str(tmp_path))
    h = baskan()
    yanit = h.post("/api/hoca/kaynaklar", data={"ad": "Staj yönergesi"},
                   files={"dosya": ("yonerge.md", YONERGE.encode(), "text/markdown")})
    assert yanit.status_code == 200, yanit.text
    belge = yanit.json()
    assert belge["ad"] == "Staj yönergesi" and belge["parca"] == 2
    bolumler = [p.bolum for p in db.scalars(select(KaynakParcasi).where(KaynakParcasi.kaynak == "belge"))]
    assert bolumler == ["Staj yönergesi, Madde 5. Staj süresi", "Staj yönergesi, Madde 9. Staj yerinin değiştirilmesi"]
    assert list((tmp_path / "kaynak_belgeler").iterdir())

    cevap = istemci.post("/api/sohbet/sor", json={"soru": "Staj yerinin değiştirilmesi için ne yapmalıyım?"}).json()
    assert cevap["durum"] == "yz_cevabi" and "komisyonun yazılı onayıyla" in cevap["cevap"]
    assert cevap["kaynaklar"][0] == {"kaynak": "belge", "kaynak_adi": "Yüklenen belge",
                                     "bolum": "Staj yönergesi, Madde 9. Staj yerinin değiştirilmesi"}

    assert [b["id"] for b in h.get("/api/hoca/kaynaklar").json()] == [belge["id"]]
    assert h.delete(f"/api/hoca/kaynaklar/{belge['id']}").status_code == 200
    assert db.scalar(select(func.count()).select_from(KaynakParcasi).where(KaynakParcasi.kaynak == "belge")) == 0
    assert db.scalar(select(func.count()).select_from(KaynakBelge)) == 0
    assert not list((tmp_path / "kaynak_belgeler").iterdir())


def test_kaynak_belge_turleri_ve_bos_belge(tmp_path, monkeypatch):
    monkeypatch.setattr(yapilandirma(), "veri_klasoru", str(tmp_path))
    h = baskan()
    assert h.post("/api/hoca/kaynaklar", files={"dosya": ("a.exe", b"x", "application/x")}).status_code == 422
    assert h.post("/api/hoca/kaynaklar", files={"dosya": ("a.txt", b"kisa", "text/plain")}).status_code == 422
    import docx
    d = docx.Document()
    d.add_heading("Staj komisyonu", level=1)
    d.add_paragraph("Komisyon iki üyeden oluşur. " * 20)
    tampon = io.BytesIO()
    d.save(tampon)
    metin = kaynak_belge.metin_cikar(tampon.getvalue(), kaynak_belge.DOCX)
    assert metin.startswith("## Staj komisyonu")
    yanit = h.post("/api/hoca/kaynaklar", files={"dosya": ("el_kitabi.docx", tampon.getvalue(), "application/x")})
    assert yanit.json()["ad"] == "el_kitabi" and yanit.json()["parca"] == 1
