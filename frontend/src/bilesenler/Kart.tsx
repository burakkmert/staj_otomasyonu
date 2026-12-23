// Kart: beyaz yüzey, ince kenar, yumuşak köşe. Başlık verilirse bölüm o başlıkla adlanır
// (ekran okuyucu ve testler bölümü başlığından bulur).
import { useId, type ReactNode } from "react";

export function Kart({ baslik, aciklama, sag, children, className, etiket, seviye = 2 }: {
  baslik?: ReactNode; aciklama?: ReactNode; sag?: ReactNode; children?: ReactNode; className?: string;
  /** Başlık görünmeyecekse bölümün adı */
  etiket?: string; seviye?: 2 | 3;
}) {
  const id = useId();
  const Baslik = seviye === 2 ? "h2" : "h3";
  return (
    <section
      className={className ? `kart ${className}` : "kart"}
      aria-labelledby={baslik ? id : undefined}
      aria-label={!baslik ? etiket : undefined}
    >
      {(baslik || sag) && (
        <div className="kart-basi">
          <div className="kart-basi-yazi">
            {baslik && <Baslik id={id}>{baslik}</Baslik>}
            {aciklama && <p className="kart-aciklama">{aciklama}</p>}
          </div>
          {sag}
        </div>
      )}
      {children}
    </section>
  );
}
