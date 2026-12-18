// Sol menünün bütün öğeleri. Yeni sayfa eklemek için buraya bir satır eklemek ve sayfayı
// main.tsx'teki seçime yazmak yeterli. "hazir: false" olan öğeler menüde görünmez.
import { ADRESLER } from "./yonlendirme";

export type MenuOgesi = {
  ad: string;
  adres: string;
  /** herkes: giriş yapmadan da görünür; ogrenci: yalnızca giriş yapmış öğrenciye görünür. */
  kimin: "herkes" | "ogrenci";
  hazir: boolean;
};

export const MENU: MenuOgesi[] = [
  { ad: "Ana sayfa", adres: "/", kimin: "herkes", hazir: false },
  { ad: "Staj süreci", adres: "/staj-sureci", kimin: "herkes", hazir: false },
  { ad: "Soru sor", adres: "/soru-sor", kimin: "herkes", hazir: false },
  { ad: "Bize ulaşın", adres: ADRESLER.bizeUlasin, kimin: "herkes", hazir: true },

  { ad: "Başvurum", adres: ADRESLER.anaSayfa, kimin: "ogrenci", hazir: true },
  { ad: "Staj günleri", adres: ADRESLER.gunler, kimin: "ogrenci", hazir: true },
  { ad: "Belgeler", adres: ADRESLER.belgeler, kimin: "ogrenci", hazir: true },
  { ad: "EK-3", adres: ADRESLER.ek3, kimin: "ogrenci", hazir: true },
];
