// Yeni sürüm yayınlanınca haber verir. Açık kalan sayfa (ya da ana ekrana eklenen uygulama) eski JavaScript'le
// çalışmaya devam eder; yeni service worker devreye girince "Yenile" kutusu çıkar. Sayfa kendiliğinden
// yenilenmez: kullanıcının yarım kalan yazısı kaybolmasın.
import { useEffect, useState } from "react";
import { Dugme } from "./bilesenler/Dugme";
import { Uyari } from "./bilesenler/Uyari";

declare const __SURUM__: string;

// Açık kalan sayfada yeni sürüm bu aralıkla ve sayfaya her dönüşte aranır
const DENETIM_ARALIGI_MS = 30 * 60 * 1000;

function isciSurumu(isci: ServiceWorker): Promise<string> {
  return new Promise((coz) => {
    const kanal = new MessageChannel();
    kanal.port1.onmessage = (e) => coz(String(e.data));
    isci.postMessage("surum", [kanal.port2]);
  });
}

export function YeniSurum() {
  const [yeni, setYeni] = useState(false);

  useEffect(() => {
    if (!("serviceWorker" in navigator)) return;
    const sw = navigator.serviceWorker;
    // İlk kurulumda ya da sayfa zaten yeni sürümdeyse sürümler aynıdır; kutu çıkmaz
    const degisti = () => {
      if (sw.controller) void isciSurumu(sw.controller).then((s) => { if (s !== __SURUM__) setYeni(true); });
    };
    const ara = () => {
      if (document.visibilityState === "visible") {
        void sw.getRegistration("/").then((k) => k?.update()).catch(() => undefined);   // çevrimdışı olabilir
      }
    };
    sw.addEventListener("controllerchange", degisti);
    document.addEventListener("visibilitychange", ara);
    const z = window.setInterval(ara, DENETIM_ARALIGI_MS);
    return () => {
      sw.removeEventListener("controllerchange", degisti);
      document.removeEventListener("visibilitychange", ara);
      window.clearInterval(z);
    };
  }, []);

  if (!yeni) return null;
  return (
    <div className="yeni-surum">
      <Uyari tur="bilgi" baslik="Yeni sürüm var" sag={<Dugme boyut="kucuk" onClick={() => window.location.reload()}>Yenile</Dugme>}>
        Güncel sayfa için yenileyin.
      </Uyari>
    </div>
  );
}
