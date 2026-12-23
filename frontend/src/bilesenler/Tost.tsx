// Bildirim tostu: kısa süreli onay mesajları ("Kaydedildi" gibi). Ekranın altında görünür, birkaç
// saniye sonra kendiliğinden kaybolur. Bölge sayfa açılırken vardır, ekran okuyucu yeni mesajı okur.
import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from "react";
import { Simge } from "./Simge";

type TostTuru = "basari" | "bilgi" | "hata";
type Tost = { id: number; metin: string; tur: TostTuru };
type Goster = (metin: string, tur?: TostTuru) => void;

const TostBaglami = createContext<Goster>(() => {});

export function useTost() {
  return useContext(TostBaglami);
}

const SURE_MS = 7000;

export function TostSaglayici({ children }: { children: ReactNode }) {
  const [tostlar, setTostlar] = useState<Tost[]>([]);
  const sayac = useRef(0);
  const zamanlayicilar = useRef(new Map<number, number>());

  const kaldir = useCallback((id: number) => {
    setTostlar((t) => t.filter((x) => x.id !== id));
    const z = zamanlayicilar.current.get(id);
    if (z) window.clearTimeout(z);
    zamanlayicilar.current.delete(id);
  }, []);

  const goster = useCallback<Goster>((metin, tur = "basari") => {
    const id = ++sayac.current;
    setTostlar((t) => [...t.slice(-2), { id, metin, tur }]);
    zamanlayicilar.current.set(id, window.setTimeout(() => kaldir(id), SURE_MS));
  }, [kaldir]);

  useEffect(() => {
    const z = zamanlayicilar.current;
    return () => z.forEach((t) => window.clearTimeout(t));
  }, []);

  return (
    <TostBaglami.Provider value={goster}>
      {children}
      <div className="tost-bolgesi" role="status" aria-live="polite">
        {tostlar.map((t) => (
          <div key={t.id} className={`tost ${t.tur}`}>
            <Simge ad={t.tur === "hata" ? "hata" : t.tur === "bilgi" ? "bilgi" : "tamam"} boyut={20} />
            <span>{t.metin}</span>
            <button type="button" className="tost-kapat" onClick={() => kaldir(t.id)} aria-label="Bildirimi kapat">
              <Simge ad="kapat" boyut={16} />
            </button>
          </div>
        ))}
      </div>
    </TostBaglami.Provider>
  );
}
