// Uyarı ve bilgi kutusu: bilgi (nötr, turkuaz simge), başarı (yeşil), dikkat (sarı-kahve), hata (kırmızı).
// Hepsi sakin: ince kenar, açık zemin, solda simge. Hata kutusu ekran okuyucuya hemen okunur.
import type { ReactNode } from "react";
import { Simge, type SimgeAdi } from "./Simge";

export type UyariTuru = "bilgi" | "basari" | "dikkat" | "hata";

const SIMGE: Record<UyariTuru, SimgeAdi> = { bilgi: "bilgi", basari: "tamam", dikkat: "dikkat", hata: "hata" };

export function Uyari({ tur = "bilgi", baslik, children, sag, sessiz = false, simge }: {
  tur?: UyariTuru; baslik?: ReactNode; children?: ReactNode; sag?: ReactNode;
  /** Sayfa açılışında hep duran kutular ekran okuyucuya ayrıca duyurulmaz. */
  sessiz?: boolean; simge?: SimgeAdi;
}) {
  const rol = sessiz ? undefined : tur === "hata" ? "alert" : "status";
  return (
    <div className={`kutu ${tur}`} role={rol}>
      <Simge ad={simge ?? SIMGE[tur]} boyut={20} className="kutu-simge" />
      <div className="govde">
        {baslik && <div className="baslik">{baslik}</div>}
        {children}
      </div>
      {sag && <div className="kutu-sag">{sag}</div>}
    </div>
  );
}
