// Chatbot. Herkes sorabilir. Cevap yalnızca kaynaklardan gelir ve hangi bölümden geldiği yazar;
// kaynakta cevap yoksa soru komisyon başkanına iletilir. Giriş yapan kişi cevabı "Sorularım"da görür.
import { useCallback, useEffect, useId, useState, type FormEvent } from "react";
import { sorularim, soruSor, type Kullanici, type Soru, type SoruCevabi, type SoruKaynagi } from "../api";
import { gunSaat } from "../bicim";
import { BosDurum } from "../bilesenler/BosDurum";
import { Kutu, Rozet, SayfaBasi } from "../ortak";
import { ADRESLER, Bag } from "../yonlendirme";

export const SORU_EN_UZUN = 500;

/** "Güncel ayarlar · 3. Başvuru dönemi" */
export const kaynakMetni = (k: SoruKaynagi) => `${k.kaynak_adi} · ${k.bolum}`;

function Cevap({ s }: { s: SoruCevabi }) {
  if (s.durum === "cevaplandi") {
    return (
      <div className="sohbet-cevap" aria-live="polite">
        <p className="duz-metin">{s.cevap}</p>
        <p className="soluk kucuk-yazi">
          Kaynak: {s.kaynaklar.map(kaynakMetni).join("; ")}
        </p>
      </div>
    );
  }
  return (
    <Kutu renk="bilgi" baslik={s.mesaj ?? "Sorunuz komisyona iletildi."}>
      {s.girisli
        ? "Kaynaklarda bu sorunun cevabı yok. Komisyon başkanı cevaplayınca \"Sorularım\" bölümünde görürsünüz."
        : "Kaynaklarda bu sorunun cevabı yok. Giriş yaparak sorarsanız komisyonun cevabını \"Sorularım\" bölümünde görürsünüz."}
    </Kutu>
  );
}

/** Soru kutusu: Soru sor sayfasında ve sağ alttaki pencerede aynı bileşen. */
export function SoruKutusu({ soruldu, kisa = false }: { soruldu?: () => void; kisa?: boolean }) {
  const [soru, setSoru] = useState("");
  const [cevap, setCevap] = useState<SoruCevabi | null>(null);
  const [bekle, setBekle] = useState(false);
  const [hata, setHata] = useState("");
  const kimlik = useId();

  async function gonder(e: FormEvent) {
    e.preventDefault();
    if (!soru.trim()) {
      setHata("Sorunuzu yazın.");
      return;
    }
    setBekle(true);
    setHata("");
    setCevap(null);
    try {
      setCevap(await soruSor(soru.trim()));
      soruldu?.();
    } catch (err) {
      setHata((err as Error).message);
    } finally {
      setBekle(false);
    }
  }

  return (
    <div className="dikey">
      <form className="dikey" onSubmit={gonder}>
        <label htmlFor={`${kimlik}-soru`}>Sorunuz</label>
        <textarea id={`${kimlik}-soru`} rows={kisa ? 3 : 4} maxLength={SORU_EN_UZUN} value={soru}
          aria-describedby={`${kimlik}-ipucu`} onChange={(e) => setSoru(e.target.value)} />
        <div className="alt-cubuk">
          <span id={`${kimlik}-ipucu`} className="ipucu">
            {soru.length}/{SORU_EN_UZUN} karakter. T.C. kimlik no, telefon gibi kişisel bilgi yazmayın.
          </span>
          <button type="submit" className="dugme" disabled={bekle}>{bekle ? "Cevap aranıyor…" : "Sor"}</button>
        </div>
      </form>
      <div aria-live="polite">
        {hata && <Kutu renk="hata">{hata}</Kutu>}
        {cevap && <Cevap s={cevap} />}
      </div>
    </div>
  );
}

/** Giriş yapan kişinin soruları. Girişsizken istek gönderilmez (401 "oturum bitti" sayılırdı). */
function useSorularim(girisli: boolean) {
  const [liste, setListe] = useState<Soru[] | null>(null);
  const [hata, setHata] = useState("");
  const yukle = useCallback(() => {
    if (!girisli) return;
    sorularim().then((l) => { setListe(l); setHata(""); }).catch((e: Error) => setHata(e.message));
  }, [girisli]);
  useEffect(yukle, [yukle]);
  return { liste, hata, yukle };
}

export function SoruSor({ kullanici }: { kullanici: Kullanici | null }) {
  const benim = useSorularim(!!kullanici);

  return (
    <>
      <SayfaBasi baslik="Soru sor">
        Staj kurallarıyla ilgili sorunuzu yazın. Cevap komisyonun yayımladığı kurallardan ve duyurulardan gelir,
        hangi bölümden geldiği yazar. Kaynakta cevap yoksa sorunuz komisyon başkanına iletilir.
      </SayfaBasi>
      <div className="iki-sutun">
        <section className="kart genis" aria-label="Soru sor">
          <SoruKutusu soruldu={kullanici ? benim.yukle : undefined} />
        </section>
        <section className="kart dar" aria-labelledby="sorularim">
          <h2 id="sorularim">Sorularım</h2>
          {!kullanici ? (
            <p className="soluk">
              Komisyonun cevapladığı sorularınızı görmek için <Bag href={`${ADRESLER.giris}?sonra=${ADRESLER.soruSor}`}>giriş yapın</Bag>.
            </p>
          ) : benim.hata ? (
            <Kutu renk="hata">{benim.hata}</Kutu>
          ) : benim.liste && benim.liste.length === 0 ? (
            <BosDurum baslik="Henüz soru sormadınız.">Sorduğunuz sorular ve cevapları burada listelenir.</BosDurum>
          ) : (
            <ul className="sorular">
              {benim.liste?.map((s) => (
                <li key={s.id}>
                  <div className="kart-basi">
                    <b>{s.soru}</b>
                    <Rozet renk={s.durum === "hocada" ? "uyari" : "tamam"}>{s.durum_metni}</Rozet>
                  </div>
                  <div className="soluk kucuk-yazi">{gunSaat(s.olusturma)}</div>
                  {s.cevap && <p className="duz-metin">{s.cevap}</p>}
                  {s.kaynaklar.length > 0 && <p className="soluk kucuk-yazi">Kaynak: {s.kaynaklar.map(kaynakMetni).join("; ")}</p>}
                  {s.cevaplayan === "komisyon" && <p className="soluk kucuk-yazi">Cevaplayan: komisyon başkanı</p>}
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>
    </>
  );
}
