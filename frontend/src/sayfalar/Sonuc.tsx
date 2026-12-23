// Gönderimden sonraki sonuç ekranı: başvurunun durumu, hocaya işaretli giden bilgiler, geri çekme,
// iptal ve tarih değişikliği talebi, sonraki adımlar.
import { useState, type FormEvent } from "react";
import { gunSaat, okunur, tamTarih, tamTarihGun } from "../bicim";
import { OGRENCIDE } from "../durum";
import { useBasvuru } from "../kancalar";
import { belgeAdresi, geriCek, talepAc, type Basvuru } from "../api";
import { ogrenciAdimlari } from "../adimlar";
import { AdimCubugu } from "../bilesenler/AdimCubugu";
import { Dugme, DugmeBag } from "../bilesenler/Dugme";
import { Kart } from "../bilesenler/Kart";
import { OnayPenceresi } from "../bilesenler/OnayPenceresi";
import { Simge } from "../bilesenler/Simge";
import { useTost } from "../bilesenler/Tost";
import { Kutu, Rozet, SayfaBasi, Yukleniyor } from "../ortak";
import { ADRESLER, Bag } from "../yonlendirme";

const DURUM_ACIKLAMASI: Record<string, string> = {
  komisyonda: "Başvurunuz komisyonda. İnceleyip onaylayınca ya da düzeltme isteyince ana sayfanızda görürsünüz.",
  duzeltme_istendi: "Komisyon bir düzeltme istedi. Ana sayfadan neyin düzeltileceğine bakabilirsiniz.",
  onaylandi: "Başvurunuz onaylandı. Listeniz staj bürosuna gönderilecek.",
  buroda: "Başvurunuz onaylandı ve staj bürosuna iletildi. Büro SGK girişini yapınca durumunuz \"Stajda\" olur.",
  stajda: "SGK girişiniz yapıldı. İyi stajlar dileriz.",
  reddedildi: "Başvurunuz reddedildi.",
};

/** Gönderilen başvuruyu komisyon "İncelemeye aldım" diyene kadar geri çekme. */
function GeriCek({ b, koy }: { b: Basvuru; koy: (b: Basvuru) => void }) {
  const [soruyor, setSoruyor] = useState(false);
  const [bekle, setBekle] = useState(false);
  const [hata, setHata] = useState("");
  const tost = useTost();
  if (b.durum !== "komisyonda") return null;
  if (!b.geri_cekilebilir) {
    return (
      <Kutu renk="bilgi" baslik="Komisyon başvurunuzu inceliyor">
        <p>Başvurunuz incelemeye alındı ve kilitlendi; artık geri çekemezsiniz.</p>
      </Kutu>
    );
  }
  async function cek() {
    setHata("");
    setBekle(true);
    try {
      koy(await geriCek(b.id));
      tost("Başvurunuz geri çekildi; düzeltip yeniden gönderebilirsiniz.");
      setSoruyor(false);
    } catch (e) {
      setHata((e as Error).message);
    } finally {
      setBekle(false);
    }
  }
  return (
    <Kart baslik="Başvuruyu geri çek" aciklama="Komisyon incelemeye alana kadar başvurunuzu geri çekip düzeltebilir, sonra yeniden gönderebilirsiniz.">
      {hata && <Kutu renk="hata">{hata}</Kutu>}
      <Dugme tur="ikincil" simge="geri" onClick={() => setSoruyor(true)}>Başvuruyu geri çek</Dugme>
      <OnayPenceresi
        acik={soruyor}
        baslik="Başvurunuz geri çekilsin mi?"
        onayYazisi="Evet, geri çek"
        tehlikeli
        yukleniyor={bekle}
        onOnay={() => void cek()}
        onVazgec={() => setSoruyor(false)}
      >
        <p>Başvurunuz komisyondan alınır ve yeniden düzenleyebilirsiniz. Göndermek için EK-3'ü yeniden onaylamanız gerekebilir.</p>
      </OnayPenceresi>
    </Kart>
  );
}

/** Onaylanmış başvuruda iptal ya da tarih değişikliği talebi; kararı komisyon verir. */
function Talepler({ b, koy }: { b: Basvuru; koy: (b: Basvuru) => void }) {
  const [tur, setTur] = useState<"" | "iptal" | "tarih">("");
  const [sebep, setSebep] = useState("");
  const [yeni, setYeni] = useState("");
  const [hata, setHata] = useState("");
  if (!b.talep_edilebilir && b.talepler.length === 0) return null;

  async function gonder(e: FormEvent) {
    e.preventDefault();
    if (!tur) return;
    setHata("");
    if (!sebep.trim()) {
      setHata("Sebebini yazmanız gerekiyor.");
      return;
    }
    try {
      koy(await talepAc(b.id, { tur, sebep, yeni_baslangic: tur === "tarih" ? yeni || null : null }));
      setTur("");
      setSebep("");
      setYeni("");
    } catch (err) {
      setHata((err as Error).message);
    }
  }

  return (
    <section className="kart" aria-labelledby="talep-baslik">
      <h2 id="talep-baslik">İptal ve tarih değişikliği</h2>
      {b.talepler.length > 0 && (
        <ul className="gecmis">
          {[...b.talepler].reverse().map((t) => (
            <li key={t.id}>
              <strong>{t.tur_metni}</strong>{t.yeni_baslangic && ` (yeni başlangıç ${tamTarih(t.yeni_baslangic)})`}{" "}
              <Rozet renk={t.durum === "kabul" ? "tamam" : t.durum === "ret" ? "hata" : "bilgi"}>{t.durum_metni}</Rozet>
              <div className="ipucu">Sebebiniz: {t.sebep}</div>
              {t.karar_notu && <div className="ipucu">Komisyonun notu: {t.karar_notu}</div>}
            </li>
          ))}
        </ul>
      )}
      {b.talep_edilebilir && (
        tur ? (
          <form className="dikey" onSubmit={gonder}>
            {tur === "tarih" && (
              <label>
                Yeni başlangıç günü
                <input type="date" value={yeni} onChange={(e) => setYeni(e.target.value)} required />
              </label>
            )}
            <label>
              {tur === "iptal" ? "İptal sebebi (zorunlu)" : "Tarih değişikliği sebebi (zorunlu)"}
              <textarea value={sebep} onChange={(e) => setSebep(e.target.value)} maxLength={1000} rows={3} required />
            </label>
            {hata && <Kutu renk="hata">{hata}</Kutu>}
            <div className="dugmeler">
              <button type="submit" className="dugme kucuk">Talebi gönder</button>
              <button type="button" className="ikincil kucuk" onClick={() => { setTur(""); setHata(""); }}>Vazgeç</button>
            </div>
          </form>
        ) : (
          <>
            <p>Stajınızı iptal etmeniz ya da tarihini değiştirmeniz gerekirse sebebini yazarak komisyondan isteyin.</p>
            <div className="dugmeler">
              <button type="button" className="ikincil kucuk" onClick={() => setTur("iptal")}>İptal iste</button>
              <button type="button" className="ikincil kucuk" onClick={() => setTur("tarih")}>Tarih değişikliği iste</button>
            </div>
          </>
        )
      )}
    </section>
  );
}

export function Sonuc() {
  const { basvuru, yukleniyor, hata, koy } = useBasvuru();
  if (yukleniyor) return <Yukleniyor />;
  if (hata) return <Kutu renk="hata" baslik="Başvurunuz yüklenemedi">{hata}</Kutu>;
  if (!basvuru || OGRENCIDE.has(basvuru.durum) && basvuru.durum !== "duzeltme_istendi") {
    return (
      <>
        <SayfaBasi baslik="Başvurunuzu henüz göndermediniz" ust="Adım 5 / 7" />
        <Kutu renk="bilgi" sag={<Bag className="dugme" href={basvuru ? ADRESLER.ek3 : ADRESLER.gunler}>{basvuru ? "EK-3'e git" : "Yeni başvuru"}</Bag>}>
          <p>Belgelerinizi yükleyip EK-3'ü onayladıktan sonra başvurunuzu gönderebilirsiniz.</p>
        </Kutu>
        {basvuru && <Kart etiket="Başvuru adımları"><AdimCubugu adimlar={ogrenciAdimlari(basvuru)} /></Kart>}
      </>
    );
  }

  const b = basvuru;
  const etiket = (belge: string, alan: string) => {
    const x = b.belgeler[belge as "EK-1" | "EK-2"];
    return x?.alanlar?.[alan]?.etiket ?? x?.isaretler?.[alan]?.etiket ?? alan;
  };
  return (
    <>
      <SayfaBasi baslik="Başvurunuzun durumu" ust="Başvurum" sag={<Rozet renk={b.durum === "reddedildi" ? "hata" : b.durum === "komisyonda" ? "bilgi" : "tamam"}>{b.durum_metni}</Rozet>} />
      <section className={`siradaki${b.durum === "reddedildi" ? " hata" : ""}`} aria-labelledby="sonuc-baslik">
        <span className="siradaki-karo" aria-hidden="true">
          <Simge ad={b.durum === "reddedildi" ? "hata" : b.durum === "komisyonda" ? "saat" : "tamam"} boyut={26} />
        </span>
        <div className="siradaki-govde">
          <h2 id="sonuc-baslik">{b.durum === "komisyonda" ? "Başvurunuz gönderildi" : `Başvurunuz: ${b.durum_metni}`}</h2>
          <p>
            {b.gonderim_zamani && `${gunSaat(b.gonderim_zamani)} tarihinde gönderdiniz. `}
            {DURUM_ACIKLAMASI[b.durum] ?? ""}
          </p>
        </div>
        <div className="siradaki-sag">
          <DugmeBag tur="ikincil" href={ADRESLER.anaSayfa} simge="ana">Ana sayfaya dön</DugmeBag>
        </div>
      </section>
      <Kart etiket="Başvuru adımları"><AdimCubugu adimlar={ogrenciAdimlari(b)} /></Kart>

      <GeriCek b={b} koy={koy} />
      <Talepler b={b} koy={koy} />

      {b.imzali_ek1 && (
        <Kutu renk="tamam" baslik="Komisyonun imzaladığı EK-1 hazır"
          sag={<a className="dugme ikincil" href={belgeAdresi(b.imzali_ek1.id)} target="_blank" rel="noopener">İmzalı EK-1'i aç</a>}>
          <p>Formunuzu işyerine verebilirsiniz.</p>
        </Kutu>
      )}

      {b.hoca_notu && (
        <Kutu renk={b.durum === "reddedildi" ? "hata" : "uyari"}
          baslik={b.durum === "reddedildi" ? "Komisyonun ret gerekçesi" : "Komisyonun düzeltme isteği"}>
          <p>{b.hoca_notu}</p>
        </Kutu>
      )}

      {b.hocaya_isaretli && (
        <Kutu renk="uyari" baslik="Başvurunuz komisyona işaretli gitti">
          {b.duzeltilen_bilgiler.length > 0 ? (
            <>
              <p>Düzelttiğiniz bilgiler, okunan hâlleriyle birlikte komisyona gösterilir:</p>
              <ul>
                {b.duzeltilen_bilgiler.map((d) => (
                  <li key={`${d.belge}-${d.alan}`}>
                    {etiket(d.belge, d.alan)}: okunan "{d.okunan ? okunur(d.alan, d.okunan) : "boş"}", sizin yazdığınız "{d.duzeltilen ? okunur(d.alan, d.duzeltilen) : "boş"}"
                  </li>
                ))}
              </ul>
            </>
          ) : (
            <p>Başvurunuzda komisyonun ayrıca bakması gereken maddeler var.</p>
          )}
        </Kutu>
      )}

      <section className="kart" aria-labelledby="ozet-baslik">
        <h2 id="ozet-baslik">Staj bilgileri</h2>
        <dl className="ozet">
          <div><dt>Tür</dt><dd>Yaz stajı, {b.kacinci_staj}. staj</dd></div>
          <div><dt>Başlama ve bitiş</dt><dd>{tamTarih(b.baslangic)} – {tamTarih(b.bitis)}</dd></div>
          {b.son_teslim && <div><dt>Defter ve vlog için son gün</dt><dd>{tamTarihGun(b.son_teslim)}</dd></div>}
        </dl>
      </section>
    </>
  );
}
