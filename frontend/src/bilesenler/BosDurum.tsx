// Boş durum: küçük bir çizim, tek cümle, en çok bir düğme. Listede ya da sayfada gösterilecek bir şey yokken.
import type { ReactNode } from "react";

/** Sade, tek renkli çizim: üst üste iki belge. Renkleri temadan gelir. */
function Cizim() {
  return (
    <svg className="bos-cizim" width="96" height="80" viewBox="0 0 96 80" fill="none" aria-hidden="true" focusable="false">
      <rect x="22" y="10" width="44" height="58" rx="6" className="bos-arka" />
      <rect x="32" y="16" width="44" height="58" rx="6" className="bos-on" />
      <path d="M41 32h26M41 41h26M41 50h16" className="bos-cizgi" strokeWidth="3" strokeLinecap="round" />
      <circle cx="74" cy="62" r="11" className="bos-nokta" />
      <path d="m69.5 62 3.2 3.2 6-6.4" className="bos-isaret" strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

export function BosDurum({ baslik, children, dugme }: { baslik: ReactNode; children?: ReactNode; dugme?: ReactNode }) {
  return (
    <div className="bos-durum">
      <Cizim />
      <p className="bos-baslik">{baslik}</p>
      {children && <p className="ipucu">{children}</p>}
      {dugme}
    </div>
  );
}
