// Sol menünün bütün öğeleri. Yeni sayfa eklemek için buraya bir satır eklemek ve sayfayı
// main.tsx'teki seçime yazmak yeterli. "hazir: false" olan öğeler menüde görünmez.
import { ADRESLER } from "./yonlendirme";

export type MenuOgesi = {
  ad: string;
  adres: string;
  /** herkes: giriş yapmadan da görünür; ogrenci: yalnızca öğrenciye; hoca: komisyona (başkan ve
   *  üye), danışmana ve staj bürosuna; baskan: yalnızca komisyon başkanına görünür. */
  kimin: "herkes" | "ogrenci" | "hoca" | "baskan";
  /** Hoca öğelerinde: yalnızca bu rollere görünür (verilmezse bütün hoca rollerine). */
  roller?: string[];
  hazir: boolean;
};

export const MENU: MenuOgesi[] = [
  { ad: "Ana sayfa", adres: ADRESLER.portal, kimin: "herkes", hazir: true },
  { ad: "Staj süreci", adres: ADRESLER.stajSureci, kimin: "herkes", hazir: true },
  { ad: "Soru sor", adres: ADRESLER.soruSor, kimin: "herkes", hazir: true },
  { ad: "Bize ulaşın", adres: ADRESLER.bizeUlasin, kimin: "herkes", hazir: true },

  { ad: "Başvurum", adres: ADRESLER.anaSayfa, kimin: "ogrenci", hazir: true },
  { ad: "Staj günleri", adres: ADRESLER.gunler, kimin: "ogrenci", hazir: true },
  { ad: "Formlar", adres: ADRESLER.formlar, kimin: "ogrenci", hazir: true },
  { ad: "Belgeler", adres: ADRESLER.belgeler, kimin: "ogrenci", hazir: true },
  { ad: "EK-3", adres: ADRESLER.ek3, kimin: "ogrenci", hazir: true },

  { ad: "Başvurular", adres: ADRESLER.hocaBasvurular, kimin: "hoca", hazir: true },
  { ad: "Toplu işlem", adres: ADRESLER.topluIslem, kimin: "hoca", roller: ["baskan", "uye", "buro"], hazir: true },
  { ad: "Sorular", adres: ADRESLER.hocaSorular, kimin: "hoca", hazir: true },
  { ad: "Yönetim paneli", adres: ADRESLER.yonetim, kimin: "baskan", hazir: true },
];

/** Kullanıcının bu öğeyi görüp açabildiği mi (yalnızca hoca öğeleri için). */
export function hocaOgesiAcik(o: MenuOgesi, rol: string): boolean {
  if (o.kimin === "baskan") return rol === "baskan";
  return o.kimin === "hoca" && (!o.roller || o.roller.includes(rol));
}
