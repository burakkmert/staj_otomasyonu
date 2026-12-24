// Sol menünün bütün öğeleri. Yeni sayfa eklemek için buraya bir satır eklemek ve sayfayı
// main.tsx'teki seçime yazmak yeterli. "hazir: false" olan öğeler menüde görünmez.
import type { SimgeAdi } from "./bilesenler/Simge";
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
  simge: SimgeAdi;
};

export const MENU: MenuOgesi[] = [
  { ad: "Ana sayfa", adres: ADRESLER.portal, kimin: "herkes", hazir: true, simge: "ana" },
  { ad: "Staj süreci", adres: ADRESLER.stajSureci, kimin: "herkes", hazir: true, simge: "kitap" },
  { ad: "Soru sor", adres: ADRESLER.soruSor, kimin: "herkes", hazir: true, simge: "soru" },
  { ad: "Bize ulaşın", adres: ADRESLER.bizeUlasin, kimin: "herkes", hazir: true, simge: "posta" },

  { ad: "Başvurum", adres: ADRESLER.anaSayfa, kimin: "ogrenci", hazir: true, simge: "kep" },
  { ad: "Staj günleri", adres: ADRESLER.gunler, kimin: "ogrenci", hazir: true, simge: "takvim" },
  { ad: "Formlar", adres: ADRESLER.formlar, kimin: "ogrenci", hazir: true, simge: "kalem" },
  { ad: "Belgeler", adres: ADRESLER.belgeler, kimin: "ogrenci", hazir: true, simge: "belge" },
  { ad: "EK-3", adres: ADRESLER.ek3, kimin: "ogrenci", hazir: true, simge: "onayListesi" },
  { ad: "Staj sonu", adres: ADRESLER.stajSonu, kimin: "ogrenci", hazir: true, simge: "kitap" },
  { ad: "Bildirimler", adres: ADRESLER.bildirimler, kimin: "ogrenci", hazir: true, simge: "zil" },
  { ad: "Bilgilerim", adres: ADRESLER.bilgilerim, kimin: "ogrenci", hazir: true, simge: "kisiler" },

  { ad: "Başvurular", adres: ADRESLER.hocaBasvurular, kimin: "hoca", hazir: true, simge: "gelen" },
  { ad: "Toplu işlem", adres: ADRESLER.topluIslem, kimin: "hoca", roller: ["baskan", "uye", "buro"], hazir: true, simge: "katman" },
  { ad: "Sorular", adres: ADRESLER.hocaSorular, kimin: "hoca", roller: ["baskan", "uye"], hazir: true, simge: "sohbet" },
  { ad: "Yönetim paneli", adres: ADRESLER.yonetim, kimin: "baskan", hazir: true, simge: "ayar" },
  { ad: "Bildirimler", adres: ADRESLER.bildirimler, kimin: "hoca", hazir: true, simge: "zil" },
];

/** Kullanıcının bu öğeyi görüp açabildiği mi (yalnızca hoca öğeleri için). */
export function hocaOgesiAcik(o: MenuOgesi, rol: string): boolean {
  if (o.kimin === "baskan") return rol === "baskan";
  return o.kimin === "hoca" && (!o.roller || o.roller.includes(rol));
}
