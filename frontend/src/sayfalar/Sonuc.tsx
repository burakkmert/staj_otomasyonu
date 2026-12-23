// Gönderimden sonraki sonuç ekranı: başvurunun durumu, hocaya işaretli giden bilgiler, geri çekme,
// iptal ve tarih değişikliği talebi, sonraki adımlar.
import { useState, type FormEvent } from "react";
import { gunSaat, okunur, tamTarih, tamTarihGun } from "../bicim";
import { OGRENCIDE } from "../durum";
import { useBasvuru } from "../kancalar";
import { belgeAdresi, geriCek, talepAc, type Basvuru } from "../api";
import { Kutu, Rozet, SayfaBasi, Yukleniyor } from "../ortak";
import { ADRESLER, Bag } from "../yonlendirme";

const DURUM_ACIKLAMASI: Record<string, string> = {
  komisyonda: "Başvurun hocanda. İnceleyip onaylayınca ya da düzeltme isteyince ana sayfanda görürsün.",
  duzeltme_istendi: "Hocan bir düzeltme istedi. Ana sayfadan neyin düzeltileceğine bakabilirsin.",
  onaylandi: "Başvurun onaylandı. Listen staj bürosuna gönderilecek.",
  buroda: "Başvurun onaylandı ve staj bürosuna iletildi. Büro SGK girişini yapınca durumun \"Stajda\" olur.",
  stajda: "SGK girişin yapıldı. İyi stajlar!",
  reddedildi: "Başvurun reddedildi.",
};

/** Gönderilen başvuruyu komisyon "İncelemeye aldım" diyene kadar geri çekme. */
function GeriCek({ b, koy }: { b: Basvuru; koy: (b: Basvuru) => void }) {
  const [soruyor, setSoruyor] = useState(false);
  const [hata, setHata] = useState("");
  if (b.durum !== "komisyonda") return null;
  if (!b.geri_cekilebilir) {
    return (
      <Kutu renk="bilgi" baslik="Komisyon başvurunu inceliyor">
        <p>Başvurun incelemeye alındı ve kilitlendi; artık geri çekemezsin.</p>
      </Kutu>
    );
  }
  async function cek() {
    setHata("");
    try {
      koy(await geriCek(b.id));
    } catch (e) {
      setHata((e as Error).message);
    }
  }
  return (
    <section className="kart" aria-labelledby="geri-cek-baslik">
      <h2 id="geri-cek-baslik">Başvuruyu geri çek</h2>
      <p>Komisyon incelemeye alana kadar başvurunu geri çekip düzeltebilir, sonra yeniden gönderebilirsin.</p>
      {hata && <Kutu renk="hata">{hata}</Kutu>}
      {soruyor ? (
        <div className="dugmeler">
          <button type="button" className="dugme kucuk" onClick={() => void cek()}>Evet, geri çek</button>
          <button type="button" className="ikincil kucuk" onClick={() => setSoruyor(false)}>Vazgeç</button>
        </div>
      ) : (
        <button type="button" className="ikincil kucuk" onClick={() => setSoruyor(true)}>Başvuruyu geri çek</button>
      )}
    </section>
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
      setHata("Sebebini yazman gerekiyor.");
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
              <div className="ipucu">Sebebin: {t.sebep}</div>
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
            <p>Stajını iptal etmen ya da tarihini değiştirmen gerekirse sebebini yazarak komisyondan iste.</p>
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
  if (hata) return <Kutu renk="hata" baslik="Başvurun yüklenemedi">{hata}</Kutu>;
  if (!basvuru || OGRENCIDE.has(basvuru.durum) && basvuru.durum !== "duzeltme_istendi") {
    return (
      <>
        <SayfaBasi baslik="Başvurunu henüz göndermedin" />
        <Kutu renk="bilgi" sag={<Bag className="dugme" href={basvuru ? ADRESLER.ek3 : ADRESLER.gunler}>{basvuru ? "EK-3'e git" : "Yeni başvuru"}</Bag>}>
          <p>Belgelerini yükleyip EK-3'ü onayladıktan sonra başvurunu gönderebilirsin.</p>
        </Kutu>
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
      <section className="siradaki" aria-labelledby="sonuc-baslik">
        <div>
          <h1 id="sonuc-baslik">{b.durum === "komisyonda" ? "Başvurun gönderildi" : `Başvurun: ${b.durum_metni}`}</h1>
          <p>
            {b.gonderim_zamani && `${gunSaat(b.gonderim_zamani)} tarihinde gönderdin. `}
            {DURUM_ACIKLAMASI[b.durum] ?? ""}
          </p>
        </div>
        <Bag className="dugme" href={ADRESLER.anaSayfa}>Ana sayfaya dön</Bag>
      </section>

      <GeriCek b={b} koy={koy} />
      <Talepler b={b} koy={koy} />

      {b.imzali_ek1 && (
        <Kutu renk="tamam" baslik="Komisyonun imzaladığı EK-1 hazır"
          sag={<a className="dugme ikincil" href={belgeAdresi(b.imzali_ek1.id)} target="_blank" rel="noopener">İmzalı EK-1'i aç</a>}>
          <p>Formunu işyerine verebilirsin.</p>
        </Kutu>
      )}

      {b.hoca_notu && (
        <Kutu renk={b.durum === "reddedildi" ? "hata" : "uyari"}
          baslik={b.durum === "reddedildi" ? "Hocanın ret gerekçesi" : "Hocanın düzeltme isteği"}>
          <p>{b.hoca_notu}</p>
        </Kutu>
      )}

      {b.hocaya_isaretli && (
        <Kutu renk="uyari" baslik="Başvurun hocana işaretli gitti">
          {b.duzeltilen_bilgiler.length > 0 ? (
            <>
              <p>Düzelttiğin bilgiler, okunan halleriyle birlikte hocana gösterilir:</p>
              <ul>
                {b.duzeltilen_bilgiler.map((d) => (
                  <li key={`${d.belge}-${d.alan}`}>
                    {etiket(d.belge, d.alan)}: okunan "{d.okunan ? okunur(d.alan, d.okunan) : "boş"}", senin yazdığın "{d.duzeltilen ? okunur(d.alan, d.duzeltilen) : "boş"}"
                  </li>
                ))}
              </ul>
            </>
          ) : (
            <p>Başvurunda hocanın ayrıca bakması gereken maddeler var.</p>
          )}
        </Kutu>
      )}

      <section className="kart" aria-labelledby="ozet-baslik">
        <h2 id="ozet-baslik">Stajın</h2>
        <dl className="ozet">
          <div><dt>Tür</dt><dd>Yaz stajı, {b.kacinci_staj}. staj</dd></div>
          <div><dt>Başlama ve bitiş</dt><dd>{tamTarih(b.baslangic)} – {tamTarih(b.bitis)}</dd></div>
          {b.son_teslim && <div><dt>Defter ve vlog için son gün</dt><dd>{tamTarihGun(b.son_teslim)}</dd></div>}
        </dl>
      </section>
    </>
  );
}
