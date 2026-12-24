// Küçük yönlendirme: sayfa adresi tarayıcı adres çubuğunda durur, yenileyince aynı sayfa açılır.
import { useSyncExternalStore, type AnchorHTMLAttributes, type MouseEvent } from "react";

export const ADRESLER = {
  portal: "/",
  stajSureci: "/staj-sureci",
  soruSor: "/soru-sor",
  giris: "/giris",
  ilkGiris: "/ilk-giris",
  anaSayfa: "/basvurum",
  gunler: "/basvurum/staj-gunleri",
  formlar: "/basvurum/formlar",
  belgeler: "/basvurum/belgeler",
  ek3: "/basvurum/ek3",
  sonuc: "/basvurum/sonuc",
  stajSonu: "/basvurum/staj-sonu",
  bizeUlasin: "/bize-ulasin",
  hocaBasvurular: "/hoca/basvurular",
  topluIslem: "/hoca/toplu-islem",
  yonetim: "/hoca/yonetim",
  hocaSorular: "/hoca/sorular",
  bildirimler: "/bildirimler",
  bilgilerim: "/bilgilerim",
} as const;

/** Hoca inceleme ekranının adresi: /hoca/basvurular/12 */
export const incelemeAdresi = (id: number) => `${ADRESLER.hocaBasvurular}/${id}`;

/** Adres bir inceleme ekranıysa başvurunun numarası, değilse null. */
export function incelemeNo(adres: string): number | null {
  const m = adres.match(/^\/hoca\/basvurular\/(\d+)$/);
  return m ? Number(m[1]) : null;
}

/** Giriş yapmadan da açılabilen sayfalar. */
export const HERKESE_ACIK: string[] = [ADRESLER.portal, ADRESLER.stajSureci, ADRESLER.soruSor, ADRESLER.bizeUlasin];

const DEGISTI = "adres-degisti";

function dinle(geriCagir: () => void) {
  window.addEventListener("popstate", geriCagir);
  window.addEventListener(DEGISTI, geriCagir);
  return () => {
    window.removeEventListener("popstate", geriCagir);
    window.removeEventListener(DEGISTI, geriCagir);
  };
}

/** Şu anki adres (yalnızca yol kısmı, sondaki / olmadan). */
export function useAdres(): string {
  return useSyncExternalStore(dinle, () => window.location.pathname.replace(/\/+$/, "") || "/");
}

export function git(adres: string, yerineKoy = false) {
  if (adres === window.location.pathname + window.location.search) return;
  if (yerineKoy) window.history.replaceState(null, "", adres);
  else window.history.pushState(null, "", adres);
  window.scrollTo(0, 0);
  window.dispatchEvent(new Event(DEGISTI));
}

/** Sayfa yenilenmeden adres değiştiren bağlantı. Yeni sekmede açma gibi davranışlar bozulmaz. */
export function Bag({ href, onClick, ...kalan }: AnchorHTMLAttributes<HTMLAnchorElement> & { href: string }) {
  function tikla(e: MouseEvent<HTMLAnchorElement>) {
    onClick?.(e);
    if (e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
    e.preventDefault();
    git(href);
  }
  return <a href={href} onClick={tikla} {...kalan} />;
}
