// Onay penceresi: geri alınamayan işlemlerden önce sorulur. Tarayıcının <dialog> öğesini kullanır;
// odak pencerenin içinde kalır, Esc kapatır, kapanınca odak açan düğmeye döner.
import { useEffect, useId, useRef, type ReactNode } from "react";
import { Dugme } from "./Dugme";

export function OnayPenceresi({ acik, baslik, children, onayYazisi, vazgecYazisi = "Vazgeç", tehlikeli, yukleniyor, onOnay, onVazgec }: {
  acik: boolean; baslik: ReactNode; children?: ReactNode; onayYazisi: string; vazgecYazisi?: string;
  tehlikeli?: boolean; yukleniyor?: boolean; onOnay: () => void; onVazgec: () => void;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const baslikId = useId();
  const onceki = useRef<HTMLElement | null>(null);

  useEffect(() => {
    const d = ref.current;
    if (!d) return;
    if (acik && !d.open) {
      onceki.current = document.activeElement as HTMLElement | null;
      d.showModal();
    } else if (!acik && d.open) {
      d.close();
      onceki.current?.focus();
    }
  }, [acik]);

  return (
    <dialog ref={ref} className="onay-penceresi" aria-labelledby={baslikId}
      onCancel={(e) => { e.preventDefault(); if (!yukleniyor) onVazgec(); }}>
      <h2 id={baslikId}>{baslik}</h2>
      {children && <div className="onay-govde">{children}</div>}
      <div className="onay-dugmeler">
        <Dugme tur="ikincil" onClick={onVazgec} disabled={yukleniyor}>{vazgecYazisi}</Dugme>
        <Dugme tur={tehlikeli ? "tehlike" : "birincil"} onClick={onOnay} yukleniyor={yukleniyor}>{onayYazisi}</Dugme>
      </div>
    </dialog>
  );
}
