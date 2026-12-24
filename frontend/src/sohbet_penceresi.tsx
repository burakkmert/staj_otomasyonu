// Herkese açık sayfaların sağ altındaki "Soru sor" düğmesi ve küçük sohbet penceresi (yol haritası
// 8. bölüm, "Herkese açık"). Başvuru ve hoca sayfalarında yok; oradan menüdeki "Soru sor" açılır.
// Pencere, Soru sor sayfasındaki aynı soru kutusunu kullanır. Esc ile kapanır, odak düğmeye döner.
import { useEffect, useRef, useState } from "react";
import { SoruKutusu } from "./sayfalar/SoruSor";
import { ADRESLER, Bag, HERKESE_ACIK, useAdres } from "./yonlendirme";

export function SohbetPenceresi() {
  const adres = useAdres();
  const [acik, setAcik] = useState(false);
  const dugme = useRef<HTMLButtonElement>(null);
  const pencere = useRef<HTMLDivElement>(null);

  useEffect(() => setAcik(false), [adres]);

  useEffect(() => {
    if (!acik) return;
    pencere.current?.querySelector<HTMLElement>("textarea")?.focus();
    const tus = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        setAcik(false);
        dugme.current?.focus();
      }
    };
    document.addEventListener("keydown", tus);
    return () => document.removeEventListener("keydown", tus);
  }, [acik]);

  if (!HERKESE_ACIK.includes(adres) || adres === ADRESLER.soruSor) return null;

  return (
    <div className="sohbet-kose">
      {acik && (
        <div ref={pencere} id="sohbet-penceresi" className="sohbet-penceresi kart" role="dialog" aria-labelledby="sohbet-baslik">
          <div className="kart-basi">
            <h2 id="sohbet-baslik">Soru sor</h2>
            <button type="button" className="ikincil kucuk" onClick={() => { setAcik(false); dugme.current?.focus(); }}>Kapat</button>
          </div>
          <SoruKutusu kisa />
          <Bag className="kucuk-yazi" href={ADRESLER.soruSor}>Sorularım ve onaylı cevaplar</Bag>
        </div>
      )}
      <button ref={dugme} type="button" className="dugme sohbet-dugme" aria-expanded={acik} aria-controls="sohbet-penceresi"
        onClick={() => setAcik(!acik)}>
        {acik ? "Kapat" : "Soru sor"}
      </button>
    </div>
  );
}
