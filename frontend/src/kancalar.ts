// Sayfaların ortak veri yükleme kancası: dönem bilgisi ve öğrencinin güncel başvurusu.
import { useCallback, useEffect, useRef, useState } from "react";
import { basvuruDonemi, guncelBasvuru, type Basvuru, type Donem } from "./api";
import { okumaSuruyor } from "./durum";

export type BasvuruVerisi = {
  donem: Donem | null;
  donemHatasi: string;
  basvuru: Basvuru | null;
  yukleniyor: boolean;
  hata: string;
  yenile: () => Promise<void>;
  koy: (b: Basvuru) => void;
};

// Okuma sürerken ekran kendiliğinden yenilenir. Okuma servise ulaşamadıysa daha seyrek bakılır.
const OKUNURKEN_MS = 3000;
const BEKLERKEN_MS = 20000;

export function useBasvuru(): BasvuruVerisi {
  const [donem, setDonem] = useState<Donem | null>(null);
  const [donemHatasi, setDonemHatasi] = useState("");
  const [basvuru, setBasvuru] = useState<Basvuru | null>(null);
  const [yukleniyor, setYukleniyor] = useState(true);
  const [hata, setHata] = useState("");
  const zamanlayici = useRef<number>(undefined);

  const yenile = useCallback(async () => {
    try {
      setBasvuru(await guncelBasvuru());
      setHata("");
    } catch (e) {
      setHata((e as Error).message);
    }
  }, []);

  useEffect(() => {
    let iptal = false;
    Promise.all([
      basvuruDonemi().then(setDonem).catch((e: Error) => !iptal && setDonemHatasi(e.message)),
      yenile(),
    ]).finally(() => !iptal && setYukleniyor(false));
    return () => { iptal = true; };
  }, [yenile]);

  // Belge okunurken kendiliğinden yenile.
  useEffect(() => {
    window.clearTimeout(zamanlayici.current);
    if (!basvuru || !okumaSuruyor(basvuru)) return;
    const bekliyor = Object.values(basvuru.belgeler).some((x) => x?.okuma_durumu === "okuma_bekliyor");
    zamanlayici.current = window.setTimeout(yenile, bekliyor ? BEKLERKEN_MS : OKUNURKEN_MS);
    return () => window.clearTimeout(zamanlayici.current);
  }, [basvuru, yenile]);

  return { donem, donemHatasi, basvuru, yukleniyor, hata, yenile, koy: setBasvuru };
}
