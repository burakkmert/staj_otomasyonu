// Durum etiketi: renk + simge + yazı. Anlam yalnızca renkte değildir; yazı her zaman görünür.
import type { ReactNode } from "react";
import type { Renk } from "../durum";
import { Simge, type SimgeAdi } from "./Simge";

const SIMGE: Record<Renk, SimgeAdi | null> = {
  tamam: "tamam", hata: "hata", uyari: "dikkat", bilgi: "saat", sade: null,
};

export function DurumEtiketi({ renk, children, simge }: { renk: Renk; children: ReactNode; simge?: SimgeAdi | null }) {
  const ad = simge === undefined ? SIMGE[renk] : simge;
  return (
    <span className={`rozet ${renk}`}>
      {ad && <Simge ad={ad} boyut={15} kalinlik={2.25} />}
      {children}
    </span>
  );
}
