// Herkese açık "Staj süreci" sayfası: 17 adım (staj_sureci.ts). Sayılar dönemin ayarlarından gelir;
// panelde kapatılan şartın cümleleri görünmez.
import { tamTarih } from "../bicim";
import { Kutu, SayfaBasi, Yukleniyor } from "../ortak";
import { doldur, gorunenAdimlar } from "../staj_sureci";
import { usePortal } from "./Portal";

export function StajSureci() {
  const { veri, hata } = usePortal();
  const donem = veri?.donem;
  const degerler = {
    ...(veri?.sayilar ?? {}),
    basvuru_donemi: donem?.acilis && donem.kapanis ? `${tamTarih(donem.acilis)} – ${tamTarih(donem.kapanis)}` : "ana sayfada yazar",
    en_erken: donem?.en_erken_baslangic ? tamTarih(donem.en_erken_baslangic) : "bütünlemeden sonraki ilk pazartesidir",
  };
  const adimlar = veri ? gorunenAdimlar(veri.sartlar) : [];

  return (
    <>
      <SayfaBasi baslik="Staj süreci">
        Başvurudan staj sonuna kadar {adimlar.length || 17} adım. Takıldığın yerde "Soru sor" sayfasını kullanabilirsin.
      </SayfaBasi>
      {hata && <Kutu renk="hata" baslik="Sayfa yüklenemedi">{hata}</Kutu>}
      {!veri && !hata && <Yukleniyor />}
      {veri && (
        <ol className="surec">
          {adimlar.map((a, i) => (
            <li key={a.baslik} className="kart">
              <span className="adim-no" aria-hidden="true">{i + 1}</span>
              <div>
                <h2>{a.baslik}</h2>
                {a.cumleler.map((c) => <p key={c.metin}>{doldur(c.metin, degerler)}</p>)}
              </div>
            </li>
          ))}
        </ol>
      )}
    </>
  );
}
