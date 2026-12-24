// Soru-cevap (taslak 11; hoca_kararlari 10. bölüm). Herkes sorabilir. Daha önce onaylanmış aynı soru varsa
// onaylı cevap gelir; yoksa yapay zekâ kaynaklardan cevaplar ve bunun komisyonca değiştirilebileceği yazar;
// emin değilse soru komisyona düşer. Giriş yapan öğrenci cevaptan tatmin olmazsa "Komisyona ilet" der.
// Altta komisyonun onayladığı sorular herkese açık listelenir ve aranabilir.
import { useCallback, useEffect, useId, useState, type FormEvent } from "react";
import {
  komisyonaIlet, sikSorulanlar, sorularim, soruSor,
  type Kullanici, type OnayliSoru, type Soru, type SoruCevabi, type SoruKaynagi,
} from "../api";
import { gunSaat, tamTarih } from "../bicim";
import { BosDurum } from "../bilesenler/BosDurum";
import { Dugme } from "../bilesenler/Dugme";
import { DurumEtiketi } from "../bilesenler/DurumEtiketi";
import { Iskelet } from "../bilesenler/Iskelet";
import { Kart } from "../bilesenler/Kart";
import { Uyari } from "../bilesenler/Uyari";
import type { Renk } from "../durum";
import { SayfaBasi } from "../ortak";
import { ADRESLER, Bag } from "../yonlendirme";

export const SORU_EN_UZUN = 500;

/** "Bölüm staj kuralları · 3. Başvuru zamanı" */
export const kaynakMetni = (k: SoruKaynagi) => `${k.kaynak_adi} · ${k.bolum}`;

export const DURUM_RENGI: Record<Soru["durum"], Renk> = {
  onayli: "tamam", komisyon_cevapladi: "tamam", yz_cevabi: "bilgi", komisyonda: "uyari", alakasiz: "sade",
};

/** Bir sorunun cevabı: onaylı cevap, yapay zekâ cevabı (notuyla), komisyona iletildi ya da alakasız. */
function Cevap({ s, girisli, iletildi }: { s: SoruCevabi; girisli: boolean; iletildi: (s: Soru) => void }) {
  const [bekle, setBekle] = useState(false);
  const [hata, setHata] = useState("");

  async function ilet() {
    setBekle(true);
    setHata("");
    try {
      iletildi(await komisyonaIlet(s.id));
    } catch (e) {
      setHata((e as Error).message);
    } finally {
      setBekle(false);
    }
  }

  if (s.durum === "alakasiz") {
    return <Uyari tur="dikkat" baslik="Bu soru stajla ilgili görünmüyor">{s.mesaj}</Uyari>;
  }
  if (s.durum === "komisyonda") {
    return (
      <Uyari tur="bilgi" baslik="Sorunuz komisyona iletildi.">
        {girisli
          ? "Komisyon cevapladığında size bildirim gönderilir; cevabı \"Sorularım\" bölümünde de görürsünüz."
          : "Komisyonun cevabı onaylandığında aşağıdaki sorular listesinde yayımlanır. Giriş yaparak sorarsanız cevap size ayrıca bildirilir."}
      </Uyari>
    );
  }
  return (
    <div className="sohbet-cevap">
      <DurumEtiketi renk={DURUM_RENGI[s.durum]}>{s.durum_metni}</DurumEtiketi>
      <p className="duz-metin">{s.cevap}</p>
      {s.kaynaklar.length > 0 && <p className="soluk kucuk-yazi">Kaynak: {s.kaynaklar.map(kaynakMetni).join("; ")}</p>}
      {s.durum === "yz_cevabi" && <p className="kucuk-yazi"><b>{s.mesaj}</b></p>}
      {s.iletilebilir ? (
        <div className="dugmeler">
          <Dugme tur="ikincil" boyut="kucuk" simge="gonder" yukleniyor={bekle} onClick={ilet}>Komisyona ilet</Dugme>
          <span className="ipucu">Cevap sorunuzu karşılamıyorsa komisyon ayrıca cevaplar.</span>
        </div>
      ) : !girisli && (
        <p className="ipucu">
          Cevap sorunuzu karşılamıyorsa <Bag href={`${ADRESLER.giris}?sonra=${ADRESLER.soruSor}`}>giriş yapıp</Bag> yeniden sorun;
          soruyu komisyona iletebilirsiniz.
        </p>
      )}
      {hata && <Uyari tur="hata">{hata}</Uyari>}
    </div>
  );
}

/** Soru kutusu: Soru sor sayfasında ve sağ alttaki pencerede aynı bileşen. */
export function SoruKutusu({ soruldu, kisa = false, oneriler = [] }: {
  soruldu?: () => void; kisa?: boolean; oneriler?: string[];
}) {
  const [soru, setSoru] = useState("");
  const [mesajlar, setMesajlar] = useState<SoruCevabi[]>([]);
  const [bekle, setBekle] = useState(false);
  const [hata, setHata] = useState("");
  const kimlik = useId();

  async function sor(metin: string) {
    if (!metin.trim()) {
      setHata("Sorunuzu yazın.");
      return;
    }
    setBekle(true);
    setHata("");
    try {
      const cevap = await soruSor(metin.trim());
      setMesajlar((m) => [...m, cevap]);
      setSoru("");
      soruldu?.();
    } catch (err) {
      setHata((err as Error).message);
    } finally {
      setBekle(false);
    }
  }

  function gonder(e: FormEvent) {
    e.preventDefault();
    void sor(soru);
  }

  const iletildi = (s: Soru) => {
    setMesajlar((m) => m.map((x) => (x.id === s.id ? { ...x, ...s } : x)));
    soruldu?.();
  };
  const girisli = mesajlar.some((m) => m.girisli);
  const sorulmamis = oneriler.filter((o) => !mesajlar.some((m) => m.soru === o)).slice(0, 3);

  return (
    <div className="dikey">
      {mesajlar.length > 0 && (
        <ol className="sohbet-akisi" aria-label="Sorduğunuz sorular" aria-live="polite">
          {mesajlar.map((m) => (
            <li key={m.id}>
              <p className="sohbet-soru">{m.soru}</p>
              <Cevap s={m} girisli={m.girisli || girisli} iletildi={iletildi} />
            </li>
          ))}
        </ol>
      )}
      {sorulmamis.length > 0 && (
        <div className="dikey">
          <span className="ipucu">Sık sorulanlardan:</span>
          <div className="oneriler">
            {sorulmamis.map((o) => (
              <Dugme key={o} tur="ikincil" boyut="kucuk" disabled={bekle} onClick={() => void sor(o)}>{o}</Dugme>
            ))}
          </div>
        </div>
      )}
      <form className="dikey" onSubmit={gonder}>
        <label htmlFor={`${kimlik}-soru`}>Sorunuz</label>
        <textarea id={`${kimlik}-soru`} rows={kisa ? 3 : 4} maxLength={SORU_EN_UZUN} value={soru}
          aria-describedby={`${kimlik}-ipucu`} onChange={(e) => setSoru(e.target.value)} />
        <div className="alt-cubuk">
          <span id={`${kimlik}-ipucu`} className="ipucu">
            {soru.length}/{SORU_EN_UZUN} karakter. T.C. kimlik no, telefon ya da IBAN yazmayınız; soru bu bilgilere ihtiyaç duymaz.
          </span>
          <Dugme type="submit" simge="gonder" yukleniyor={bekle}>{bekle ? "Cevap aranıyor…" : "Gönder"}</Dugme>
        </div>
      </form>
      {hata && <Uyari tur="hata">{hata}</Uyari>}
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

/** Komisyonun onayladığı, herkese açık sorular ve cevaplar. */
function SikSorulanlar({ liste, hata }: { liste: OnayliSoru[] | null; hata: string }) {
  const [ara, setAra] = useState("");
  const [sonuc, setSonuc] = useState<OnayliSoru[] | null>(null);
  const [aranan, setAranan] = useState("");
  const [araHata, setAraHata] = useState("");
  const kimlik = useId();

  async function arama(e: FormEvent) {
    e.preventDefault();
    const metin = ara.trim();
    setAraHata("");
    if (!metin) { setSonuc(null); setAranan(""); return; }
    try {
      setSonuc(await sikSorulanlar(metin));
      setAranan(metin);
    } catch (err) {
      setAraHata((err as Error).message);
    }
  }

  const gorunen = sonuc ?? liste;
  return (
    <Kart baslik="Komisyonun cevapladığı sorular" aciklama="Bütün öğrencilere açıktır. Cevaplar komisyon tarafından onaylanmıştır.">
      <form className="dugmeler" role="search" onSubmit={arama}>
        <label className="gorunmez" htmlFor={`${kimlik}-ara`}>Sorularda ara</label>
        <input id={`${kimlik}-ara`} className="genis-girdi" type="search" value={ara} placeholder="Ör. cumartesi, EK-2, defter"
          onChange={(e) => setAra(e.target.value)} />
        <Dugme type="submit" tur="ikincil" simge="ara">Ara</Dugme>
        {sonuc && <Dugme tur="sessiz" onClick={() => { setAra(""); setSonuc(null); setAranan(""); }}>Aramayı temizle</Dugme>}
      </form>
      <div aria-live="polite">
        {(hata || araHata) && <Uyari tur="hata">{hata || araHata}</Uyari>}
        {aranan && gorunen && <p className="ipucu">"{aranan}" için {gorunen.length} soru bulundu.</p>}
      </div>
      {!gorunen && !hata && <Iskelet satir={3} baslik={false} />}
      {gorunen && gorunen.length === 0 && (
        <BosDurum baslik={aranan ? "Bu aramaya uyan soru yok." : "Henüz onaylı soru yok."}>
          Sorunuzu yukarıdan sorabilirsiniz.
        </BosDurum>
      )}
      {gorunen && gorunen.length > 0 && (
        <ul className="sss">
          {gorunen.map((s) => (
            <li key={s.id}>
              <details>
                <summary>{s.soru}</summary>
                <p className="duz-metin">{s.cevap}</p>
                {s.tarih && <p className="soluk kucuk-yazi">Komisyon cevabı · {tamTarih(s.tarih)}</p>}
              </details>
            </li>
          ))}
        </ul>
      )}
    </Kart>
  );
}

export function SoruSor({ kullanici }: { kullanici: Kullanici | null }) {
  const benim = useSorularim(!!kullanici);
  const [sss, setSss] = useState<OnayliSoru[] | null>(null);
  const [sssHata, setSssHata] = useState("");
  useEffect(() => {
    sikSorulanlar().then(setSss).catch((e: Error) => setSssHata(e.message));
  }, []);

  return (
    <>
      <SayfaBasi baslik="Staj hakkında soru sor">
        Cevaplar staj yönetmeliği ve yönergesinden, bölümün staj kurallarından ve komisyonun onayladığı cevaplardan gelir.
        Kesin bir cevap bulunamazsa sorunuz staj komisyonuna iletilir.
      </SayfaBasi>
      <div className="iki-sutun">
        <div className="genis">
          <Kart etiket="Soru sor">
            <SoruKutusu soruldu={kullanici ? benim.yukle : undefined} oneriler={(sss ?? []).map((s) => s.soru)} />
          </Kart>
        </div>
        <div className="dar">
          <Kart baslik="Sorularım">
            {!kullanici ? (
              <p className="soluk">
                Sorularınızı ve komisyonun cevaplarını görmek için <Bag href={`${ADRESLER.giris}?sonra=${ADRESLER.soruSor}`}>giriş yapın</Bag>.
              </p>
            ) : benim.hata ? (
              <Uyari tur="hata">{benim.hata}</Uyari>
            ) : !benim.liste ? (
              <Iskelet satir={2} baslik={false} />
            ) : benim.liste.length === 0 ? (
              <BosDurum baslik="Henüz soru sormadınız.">Sorduğunuz sorular ve cevapları burada listelenir.</BosDurum>
            ) : (
              <ul className="sorular">
                {benim.liste.map((s) => (
                  <li key={s.id}>
                    <b className="kirilir">{s.soru}</b>
                    <div><DurumEtiketi renk={DURUM_RENGI[s.durum]}>{s.durum_metni}</DurumEtiketi></div>
                    <div className="soluk kucuk-yazi">{gunSaat(s.olusturma)}</div>
                    {s.cevap && <p className="duz-metin">{s.cevap}</p>}
                    {s.durum === "yz_cevabi" && <p className="ipucu">{s.mesaj}</p>}
                  </li>
                ))}
              </ul>
            )}
          </Kart>
        </div>
      </div>
      <SikSorulanlar liste={sss} hata={sssHata} />
    </>
  );
}
