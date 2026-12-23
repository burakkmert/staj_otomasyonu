// Adım çubuğu: biten adım onay işaretli, şu anki vurgulu, gelecekler soluk. Gidilebilen adım bağlantıdır.
// Geniş ekranda adımlar yan yana; telefonda (ya da "kompakt" istenince) "Adım 3 / 7" yazısı ve şeritler.
import type { ReactNode } from "react";
import { Bag } from "../yonlendirme";
import { Simge } from "./Simge";

export type AdimDurumu = "bitti" | "simdi" | "sonra" | "hata";
export type Adim = { ad: string; durum: AdimDurumu; adres?: string; aciklama?: string };

const DURUM_YAZISI: Record<AdimDurumu, string> = { bitti: "tamamlandı", simdi: "şu anki adım", sonra: "sırada", hata: "sorun var" };

function Daire({ adim, sira }: { adim: Adim; sira: number }) {
  let ic: ReactNode = sira;
  if (adim.durum === "bitti") ic = <Simge ad="isaret" boyut={16} kalinlik={3} />;
  if (adim.durum === "hata") ic = <Simge ad="kapat" boyut={16} kalinlik={3} />;
  return <span className="adim-daire" aria-hidden="true">{ic}</span>;
}

export function AdimCubugu({ adimlar, etiket = "Başvuru adımları", kompakt = false, sag }: {
  adimlar: Adim[]; etiket?: string; kompakt?: boolean; sag?: ReactNode;
}) {
  const simdiki = Math.max(0, adimlar.findIndex((a) => a.durum === "simdi" || a.durum === "hata"));
  const bitenSayisi = adimlar.filter((a) => a.durum === "bitti").length;
  const su = adimlar[simdiki] ?? adimlar[adimlar.length - 1];
  const yuzde = Math.round((bitenSayisi / adimlar.length) * 100);

  return (
    <nav className={`adim-cubugu${kompakt ? " kompakt" : ""}`} aria-label={etiket}>
      <ol className="adim-listesi">
        {adimlar.map((a, i) => {
          const icerik = (
            <>
              <Daire adim={a} sira={i + 1} />
              <span className="adim-ad">{a.ad}</span>
              <span className="gorunmez">, {DURUM_YAZISI[a.durum]}</span>
            </>
          );
          return (
            <li key={a.ad} className={`adim ${a.durum}`} aria-current={a.durum === "simdi" || a.durum === "hata" ? "step" : undefined}>
              {a.adres && a.durum !== "sonra" ? <Bag href={a.adres} className="adim-bag">{icerik}</Bag> : <span className="adim-bag">{icerik}</span>}
            </li>
          );
        })}
      </ol>
      <div className="adim-ozet" aria-hidden="true">
        <div className="adim-ozet-yazi">
          <b>Adım {simdiki + 1} / {adimlar.length}</b>
          <span>{su?.ad}</span>
        </div>
        <div className="adim-seritleri">
          {adimlar.map((a) => <span key={a.ad} className={`serit ${a.durum}`} />)}
        </div>
      </div>
      <div className="adim-ilerleme" aria-hidden="true"><span style={{ width: `${yuzde}%` }} /></div>
      {sag}
    </nav>
  );
}
