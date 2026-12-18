// Açık / koyu tema. İlk açılışta sistemin teması kullanılır; kullanıcı üst çubuktaki düğmeyle
// değiştirirse seçimi tarayıcıda (localStorage) saklanır. Renkler tema.css'te.
import { useEffect, useState } from "react";

export type Tema = "acik" | "koyu";

const ANAHTAR = "tema";
const sistem = () => window.matchMedia("(prefers-color-scheme: dark)");

function kayitli(): Tema | null {
  try {
    const t = localStorage.getItem(ANAHTAR);
    return t === "acik" || t === "koyu" ? t : null;
  } catch {
    return null;
  }
}

const uygula = (t: Tema) => { document.documentElement.dataset.tema = t; };

export function useTema(): [Tema, () => void] {
  const [tema, setTema] = useState<Tema>(() => kayitli() ?? (sistem().matches ? "koyu" : "acik"));

  useEffect(() => uygula(tema), [tema]);

  // Kullanıcı seçim yapmadıysa sistemin teması değişince sayfa da değişir.
  useEffect(() => {
    const s = sistem();
    const degisti = () => { if (!kayitli()) setTema(s.matches ? "koyu" : "acik"); };
    s.addEventListener("change", degisti);
    return () => s.removeEventListener("change", degisti);
  }, []);

  function degistir() {
    const yeni: Tema = tema === "koyu" ? "acik" : "koyu";
    try { localStorage.setItem(ANAHTAR, yeni); } catch { /* gizli pencerede saklanamayabilir */ }
    setTema(yeni);
  }

  return [tema, degistir];
}
