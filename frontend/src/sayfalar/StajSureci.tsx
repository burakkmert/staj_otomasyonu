// Herkese açık "Staj süreci" sayfası (taslak 10): dört bölümde sıralı adımlar (staj_sureci.ts). Sayılar
// dönemin ayarlarından gelir; panelde kapatılan şartın cümleleri görünmez.
import { tamTarih } from "../bicim";
import { DugmeBag } from "../bilesenler/Dugme";
import { Iskelet } from "../bilesenler/Iskelet";
import { Uyari } from "../bilesenler/Uyari";
import { SayfaBasi } from "../ortak";
import { doldur, gorunenBolumler } from "../staj_sureci";
import { ADRESLER } from "../yonlendirme";
import { usePortal } from "./Portal";

export function StajSureci() {
  const { veri, hata } = usePortal();
  const donem = veri?.donem;
  const degerler = {
    ...(veri?.sayilar ?? {}),
    basvuru_donemi: donem?.acilis && donem.kapanis ? `${tamTarih(donem.acilis)} – ${tamTarih(donem.kapanis)}` : "ana sayfada duyurulur",
    en_erken: donem?.en_erken_baslangic ? tamTarih(donem.en_erken_baslangic) : "bahar bütünlemesinden sonraki ilk iş günüdür",
  };
  const bolumler = veri ? gorunenBolumler(veri.sartlar) : [];
  const toplam = bolumler.reduce((t, b) => t + b.adimlar.length, 0);
  let sira = 0;

  return (
    <>
      <SayfaBasi baslik={veri ? `${toplam} adımda staj` : "Staj süreci"}
        sag={<DugmeBag tur="ikincil" simge="soru" href={ADRESLER.soruSor}>Soru sor</DugmeBag>}>
        İşyeri bulmaktan sonucunuzu görmeye kadar yapmanız gerekenler, sırasıyla.
      </SayfaBasi>
      {hata && <Uyari tur="hata" baslik="Sayfa yüklenemedi">{hata}</Uyari>}
      {!veri && !hata && <Iskelet satir={6} />}
      {bolumler.map((b) => (
        <section key={b.baslik} className="surec-bolumu" aria-labelledby={`surec-${b.baslik}`}>
          <h2 id={`surec-${b.baslik}`}>{b.baslik}</h2>
          <ol className="surec" start={sira + 1}>
            {b.adimlar.map((a) => {
              sira += 1;
              return (
                <li key={a.baslik} className="kart">
                  <span className="adim-no" aria-hidden="true">{sira}</span>
                  <div>
                    <h3>{a.baslik}</h3>
                    {a.cumleler.map((c) => <p key={c.metin}>{doldur(c.metin, degerler)}</p>)}
                  </div>
                </li>
              );
            })}
          </ol>
        </section>
      ))}
    </>
  );
}
